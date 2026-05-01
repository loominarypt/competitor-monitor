"""
Competitor monitor v1.

Three independent passes — scrape, diff, notify — orchestrated end-to-end
or runnable individually so any one can be re-tried in isolation.

Usage:
    python main.py                   # full pipeline
    python main.py --phase scrape    # just scrape
    python main.py --phase diff      # just diff
    python main.py --phase notify    # just notify
    python main.py --rerun-failed    # re-scrape only domains in attention list
"""
import argparse
import logging
from datetime import datetime, timezone

from db import (
    init_db,
    list_competitors,
    save_snapshot,
    get_latest_two_snapshots,
    mark_failure,
    get_attention_list,
    list_unnotified_diffs,
    mark_notified,
    save_diff,
)
from scrape import fetch_with_retry
from diff import detect_meaningful_change
from notify import push_to_slack, build_digest

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("monitor")


def scrape_pass(db_path: str, competitors_csv: str, only=None):
    today = datetime.now(timezone.utc).date().isoformat()
    for domain, url in list_competitors(competitors_csv):
        if only and domain not in only:
            continue
        log.info("fetching %s", domain)
        try:
            result = fetch_with_retry(url, max_attempts=3)
            save_snapshot(db_path, domain, today, result)
        except Exception as e:
            log.error("failed %s after retries: %s", domain, e)
            mark_failure(db_path, domain, str(e))


def diff_pass(db_path: str, competitors_csv: str):
    for domain, _ in list_competitors(competitors_csv):
        snaps = get_latest_two_snapshots(db_path, domain)
        if len(snaps) < 2:
            continue
        curr, prev = snaps[0], snaps[1]
        if prev["html_hash"] == curr["html_hash"]:
            continue  # cheap pre-filter, skip the LLM call
        verdict = detect_meaningful_change(prev, curr)
        save_diff(db_path, domain, prev["fetched_at"], curr["fetched_at"], verdict)
        log.info(
            "diff %s: meaningful=%s (%s)",
            domain, verdict.get("meaningful"), verdict.get("category"),
        )


def notify_pass(db_path: str):
    diffs = list_unnotified_diffs(db_path, meaningful_only=True)
    for d in diffs:
        push_to_slack(d)
        mark_notified(db_path, d["id"])
    digest = build_digest(diffs, get_attention_list(db_path))
    log.info("\n%s", digest)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="monitor.sqlite")
    parser.add_argument("--competitors", default="competitors.csv")
    parser.add_argument(
        "--phase",
        choices=["scrape", "diff", "notify", "all"],
        default="all",
    )
    parser.add_argument(
        "--rerun-failed",
        action="store_true",
        help="Re-scrape only domains currently in the needs-attention list",
    )
    args = parser.parse_args()

    init_db(args.db)

    only = None
    if args.rerun_failed:
        only = [r["domain"] for r in get_attention_list(args.db)]
        log.info("re-running %d failed domains", len(only))

    if args.phase in ("scrape", "all"):
        scrape_pass(args.db, args.competitors, only=only)
    if args.phase in ("diff", "all"):
        diff_pass(args.db, args.competitors)
    if args.phase in ("notify", "all"):
        notify_pass(args.db)


if __name__ == "__main__":
    main()
