"""Runtime configuration, read from the environment (see .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    return [o.strip() for o in raw.split(",") if o.strip()]


def storage_setting() -> str:
    """spec 012 FR-6: where new planning items are stored; '' = the service's default."""
    value = os.getenv("LCC_STORAGE", "").strip().lower()
    if value not in ("", "core", "obsidian"):
        raise ValueError(f"LCC_STORAGE must be core or obsidian (got {value!r})")
    return value


@dataclass(frozen=True)
class Settings:
    # spec 003 FR-6: loopback by default; any other bind address is opt-in.
    host: str = field(default_factory=lambda: os.getenv("HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.getenv("PORT", "8010")))
    sqlite_path: str = field(
        default_factory=lambda: os.getenv(
            "SQLITE_PATH", "../data/leader-control-center.db"
        )
    )
    # spec 004 FR-1: when set, the backend persists to PostgreSQL instead of
    # SQLite (dsn, e.g. postgresql://lcc:lcc@localhost:5432/lcc).
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", ""))
    simulation_tick_seconds: float = field(
        default_factory=lambda: float(os.getenv("SIMULATION_TICK_SECONDS", "2.5"))
    )
    scheduler_tick_seconds: float = field(
        default_factory=lambda: float(os.getenv("SCHEDULER_TICK_SECONDS", "5"))
    )
    cors_origins: list[str] = field(default_factory=_origins)
    # spec 002 FR-1: the Gradio console at /ui, and the base URL it reads the API
    # from (defaults to this process on loopback).
    console_ui_enabled: bool = field(
        default_factory=lambda: os.getenv("CONSOLE_UI_ENABLED", "true").lower() not in ("0", "false", "no")
    )
    console_api_base: str = field(default_factory=lambda: os.getenv("CONSOLE_API_BASE", ""))

    @property
    def is_loopback(self) -> bool:
        return self.host in ("127.0.0.1", "localhost", "::1")

    def console_base_url(self) -> str:
        if self.console_api_base:
            return self.console_api_base.rstrip("/")
        host = "127.0.0.1" if self.host in ("0.0.0.0", "") else self.host
        return f"http://{host}:{self.port}"


settings = Settings()
