# LinkedIn Content System — v1

Reference: `linkedin_content_system_proposal.docx` (original proposal) for full product rationale. This file is the engineering source of truth for how v1 gets built.

## What this is

A daily, cron-triggered pipeline that collects AI/LLM signals from the web plus the user's own Notion notes, filters them for the user's current LinkedIn audience, checks a performance ledger of past posts, and outputs **2 finished LinkedIn post options** (full copy + a recommended format — carousel / PDF one-pager / sticky-note graphic / single image / text-only) for the user to choose from. It is a chief-of-staff workflow, not a generic writing assistant and not a posting bot — the user always makes the final call, and nothing is ever posted automatically.

## Build status

Update this section as work lands — it's the fastest way to answer "what's actually built" without re-deriving it from git log.

| Layer | Status | Notes |
|---|---|---|
| Signal Collector | **Built, tested live, merged** (PR #1) | Pure collection, zero LLM calls — see tech stack note below |
| LinkedIn Curator | **Built, tested live, merged** (PR #2) | Verified against a real run: 38/82 raw signals kept |
| Output Composer (no format rec) | **Built, not yet run or committed** | `composer.py` exists on disk, syntax-checked only — never executed against the live API |
| Performance Ledger | Not started | |
| Review Layer | Not started | |
| Format recommendation in Composer | Not started | Deliberately deferred — build order puts a plain-copy Composer first |
| Cron scheduling | Not started | |

Repo: `github.com/kunalkumar-ai/linkedin_content_system`. Git workflow in active use: feature branch → commit → push → `gh pr create` → merge only on explicit user go-ahead (never auto-merged).

## Explicit v1 scope

**In scope:**
- Fixed, deterministic 5-step pipeline (not agentic) run once daily via cron
- Free/no-key data sources only for signals (RSS feeds, public JSON APIs) — see `config/sources.yaml`
- Notion as the source for the user's own notes
- Performance ledger built from LinkedIn's manually-exported CSV analytics, dropped in `/inbox`
- Output: 2 post options with copy + hook + angle + reason + format recommendation, written to a local markdown file

**Out of scope for v1** (do not build, do not add "just in case"):
- Agentic behavior (the LLM deciding what to search/fetch) — explicit user choice, revisit only if the fixed pipeline proves insufficient
- Automated posting to LinkedIn — the user always chooses and posts manually
- Programmatic scraping of LinkedIn/X feeds — no public API for this, ToS risk, ROI too low; substituted with RSS feeds from the same builders' blogs/newsletters
- Email/Slack delivery — output lands as a local file for v1; revisit once the pipeline itself is validated
- A generic plugin system for adding new source types "for the future" — add sources by editing `config/sources.yaml`

## Tech stack

- **Python** — explicit user choice, matches the rest of the user's projects (`rag_agent`, hackathon pipeline)
- **Claude Sonnet 5** (Performance Ledger parsing, not built yet) and **Claude Opus** (Curator, Review, Output Composer) via the official `anthropic` Python SDK — the design originally called for Sonnet 5 to normalize/summarize raw signals too, but that step was deliberately dropped from the Signal Collector as built: it's pure free collection with zero LLM calls, which turned out to be good enough going into the Curator
- **Storage**: flat JSON files for per-run ephemeral state, SQLite for the persistent performance ledger
- **Scheduling**: cron (system crontab), not a task queue — single daily run, no concurrency to manage
- **No database beyond SQLite**, no web framework — this is a script pipeline, not a service

## Architecture

```
cron (daily)
        │
        ▼
[Signal Collector]  (no LLM call — pure free collection, as built)
   reads: config/sources.yaml (RSS/APIs), Notion notes
        │  raw_signals.json
        ▼
[LinkedIn Curator]  (Opus)
   reads: config/audience.yaml
        │  curated_candidates.json
        ▼
[Performance Ledger]  (Sonnet 5, parses inbox/*.csv → ledger.db)
        │  (joined with curated_candidates.json)
        ▼
[Review Layer]  (Opus)
        │  insights.json
        ▼
[Output Composer]  (Opus)
        │  outputs/YYYY-MM-DD.md  (2 post options + format rec)
        ▼
Local markdown file (user reviews manually)
```

**Components**

| Component | Responsibility | Input | Output | Model |
|---|---|---|---|---|
| Signal Collector | Fetch raw signals from RSS/APIs + Notion notes | `config/sources.yaml`, Notion API | `data/raw_signals.json` | none (as built) |
| LinkedIn Curator | Filter signals for audience/sprint fit | `raw_signals.json`, `config/audience.yaml` | `data/curated_candidates.json` | Opus |
| Performance Ledger | Parse CSV exports into structured post history | `inbox/*.csv` | `data/ledger.db` (SQLite) | Sonnet 5 |
| Review Layer | Extract what worked/didn't from history | `ledger.db` + `curated_candidates.json` | `data/insights.json` | Opus |
| Output Composer | Write final copy + pick a format per post | `insights.json` + top candidates | `outputs/YYYY-MM-DD.md` | Opus |

**Interfaces**
- A single orchestrator (`run.py`) calls each layer as a plain Python function, in sequence — no queue, no service boundary, at this scale.
- Each LLM step is one `anthropic` SDK call with the model pinned per the table above.
- Layers hand off via JSON files on disk — deliberately inspectable/debuggable, not passed in-memory only.

**Storage**
- `data/raw_signals.json`, `data/curated_candidates.json`, `data/insights.json` — ephemeral, overwritten each run
- `data/ledger.db` (SQLite) — persistent: topic, hook, angle, format, publish date, engagement metrics, notes
- `config/audience.yaml` — audience traits + curator questions (from the original proposal doc)
- `config/sources.yaml` — RSS feeds + free API endpoints
- `inbox/*.csv` — where the user drops LinkedIn's exported analytics
- `outputs/YYYY-MM-DD.md` — archived final output per run

## Folder structure

```
linkedin_content_system/
├── CLAUDE.md
├── config/
│   ├── audience.yaml
│   └── sources.yaml
├── data/                    # generated, gitignored except ledger schema
├── inbox/                   # user drops LinkedIn CSV exports here
├── outputs/                 # generated markdown output per run
├── signals/
│   ├── rss_fetcher.py       # built — RSS feed fetching (builders, newsletters, lab blogs)
│   ├── arxiv_fetcher.py     # built
│   ├── hn_fetcher.py        # built
│   ├── github_trending_fetcher.py  # built
│   └── notion_notes.py      # built — stub, fails cleanly until NOTION_TOKEN + database_id/page_id set
├── signal_collector.py      # built — orchestrates signals/* → raw_signals.json
├── curator.py                # built, tested live
├── composer.py                # built, NOT yet run against the live API or committed
├── ledger.py                  # not started
├── review.py                  # not started
├── run.py                   # not started — daily entry point, calls all steps in order once they all exist
└── requirements.txt
```

## Software principles for this project

- **No agentic behavior.** Every LLM call has a fixed prompt template and fixed input/output shape. The LLM never decides which sources to check or when to stop — that's config, not judgment. Don't blur this line even if it seems more "capable."
- **Free sources by default.** Every entry in `config/sources.yaml` must be a free/no-key API or public RSS feed. Adding anything that costs money (a paid API tier, a metered service) requires asking the user first — no exceptions, even for small amounts.
- **No auto-posting, ever.** The pipeline's job ends at writing the output file. Nothing in this codebase should ever call a LinkedIn posting API.
- **Layers hand off via files, not in-memory state.** Makes every run fully inspectable after the fact — if the output looks wrong, you can check exactly which layer's file looks wrong first.
- **No speculative abstraction.** Don't build a generic "source connector" plugin interface. `config/sources.yaml` + a handful of fetcher functions is enough for the source types in scope; add fetcher functions as needed, don't build a framework in advance.

## Decision records

| Decision | Why |
|---|---|
| Fixed workflow, not agentic | Explicit user choice — the 5 layers already have clear single responsibilities from the original proposal; agentic behavior trades predictability/cost-control for flexibility this pipeline doesn't need. |
| Python | Explicit user choice, matches the rest of the user's project portfolio. |
| Daily cron trigger | Explicit user choice. |
| CSV-export-based ledger, not scraping | LinkedIn has no public API for personal post analytics; a manual CSV export is the only zero-ToS-risk option. |
| Builder/creator signal via RSS, not LinkedIn/X scraping | No public API for reading others' feeds on either platform; scraping violates ToS and breaks constantly for low reliability payoff. Substituted with the builders' own blogs/newsletters, which mostly have RSS. |
| Local markdown file output (not email/Slack) for v1 | No delivery channel had been decided; defaulted to the simplest option with no external service to configure. Revisit once the pipeline itself is validated. |
| Signal Collector does no LLM normalization (built without the originally-planned Sonnet 5 step) | Raw items were clean enough structurally that the Curator's Opus call could work directly off them; adding a summarization pass would be a second paid call for marginal benefit. Revisit if Curator prompt size becomes a problem. |
| RSS feed URLs verified against live page source before shipping, not guessed from convention | 5 of the original 14 URLs were wrong despite looking plausible (e.g. `hamel.dev/rss.xml` 404s — real path is `/index.xml`, only discoverable via the site's own `<link rel="alternate">` tag). Two sources (Anthropic news, The Batch) turned out to have no public RSS feed at all and were dropped rather than shipped broken. |
| RSS fetcher applies a recency cutoff (`rss_lookback_days: 3` in `config/sources.yaml`) | OpenAI's and Hugging Face's blog feeds serve their entire history, not just recent posts — first uncapped run pulled 2,487 items instead of the ~90 actually relevant to a daily cadence. Also protects the (paid) Curator step downstream from an inflated prompt. |
| GitHub source queries one topic per request instead of one `OR`-joined query | GitHub's REST Search API doesn't support `OR` across qualifiers — it either 422s or silently matches 0 results depending on how it's phrased. Per-topic queries, deduped by repo, actually work. |
| Curator/Composer use a forced tool call (`tool_choice`) for structured output, not prompt-only JSON | Same reliability principle as `eu_ai_act` — enforces the output shape at the API level instead of hoping the model formats JSON correctly. |
| Curator/Composer explicitly check `response.stop_reason` before trusting output | A `max_tokens` cap that's too low for the schema size truncates the tool-call JSON silently — the SDK returns an empty/unusable `tool_use.input` rather than raising an error. Caught this in the Curator's first live run (default 4096 was way too low for ~82 items; raised to 16000). The Composer checks for this explicitly and raises rather than writing bad output. |

## Build order

1. Signal Collector + Notion notes path → `raw_signals.json` (prove the core data path)
2. Curator (single Opus call, filter/rank)
3. Output Composer producing 2 posts **without** format recommendation yet — validate end-to-end manually
4. Add format recommendation to Composer
5. Ledger (start with manual entry, not CSV parsing) + Review layer
6. Wire cron once manual runs are trustworthy
7. Swap CSV parsing in for manual ledger entry, once the rest is stable

## Git conventions

*(Matches the convention used in `eu_ai_act` — see that project's `CLAUDE.md` for the original.)*

### Branching
- Create a feature branch → commit work → push → merge to `main`
- Never commit directly to `main`
- Branch per feature/step: `feat/signal-collector`, `feat/curator`, `feat/ledger`, etc.
- Merge to `main` via PR when a step is complete and tested

### When to commit
- After each working session
- After each implementation step from the build order is complete
- After any significant working state (e.g. a fetcher works end-to-end, tests passing)
- Never commit broken/half-working code to a branch others might pull

### Commit message format
`type(scope): short description` — subject line under 72 chars, no period at end.

| Type | When |
|---|---|
| `feat` | New capability (a fetcher, a pipeline layer, output formatting) |
| `fix` | Bug fix |
| `test` | Adding or updating tests |
| `chore` | Config, tooling, dependency updates |
| `refactor` | Code change with no behaviour change |
| `data` | Ledger schema changes, source list updates |
| `docs` | CLAUDE.md, comments only |

Examples:
```
chore: scaffold project structure and config files
feat(signals): add RSS fetcher for builder blogs and newsletters
feat(signals): add arXiv, HN, and GitHub Trending fetchers
fix(ledger): handle malformed rows in LinkedIn CSV export
docs: document architecture and build order in CLAUDE.md
```

### What is committed / not committed
- **Commit:** all source (`signals/`, `*.py`), `config/*.yaml`, `requirements.txt`, `CLAUDE.md`
- **Never commit:** `.env` (API keys/tokens), `data/*.json`, `data/ledger.db`, `inbox/*.csv` (personal analytics data), `outputs/*.md` (personal content drafts)
