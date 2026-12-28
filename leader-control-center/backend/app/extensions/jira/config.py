"""Jira extension settings (spec 005 FR-1, FR-2, FR-14, FR-20), read from the
environment by the extension itself; the core Settings are not touched."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit

DEPLOYMENTS = ("cloud", "server")


class JiraConfigError(ValueError):
    """Invalid Jira settings: stops startup, naming the setting (FR-2, P9)."""


def project_jql(key: str) -> str:
    return f'project = "{key}"'


@dataclass(frozen=True)
class JiraConfig:
    base_url: str = ""
    deployment: str = "cloud"
    project_key: str = ""
    jql: str = ""
    email: str = field(default="", repr=False)
    api_token: str = field(default="", repr=False)  # FR-14: never in repr/logs
    epic_issue_type: str = "Epic"
    story_issue_type: str = "Story"
    epic_link_field: str = ""
    epic_name_field: str = ""
    sprint_field: str = ""  # spec 013 FR-9: empty means asked of Jira
    timeout_seconds: float = 15.0

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "JiraConfig":
        e = os.environ if env is None else env
        cfg = cls(
            base_url=e.get("JIRA_BASE_URL", "").strip(),
            deployment=e.get("JIRA_DEPLOYMENT", "cloud").strip().lower(),
            project_key=e.get("JIRA_PROJECT_KEY", "").strip(),
            jql=e.get("JIRA_JQL", "").strip(),
            email=e.get("JIRA_EMAIL", "").strip(),
            api_token=e.get("JIRA_API_TOKEN", "").strip(),
            epic_issue_type=e.get("JIRA_EPIC_ISSUE_TYPE", "Epic"),
            story_issue_type=e.get("JIRA_STORY_ISSUE_TYPE", "Story"),
            epic_link_field=e.get("JIRA_EPIC_LINK_FIELD", "").strip(),
            epic_name_field=e.get("JIRA_EPIC_NAME_FIELD", "").strip(),
            sprint_field=e.get("JIRA_SPRINT_FIELD", "").strip(),
            timeout_seconds=float(e.get("JIRA_TIMEOUT_SECONDS", "15")),
        )
        cfg.validate()
        return cfg

    def validate(self) -> None:
        # FR-2: absolute https URL; the message names the setting and shows at
        # most the host, never the full value.
        if self.base_url:
            parts = urlsplit(self.base_url)
            if parts.scheme != "https" or not parts.netloc:
                raise JiraConfigError(
                    "JIRA_BASE_URL must be an absolute https:// URL "
                    f"(got scheme {parts.scheme or 'none'!r}, host {parts.hostname or 'none'!r})"
                )
        if self.deployment not in DEPLOYMENTS:
            raise JiraConfigError(
                f"JIRA_DEPLOYMENT must be one of {', '.join(DEPLOYMENTS)} (got {self.deployment!r})"
            )

    @property
    def browse_base(self) -> str:
        return self.base_url.rstrip("/")

    @property
    def host(self) -> str | None:
        return urlsplit(self.base_url).hostname if self.base_url else None

    @property
    def scope_jql(self) -> str:
        return self.jql or (project_jql(self.project_key) if self.project_key else "")

    def missing_for_sync(self) -> list[str]:
        """FR-20: the settings sync needs that are not set. The project key is not
        one of them (FR-25)."""
        missing = []
        if not self.base_url:
            missing.append("JIRA_BASE_URL")
        if not self.api_token:
            missing.append("JIRA_API_TOKEN")
        if self.deployment == "cloud" and not self.email:
            missing.append("JIRA_EMAIL")
        return missing

    def url_for(self, key: str | None) -> str | None:
        if not key or not self.base_url:
            return None
        return f"{self.browse_base}/browse/{key}"
