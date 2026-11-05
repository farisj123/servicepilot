
import hashlib
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app import models
from app.auth import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.database import Base, engine, get_db
from app.email_service import send_password_reset_email
from app.schemas import (
    ForgotPasswordRequest,
    PasswordResetResponse,
    ResetPasswordRequest,
    TicketCreate,
    TicketResponse,
    TicketStatusUpdate,
    TokenResponse,
    UserLogin,
    UserRegister,
    UserResponse,
)


PASSWORD_RESET_MINUTES = 30


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="ServicePilot API",
    version="0.3.0",
    lifespan=lifespan,
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8081",
        "http://127.0.0.1:8081",
        "http://localhost:8082",
        "http://127.0.0.1:8082",
        "http://localhost:8083",
        "http://127.0.0.1:8083",
        "http://localhost:8084",
        "http://127.0.0.1:8084",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["*"],
)


bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> models.User:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please log in to access this resource.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = decode_access_token(credentials.credentials)

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.get(models.User, user_id)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


def require_admin(
    current_user: models.User = Depends(get_current_user),
) -> models.User:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required.",
        )

    return current_user


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get(
    "/admin/users",
    response_model=list[UserResponse],
    tags=["administration"],
)
def list_users(
    db: Session = Depends(get_db),
    _: models.User = Depends(require_admin),
) -> list[models.User]:
    return list(
        db.scalars(
            select(models.User).order_by(models.User.id)
        ).all()
    )


@app.post(
    "/auth/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["authentication"],
)
def register(
    user_data: UserRegister,
    db: Session = Depends(get_db),
) -> models.User:
    email = str(user_data.email).strip().lower()

    existing_user = db.scalar(
        select(models.User).where(models.User.email == email)
    )

    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = models.User(
        full_name=user_data.full_name.strip(),
        email=email,
        hashed_password=hash_password(user_data.password),
        role="staff",
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create the account.",
        ) from exc


@app.post(
    "/auth/login",
    response_model=TokenResponse,
    tags=["authentication"],
)
def login(
    login_data: UserLogin,
    db: Session = Depends(get_db),
) -> TokenResponse:
    email = str(login_data.email).strip().lower()

    user = db.scalar(
        select(models.User).where(models.User.email == email)
    )

    if user is None or not verify_password(
        login_data.password,
        user.hashed_password,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return TokenResponse(
        access_token=create_access_token(user.id)
    )


@app.get(
    "/auth/me",
    response_model=UserResponse,
    tags=["authentication"],
)
def get_me(
    current_user: models.User = Depends(get_current_user),
) -> models.User:
    return current_user


@app.post(
    "/tickets",
    response_model=TicketResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["tickets"],
)
def create_ticket(
    ticket_data: TicketCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
) -> models.Ticket:
    ticket = models.Ticket(**ticket_data.model_dump())

    try:
        db.add(ticket)
        db.commit()
        db.refresh(ticket)
        return ticket

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save the ticket.",
        ) from exc


@app.get(
    "/tickets",
    response_model=list[TicketResponse],
    tags=["tickets"],
)
def list_tickets(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
) -> list[models.Ticket]:
    statement = select(models.Ticket).order_by(
        models.Ticket.created_at.desc(),
        models.Ticket.id.desc(),
    )

    return list(db.scalars(statement).all())


@app.patch(
    "/tickets/{ticket_id}/status",
    response_model=TicketResponse,
    tags=["tickets"],
)
def update_ticket_status(
    ticket_id: int,
    status_data: TicketStatusUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
) -> models.Ticket:
    ticket = db.get(models.Ticket, ticket_id)

    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        )

    ticket.status = status_data.status

    try:
        db.commit()
        db.refresh(ticket)
        return ticket

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not update the ticket status.",
        ) from exc


# --------------------------------------------------
# PASSWORD RECOVERY
# --------------------------------------------------


