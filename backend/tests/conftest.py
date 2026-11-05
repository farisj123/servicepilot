
import os

# Test-only values; never use these for the real application.
os.environ.setdefault("DB_PASSWORD", "test-only-placeholder")
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-only-jwt-secret-key-long-enough-for-automated-tests-123456",
)
