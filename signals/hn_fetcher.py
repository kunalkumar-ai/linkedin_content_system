"""Fetches recent AI-related discussions from Hacker News via the free Algolia API."""
import requests
import yaml

USER_AGENT = "linkedin-content-system/1.0 (personal signal collector)"


def load_config(config_path: str) -> dict:
    with open(config_path) as f:
        config = yaml.safe_load(f)
    return config["apis"]["hacker_news"]


def fetch_all(config_path: str = "config/sources.yaml") -> list[dict]:
    cfg = load_config(config_path)
    params = {
        "query": cfg["query"],
        "tags": "story",
        "numericFilters": "points>20",
    }
    resp = requests.get(cfg["base_url"], params=params, headers={"User-Agent": USER_AGENT}, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    items = []
    for hit in data.get("hits", []):
        items.append({
            "source": "hacker_news",
            "title": hit.get("title", ""),
            "link": hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}",
            "published": hit.get("created_at", ""),
            "summary": f"{hit.get('points', 0)} points, {hit.get('num_comments', 0)} comments",
        })
    return items


if __name__ == "__main__":
    results = fetch_all()
    print(f"fetched {len(results)} hacker news items")
    for r in results[:3]:
        print(f"  - {r['title']} ({r['summary']})")