@app.post(
    "/auth/forgot-password",
    response_model=PasswordResetResponse,
    tags=["authentication"],
)
def forgot_password(
    request_data: ForgotPasswordRequest,
    db: Session = Depends(get_db),
) -> PasswordResetResponse:
    generic_message = (
        "If an account exists for that email, "
        "password-reset instructions are available."
    )

    email = str(request_data.email).strip().lower()

    user = db.scalar(
        select(models.User).where(models.User.email == email)
    )

    if user is None:
        return PasswordResetResponse(message=generic_message)

    now = datetime.now(timezone.utc)
    raw_token = secrets.token_urlsafe(32)

    token_hash = hashlib.sha256(
        raw_token.encode("utf-8")
    ).hexdigest()

    reset_record = models.PasswordResetToken(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=now + timedelta(minutes=PASSWORD_RESET_MINUTES),
    )

    try:
        previous_tokens = db.scalars(
            select(models.PasswordResetToken).where(
                models.PasswordResetToken.user_id == user.id,
                models.PasswordResetToken.used_at.is_(None),
            )
        ).all()

        for previous in previous_tokens:
            previous.used_at = now

        db.add(reset_record)
        db.commit()

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not process the password-reset request.",
        ) from exc

    base_url = os.getenv(
        "APP_BASE_URL",
        "http://localhost:8083",
    ).rstrip("/")

    reset_url = (
        base_url
        + "/?"
        + urlencode({"reset_token": raw_token})
    )

    # Local development: return the link directly, without email.
    if os.getenv("PASSWORD_RESET_MODE", "email").lower() == "local":
        return PasswordResetResponse(
            message="Local password-reset link generated. It expires in 30 minutes.",
            reset_url=reset_url,
        )

    # Email delivery remains available outside local mode.
    try:
        send_password_reset_email(
            recipient=user.email,
            reset_url=reset_url,
        )

    except RuntimeError:
        try:
            reset_record.used_at = datetime.now(timezone.utc)
            db.commit()
        except SQLAlchemyError:
            db.rollback()

        return PasswordResetResponse(message=generic_message)

    return PasswordResetResponse(message=generic_message)
@app.post(
    "/auth/reset-password",
    response_model=PasswordResetResponse,
    tags=["authentication"],
)
def reset_password(
    request_data: ResetPasswordRequest,
    db: Session = Depends(get_db),
) -> PasswordResetResponse:
    token_hash = hashlib.sha256(
        request_data.token.encode("utf-8")
    ).hexdigest()

    now = datetime.now(timezone.utc)

    # Fetch by hash and unused status first.
    # SQLite may return timezone-naive datetime values.
    reset_record = db.scalar(
        select(models.PasswordResetToken).where(
            models.PasswordResetToken.token_hash == token_hash,
            models.PasswordResetToken.used_at.is_(None),
        )
    )

    if reset_record is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This password-reset link is invalid or has expired.",
        )

    expires_at = reset_record.expires_at

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This password-reset link is invalid or has expired.",
        )

    user = db.get(models.User, reset_record.user_id)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This password-reset link is invalid or has expired.",
        )

    try:
        # Claim the token atomically without ORM in-memory datetime comparison.
        claim_result = db.execute(
            update(models.PasswordResetToken)
            .where(
                models.PasswordResetToken.id == reset_record.id,
                models.PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=now)
            .execution_options(synchronize_session=False)
        )

        if claim_result.rowcount != 1:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This password-reset link is invalid or has expired.",
            )

        user.hashed_password = hash_password(
            request_data.new_password
        )

        other_tokens = db.scalars(
            select(models.PasswordResetToken).where(
                models.PasswordResetToken.user_id == user.id,
                models.PasswordResetToken.id != reset_record.id,
                models.PasswordResetToken.used_at.is_(None),
            )
        ).all()

        for other in other_tokens:
            other.used_at = now

        db.commit()

    except HTTPException:
        raise

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not update the password.",
        ) from exc

    return PasswordResetResponse(
        message="Your password has been reset successfully. Please sign in."
    )
