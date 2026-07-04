from __future__ import annotations

import httpx

from app.config import Settings, get_settings

_account_id_cache: dict[str, str | None] = {}


def parse_assignee_map(raw: str) -> dict[str, str]:
    """Parse 'memory:user@co.com,kubernetes:other@co.com' into a dict."""
    result: dict[str, str] = {}
    if not raw.strip():
        return result
    for part in raw.split(","):
        part = part.strip()
        if ":" not in part:
            continue
        category, value = part.split(":", 1)
        category = category.strip().lower()
        value = value.strip()
        if category and value:
            result[category] = value
    return result


def parse_slack_id_list(raw: str) -> list[str]:
    if not raw.strip():
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def get_jira_assignee_email(category: str, settings: Settings | None = None) -> str | None:
    settings = settings or get_settings()
    mapping = parse_assignee_map(settings.jira_category_assignees)
    if category.lower() in mapping:
        return mapping[category.lower()]
    return settings.jira_default_assignee_email or None


def get_slack_mentions(category: str, settings: Settings | None = None) -> list[str]:
    """Return Slack user IDs to @mention for a category."""
    settings = settings or get_settings()
    mapping = parse_assignee_map(settings.slack_category_mentions)
    if category.lower() in mapping:
        return parse_slack_id_list(mapping[category.lower()])
    return parse_slack_id_list(settings.slack_mention_user_ids)


def format_slack_mentions(user_ids: list[str]) -> str:
    if not user_ids:
        return ""
    return " ".join(f"<@{uid}>" for uid in user_ids)


def resolve_jira_account_id(email: str, settings: Settings | None = None) -> str | None:
    settings = settings or get_settings()
    if not email or not settings.jira_base_url:
        return None
    if email in _account_id_cache:
        return _account_id_cache[email]

    url = f"{settings.jira_base_url.rstrip('/')}/rest/api/3/user/search"
    try:
        response = httpx.get(
            url,
            params={"query": email},
            auth=(settings.jira_email, settings.jira_api_token),
            headers={"Accept": "application/json"},
            timeout=15.0,
            verify=settings.jira_verify_ssl,
        )
        response.raise_for_status()
        users = response.json()
        account_id = None
        for user in users:
            if (user.get("emailAddress") or "").lower() == email.lower():
                account_id = user.get("accountId")
                break
        if not account_id and users:
            account_id = users[0].get("accountId")
        _account_id_cache[email] = account_id
        return account_id
    except Exception:
        _account_id_cache[email] = None
        return None
