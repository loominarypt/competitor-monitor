# competitor-monitor (v1)

A small daily-cron system to watch ~50 competitor sites and surface meaningful changes (pricing, positioning, new products) without drowning in cookie-banner noise.

Built as a v1 in response to a brief: *"Monitor 50 competitor domains for landing page and pricing changes, alert when something meaningful changes."*

Designed to be readable in 10 minutes. ~400 LOC total.

## Architecture

```
competitors.csv  →  scrape.py  →  SQLite (snapshots)
                                       │
                                       ▼
                                    diff.py  →  Claude API
                                       │
                                       ▼
                                  SQLite (diffs)
                                       │
                                       ▼
                                   notify.py  →  Slack + digest
```

Three independent passes (`--phase scrape|diff|notify|all`) so any one can be re-run in isolation. State lives entirely in SQLite — no Redis, no queues for v1.

## What counts as "meaningful"

Cheap pre-filter, then expensive LLM filter:

1. **Hash diff first.** Normalize HTML (strip comments, dynamic timestamps, csrf tokens, session/build ids, nonces), SHA256 it. No diff, no LLM call. Cuts ~80% of false positives for free.
2. **Pricing-block extraction.** Locate `[id*=pricing]`, `[class*=pricing]`, `[class*=plan-card]`, etc. Hand the extracted text (not the full page) to Claude — keeps token cost down and noise low.
3. **Claude classifier.** Returns `{meaningful, category, summary}`. Categories: `pricing | product | positioning | social_proof | other | none`. The system prompt explicitly excludes carousels, ticker numbers, and A/B variants of the same copy.

Net: ~50 sites/day, only the small subset with hash drift hits the LLM, only the meaningful ones reach Slack.

## Reliability

- **Retries with backoff.** Each fetch retries 3× with exponential backoff (2s/4s/8s) before giving up.
- **Failure tracking.** Failed domains land in `failed_runs`. After 3 consecutive misses, `needs_attention=1`.
- **Targeted re-runs.** `python main.py --rerun-failed` re-scrapes only the attention list — no full pipeline rerun needed.
- **Digest surfaces everything.** The daily digest lists meaningful changes *and* the attention list, so silent failures aren't possible.
- **Idempotent storage.** `UNIQUE(domain, fetched_at)` on snapshots — safe to re-run any pass on the same day.

## Run it

```bash
pip install -r requirements.txt
playwright install chromium
cp .env.example .env  # fill in keys
python main.py
```

Schedule via cron / GitHub Actions / Render cron — anything that runs daily.

## What v2 would add

Deliberately not in v1:

- Per-domain pricing selectors (auto-discovery → manual override file).
- Visual diff on screenshots (pixelmatch) for sites that hide pricing behind JS the LLM can't see.
- Per-domain backoff on persistent failures (don't keep hammering a 403).
- Slack thread replies for human-in-the-loop ("yes / no / re-classify" → fed back into the prompt).
- Move SQLite → Postgres only when concurrent runs become a thing.

v2 only after v1 is boring.

## File map

| file | purpose |
|---|---|
| `main.py` | orchestrator + CLI |
| `scrape.py` | Playwright fetch, normalize, extract pricing text |
| `diff.py` | Claude classifier for meaningful change |
| `db.py` | SQLite operations |
| `notify.py` | Slack push + digest builder |
| `schema.sql` | DB schema |
| `competitors.csv` | input list (domain,url) |
