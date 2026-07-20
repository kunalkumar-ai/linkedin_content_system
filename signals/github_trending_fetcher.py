"""Fetches recently-popular AI/LLM repos via GitHub's official Search API (free, no auth)."""
from datetime import datetime, timedelta, timezone

import requests
import yaml

USER_AGENT = "linkedin-content-system/1.0 (personal signal collector)"


def load_config(config_path: str) -> dict:
    with open(config_path) as f:
        config = yaml.safe_load(f)
    return config["apis"]["github_trending"]


def fetch_all(config_path: str = "config/sources.yaml") -> list[dict]:
    # GitHub's search API does not support OR across qualifiers (422s or
    # silently matches nothing) — run one query per topic and dedupe by repo.
    cfg = load_config(config_path)
    since = (datetime.now(timezone.utc) - timedelta(days=cfg["lookback_days"])).strftime("%Y-%m-%d")
    headers = {"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}

    seen = {}
    for topic in cfg["topics"]:
        query = f"topic:{topic} created:>{since} stars:>{cfg['min_stars']}"
        params = {"q": query, "sort": "stars", "order": "desc", "per_page": 25}
        resp = requests.get(cfg["base_url"], params=params, headers=headers, timeout=15)
        resp.raise_for_status()
        for repo in resp.json().get("items", []):
            seen[repo["full_name"]] = repo

    items = []
    for repo in seen.values():
        items.append({
            "source": "github_trending",
            "title": repo.get("full_name", ""),
            "link": repo.get("html_url", ""),
            "published": repo.get("created_at", ""),
            "summary": (repo.get("description") or "")[:500] + f" ({repo.get('stargazers_count', 0)} stars)",
        })
    return items


if __name__ == "__main__":
    results = fetch_all()
    print(f"fetched {len(results)} github items")
    for r in results[:3]:
        print(f"  - {r['title']} — {r['summary']}")
