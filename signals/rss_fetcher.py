"""Fetches items from the RSS/Atom feeds listed in config/sources.yaml."""
import time
from datetime import datetime, timedelta, timezone

import feedparser
import yaml

USER_AGENT = "linkedin-content-system/1.0 (personal signal collector)"


def load_config(config_path: str) -> dict:
    with open(config_path) as f:
        return yaml.safe_load(f)


def _is_recent(entry, cutoff: datetime) -> bool:
    # Some feeds serve their full history rather than just recent posts, so
    # entries with no parseable date are kept (better a false positive here
    # than silently dropping content) — most feeds do carry one, though.
    struct = entry.get("published_parsed") or entry.get("updated_parsed")
    if not struct:
        return True
    try:
        entry_dt = datetime.fromtimestamp(time.mktime(struct), tz=timezone.utc)
    except (ValueError, OverflowError):
        return True
    return entry_dt >= cutoff


def fetch_feed(name: str, url: str, cutoff: datetime) -> list[dict]:
    parsed = feedparser.parse(url, agent=USER_AGENT)
    if parsed.bozo and not parsed.entries:
        return [{"source": name, "error": str(parsed.bozo_exception)}]

    items = []
    for entry in parsed.entries:
        if not _is_recent(entry, cutoff):
            continue
        items.append({
            "source": name,
            "title": entry.get("title", ""),
            "link": entry.get("link", ""),
            "published": entry.get("published", entry.get("updated", "")),
            "summary": entry.get("summary", "")[:1000],
        })
    return items


def fetch_all(config_path: str = "config/sources.yaml") -> list[dict]:
    config = load_config(config_path)
    feeds = config.get("rss_feeds", [])
    lookback_days = config.get("rss_lookback_days", 3)
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)

    all_items = []
    for feed in feeds:
        try:
            all_items.extend(fetch_feed(feed["name"], feed["url"], cutoff))
        except Exception as e:
            all_items.append({"source": feed["name"], "error": str(e)})
    return all_items


if __name__ == "__main__":
    results = fetch_all()
    ok = [r for r in results if "error" not in r]
    failed = [r for r in results if "error" in r]
    print(f"fetched {len(ok)} items, {len(failed)} feeds failed")
    for f in failed:
        print(f"  FAILED: {f['source']} — {f['error']}")
