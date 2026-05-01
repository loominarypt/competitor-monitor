"""Decide whether a snapshot diff is meaningful using Claude."""
import json
import logging
import os

import anthropic

log = logging.getLogger("diff")

CLIENT = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY", ""))

SYSTEM = """You compare two snapshots of a competitor's landing/pricing page and decide if the change is meaningful for our team.

MEANINGFUL:
- pricing changed (numbers, currency, billing cycle)
- plans/tiers added or removed
- headline value-prop changed
- new product or feature launched
- new partnership / integration announced
- social proof changed materially (new logos, new metric)

NOT MEANINGFUL:
- timestamps, "last updated" strings
- carousels / ticker numbers ("1,234 customers using us today")
- tracking pixels, csrf tokens, session ids
- cookie banner text changes
- A/B test variants of the same copy
- whitespace / class name shuffles

Return JSON only, no prose, no markdown fences:
{"meaningful": true|false, "category": "pricing|product|positioning|social_proof|other|none", "summary": "<= 30 words"}
"""


def detect_meaningful_change(prev: dict, curr: dict) -> dict:
    user_msg = (
        f"PREVIOUS pricing block:\n{(prev.get('pricing_text') or '')[:3000]}\n\n"
        f"CURRENT pricing block:\n{(curr.get('pricing_text') or '')[:3000]}"
    )
    try:
        resp = CLIENT.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=300,
            system=SYSTEM,
            messages=[{"role": "user", "content": user_msg}],
        )
        text = resp.content[0].text.strip()
        # Strip ```json fences if the model adds them anyway.
        text = text.replace("```json", "").replace("```", "").strip()
        return json.loads(text)
    except Exception as e:
        log.error("claude diff failed: %s", e)
        return {
            "meaningful": False,
            "category": "other",
            "summary": f"diff classifier error: {e}",
        }
