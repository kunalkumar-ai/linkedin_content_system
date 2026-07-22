"""Layer 2 — LinkedIn Curator.

Filters raw signals through the audience lens defined in config/audience.yaml,
using Claude Opus. This is the first step in the pipeline that spends real
Anthropic API credits — see CLAUDE.md's "ask before money-related decisions"
principle. Run explicitly (`python3 curator.py`), not automatically imported
and called by anything else, so it's never triggered by accident.
"""
import json
import os
from pathlib import Path

import anthropic
import yaml

MODEL = "claude-opus-4-8"
RAW_SIGNALS_PATH = Path("data/raw_signals.json")
AUDIENCE_CONFIG_PATH = "config/audience.yaml"
OUTPUT_PATH = Path("data/curated_candidates.json")

CURATE_TOOL = {
    "name": "submit_curation",
    "description": "Submit the curation verdict for every signal item reviewed.",
    "input_schema": {
        "type": "object",
        "properties": {
            "candidates": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "link": {"type": "string"},
                        "source": {"type": "string"},
                        "verdict": {"type": "string", "enum": ["keep", "drop"]},
                        "relevance_score": {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": 5,
                            "description": "1=irrelevant, 5=exactly what this audience wants",
                        },
                        "actionable": {"type": "boolean"},
                        "original_angle_note": {
                            "type": "string",
                            "description": "One sentence on what original angle the user could bring, or empty if none",
                        },
                        "reason": {
                            "type": "string",
                            "description": "One sentence: why keep or drop",
                        },
                    },
                    "required": ["title", "link", "source", "verdict", "relevance_score", "actionable", "reason"],
                },
            }
        },
        "required": ["candidates"],
    },
}


def load_audience_config(config_path: str) -> dict:
    with open(config_path) as f:
        return yaml.safe_load(f)


def load_raw_signals(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(f"{path} not found — run signal_collector.py first")
    data = json.loads(path.read_text())
    return data["items"]


def build_prompt(audience_cfg: dict, items: list[dict]) -> str:
    audience = audience_cfg["audience"]
    questions = audience_cfg["curator_questions"]
    sprint_focus = audience_cfg.get("sprint_focus") or "(none set)"

    items_block = "\n".join(
        f"- [{i}] source={item['source']} | title={item['title']!r} | link={item['link']} | summary={item.get('summary', '')[:300]!r}"
        for i, item in enumerate(items)
    )

    return f"""You are curating raw AI/tech signals for a LinkedIn content pipeline.

AUDIENCE:
{audience['description']}

CURATOR QUESTIONS (apply all of these to every item):
{chr(10).join(f"- {q}" for q in questions)}

CURRENT SPRINT FOCUS: {sprint_focus}

RULES:
- "keep" only items that clearly pass the audience/actionability bar. When genuinely unsure, drop it — a short high-quality list beats a padded one.
- Remove fluff, announcement-heavy content, and low-signal items per the curator questions.
- relevance_score reflects fit for THIS audience specifically, not general interestingness.

SIGNAL ITEMS:
{items_block}

Call submit_curation with a verdict for every single item listed above (same count in, same count out — a "drop" item still needs an entry)."""


def curate(audience_config_path: str = AUDIENCE_CONFIG_PATH, raw_signals_path: Path = RAW_SIGNALS_PATH) -> list[dict]:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY not set — required to call Claude Opus")

    audience_cfg = load_audience_config(audience_config_path)
    items = load_raw_signals(raw_signals_path)
    prompt = build_prompt(audience_cfg, items)

    client = anthropic.Anthropic(api_key=api_key)
    response = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        tools=[CURATE_TOOL],
        tool_choice={"type": "tool", "name": "submit_curation"},
        messages=[{"role": "user", "content": prompt}],
    )

    tool_use = next(block for block in response.content if block.type == "tool_use")
    candidates = tool_use.input["candidates"]

    kept = [c for c in candidates if c["verdict"] == "keep"]
    kept.sort(key=lambda c: c["relevance_score"], reverse=True)
    return kept


def main():
    kept = curate()
    OUTPUT_PATH.parent.mkdir(exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps({"candidates": kept}, indent=2))
    print(f"Curated {len(kept)} candidates -> {OUTPUT_PATH}")
    for c in kept[:10]:
        print(f"  [{c['relevance_score']}] {c['title']}")


if __name__ == "__main__":
    main()
