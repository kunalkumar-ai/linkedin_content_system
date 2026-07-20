"""Fetches recent papers from arXiv (free, no API key) for the configured categories."""
import feedparser
import requests
import yaml

USER_AGENT = "linkedin-content-system/1.0 (personal signal collector)"


def load_config(config_path: str) -> dict:
    with open(config_path) as f:
        config = yaml.safe_load(f)
    return config["apis"]["arxiv"]


def fetch_all(config_path: str = "config/sources.yaml") -> list[dict]:
    cfg = load_config(config_path)
    category_query = " OR ".join(f"cat:{c}" for c in cfg["categories"])
    params = {
        "search_query": category_query,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
        "max_results": cfg["max_results"],
    }
    resp = requests.get(cfg["base_url"], params=params, headers={"User-Agent": USER_AGENT}, timeout=15)
    resp.raise_for_status()
    parsed = feedparser.parse(resp.text)

    items = []
    for entry in parsed.entries:
        items.append({
            "source": "arxiv",
            "title": entry.get("title", "").replace("\n", " ").strip(),
            "link": entry.get("link", ""),
            "published": entry.get("published", ""),
            "summary": entry.get("summary", "")[:1000].replace("\n", " ").strip(),
        })
    return items


if __name__ == "__main__":
    results = fetch_all()
    print(f"fetched {len(results)} arxiv items")
    for r in results[:3]:
        print(f"  - {r['title']}")
