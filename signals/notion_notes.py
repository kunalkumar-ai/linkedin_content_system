"""Fetches the user's own notes from Notion (free API, requires a personal integration token).

Setup (one-time, done by the user — not automatable):
1. Create an integration at https://www.notion.so/my-integrations, copy its "Internal Integration
   Secret" into the NOTION_TOKEN env var.
2. Open the Notion page/database with your notes -> "..." menu -> Connections -> add the
   integration. Notion's API only sees pages explicitly shared with the integration.
3. Set NOTION_DATABASE_ID (if your notes are a database) or NOTION_PAGE_ID (if it's a single
   page) in config/sources.yaml under `notion:`, or as an env var of the same name.
"""
import os

import requests
import yaml

NOTION_VERSION = "2022-06-28"
API_BASE = "https://api.notion.com/v1"


def load_config(config_path: str) -> dict:
    with open(config_path) as f:
        config = yaml.safe_load(f)
    return config.get("notion", {})


def _headers(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }


def _plain_text(rich_text_list: list) -> str:
    return "".join(t.get("plain_text", "") for t in rich_text_list)


def _extract_title(properties: dict) -> str:
    for prop in properties.values():
        if prop.get("type") == "title":
            return _plain_text(prop.get("title", []))
    return "(untitled)"


def fetch_database(token: str, database_id: str) -> list[dict]:
    resp = requests.post(
        f"{API_BASE}/databases/{database_id}/query",
        headers=_headers(token),
        json={"page_size": 50, "sorts": [{"timestamp": "last_edited_time", "direction": "descending"}]},
        timeout=15,
    )
    resp.raise_for_status()
    items = []
    for page in resp.json().get("results", []):
        items.append({
            "source": "notion",
            "title": _extract_title(page.get("properties", {})),
            "link": page.get("url", ""),
            "published": page.get("last_edited_time", ""),
            "summary": "",  # page body needs a separate blocks call — add if titles alone aren't enough signal
        })
    return items


def fetch_page_blocks(token: str, page_id: str) -> list[dict]:
    resp = requests.get(
        f"{API_BASE}/blocks/{page_id}/children",
        headers=_headers(token),
        params={"page_size": 100},
        timeout=15,
    )
    resp.raise_for_status()
    items = []
    for block in resp.json().get("results", []):
        block_type = block.get("type")
        rich_text = block.get(block_type, {}).get("rich_text", [])
        text = _plain_text(rich_text)
        if text.strip():
            items.append({
                "source": "notion",
                "title": text[:80],
                "link": block.get("id", ""),
                "published": block.get("last_edited_time", ""),
                "summary": text[:1000],
            })
    return items


def fetch_all(config_path: str = "config/sources.yaml") -> list[dict]:
    cfg = load_config(config_path)
    token = os.environ.get("NOTION_TOKEN")
    database_id = os.environ.get("NOTION_DATABASE_ID") or cfg.get("database_id")
    page_id = os.environ.get("NOTION_PAGE_ID") or cfg.get("page_id")

    if not token:
        return [{"source": "notion", "error": "NOTION_TOKEN not set — see setup instructions in signals/notion_notes.py"}]
    if not database_id and not page_id:
        return [{"source": "notion", "error": "no database_id or page_id configured — set one in config/sources.yaml under `notion:`"}]

    try:
        if database_id:
            return fetch_database(token, database_id)
        return fetch_page_blocks(token, page_id)
    except requests.HTTPError as e:
        return [{"source": "notion", "error": f"{e.response.status_code} {e.response.text[:200]}"}]


if __name__ == "__main__":
    results = fetch_all()
    if results and "error" in results[0]:
        print(f"NOT CONFIGURED: {results[0]['error']}")
    else:
        print(f"fetched {len(results)} notion items")
        for r in results[:3]:
            print(f"  - {r['title']}")
