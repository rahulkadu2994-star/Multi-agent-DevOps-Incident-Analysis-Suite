from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Multi-agent DevOps Incident Analysis Suite"
    debug: bool = False

    # Storage: local for dev, gcs for GCP
    storage_backend: str = "local"  # local | gcs
    local_upload_dir: str = "uploads"
    gcs_bucket: str = ""

    # LLM: mock | openai | vertex
    llm_provider: str = "mock"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_api_base: str = ""
    llm_parallel_workers: int = 6
    gcp_project_id: str = ""
    vertex_model: str = "gemini-2.0-flash-001"

    # Slack
    slack_webhook_url: str = ""
    slack_enabled: bool = False

    # JIRA
    jira_base_url: str = ""
    jira_email: str = ""
    jira_api_token: str = ""
    jira_project_key: str = "OPS"
    jira_enabled: bool = False
    jira_issue_type: str = "Bug"
    jira_verify_ssl: bool = True
    jira_default_assignee_email: str = ""
    jira_category_assignees: str = ""
    jira_min_severity: str = "critical"  # critical | high | medium | low
    jira_ticket_categories: str = ""  # optional: memory,kubernetes,database

    # Slack mentions — user IDs like U01234567 (comma-separated or per-category map)
    slack_mention_user_ids: str = ""
    slack_category_mentions: str = ""

    # Firestore (optional run history on GCP)
    firestore_enabled: bool = False
    firestore_collection: str = "incident_runs"

    @field_validator(
        "openai_api_key",
        "openai_api_base",
        "slack_webhook_url",
        "jira_base_url",
        "jira_email",
        "jira_api_token",
        mode="before",
    )
    @classmethod
    def strip_secret_values(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
