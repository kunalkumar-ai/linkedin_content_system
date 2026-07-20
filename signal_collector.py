"""Layer 1 — Signal Collector.

Collects raw signals from all configured free sources and writes them to
data/raw_signals.json. This step is pure collection: no filtering, no
judgment, no LLM calls — see CLAUDE.md's "collects, not decides" principle.

NOTE: the design calls for Claude Sonnet 5 to normalize/summarize these raw
items before they're handed to the Curator. That step is deliberately not
wired in here yet — it's the first thing in this pipeline that spends real
Anthropic API credits, and per project convention that needs an explicit
go-ahead before it's run, not just a mention. Run this script as-is to
validate the free data path first.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from signals import arxiv_fetcher, github_trending_fetcher, hn_fetcher, notion_notes, rss_fetcher

CONFIG_PATH = "config/sources.yaml"
OUTPUT_PATH = Path("data/raw_signals.json")

FETCHERS = {
    "rss": rss_fetcher.fetch_all,
    "arxiv": arxiv_fetcher.fetch_all,
    "hacker_news": hn_fetcher.fetch_all,
    "github_trending": github_trending_fetcher.fetch_all,
    "notion": notion_notes.fetch_all,
}


def collect(config_path: str = CONFIG_PATH) -> dict:
    all_items = []
    source_report = {}

    for name, fetch_fn in FETCHERS.items():
        try:
            items = fetch_fn(config_path)
        except Exception as e:
            source_report[name] = f"EXCEPTION: {e}"
            continue

        errors = [i for i in items if "error" in i]
        ok_items = [i for i in items if "error" not in i]
        all_items.extend(ok_items)

        if errors:
            source_report[name] = f"{len(ok_items)} items, {len(errors)} sub-errors (e.g. {errors[0].get('error')})"
        else:
            source_report[name] = f"{len(ok_items)} items"

    return {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "source_report": source_report,
        "items": all_items,
    }


def main():
    result = collect()

    OUTPUT_PATH.parent.mkdir(exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(result, indent=2))

    print(f"Collected {len(result['items'])} raw signal items -> {OUTPUT_PATH}")
    for source, report in result["source_report"].items():
        print(f"  {source}: {report}")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    main()
