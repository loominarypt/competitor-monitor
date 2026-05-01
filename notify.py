"""Slack push + daily digest builder."""
import logging
import os

import requests

log = logging.getLogger("notify")

SLACK_WEBHOOK = os.environ.get("SLACK_WEBHOOK_URL", "")


def push_to_slack(diff: dict):
    if not SLACK_WEBHOOK:
        log.info(
            "[slack stub] %s | %s | %s",
            diff["domain"], diff["category"], diff["summary"],
        )
        return
    payload = {
        "text": (
            f":bell: *{diff['domain']}* — {diff['category']}\n"
            f"{diff['summary']}\n"
            f"_({diff['date_from']} → {diff['date_to']})_"
        )
    }
    try:
        r = requests.post(SLACK_WEBHOOK, json=payload, timeout=10)
        r.raise_for_status()
    except Exception as e:
        log.error("slack push failed for %s: %s", diff["domain"], e)


def build_digest(meaningful_diffs: list, attention_list: list) -> str:
    lines = ["=== Daily competitor digest ===", ""]
    if meaningful_diffs:
        lines.append(f"Meaningful changes ({len(meaningful_diffs)}):")
        for d in meaningful_diffs:
            lines.append(f"  - [{d['category']}] {d['domain']}: {d['summary']}")
    else:
        lines.append("No meaningful changes today.")
    lines.append("")
    if attention_list:
        lines.append(f"Needs attention ({len(attention_list)} domains failing 3+ runs):")
        for a in attention_list:
            lines.append(
                f"  - {a['domain']} ({a['attempts']} attempts, last: {a['last_error']})"
            )
    return "\n".join(lines)
