import os


class Settings:
    """All config comes from environment variables (see .env.example)."""

    database_url: str = os.getenv("DATABASE_URL", "")  # empty -> Postgres audit log disabled
    redis_url: str = os.getenv("REDIS_URL", "")  # empty -> in-memory idempotency cache
    app_version: str = os.getenv("APP_VERSION", "dev")  # set by CI to the git SHA


settings = Settings()
