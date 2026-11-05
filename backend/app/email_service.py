import logging
import os
import smtplib
from email.message import EmailMessage

logger = logging.getLogger(__name__)


def send_password_reset_email(
    recipient: str,
    reset_url: str,
) -> None:
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_username = os.getenv("SMTP_USERNAME", "")
    smtp_password = os.getenv("SMTP_PASSWORD", "")
    from_email = os.getenv("SMTP_FROM_EMAIL", smtp_username)

    if not smtp_username or not smtp_password or not from_email:
        logger.error("Gmail SMTP email configuration is missing.")
        raise RuntimeError("Email configuration is missing.")

    message = EmailMessage()
    message["Subject"] = "Reset your ServicePilot password"
    message["From"] = from_email
    message["To"] = recipient

    message.set_content(
        f"""
We received a request to reset your ServicePilot password.

Open this link to reset your password:

{reset_url}

This link expires in 30 minutes and can only be used once.

If you did not request this, ignore this email.
"""
    )

    message.add_alternative(
        f"""
        <div style="font-family: Arial, sans-serif; max-width: 600px;">
            <h2>Reset your ServicePilot password</h2>
            <p>We received a request to reset your password.</p>
            <p>
                <a href="{reset_url}"
                   style="background:#2563eb;color:white;padding:12px 20px;
                   text-decoration:none;border-radius:6px;">
                    Reset password
                </a>
            </p>
            <p>This link expires in 30 minutes and can only be used once.</p>
            <p>If you did not request this, ignore this email.</p>
        </div>
        """,
        subtype="html",
    )

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(smtp_username, smtp_password)
            server.send_message(message)

        logger.info(
            "Gmail SMTP accepted password-reset email for delivery."
        )

    except (smtplib.SMTPException, OSError) as exc:
        logger.error(
            "Gmail SMTP password-reset email failed: %s",
            str(exc),
        )
        raise RuntimeError(
            "Password-reset email delivery failed."
        ) from exc