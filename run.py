#!/usr/bin/env python3
"""
Daily email inbox agent: fetch unread → prioritize → draft replies → review & send.

python run.py            → real Gmail + OpenAI mode
python run.py --demo     → fully mocked demo (no Gmail, no OpenAI, no real sends)
python run.py --schedule → scheduled real mode (8 AM daily)
"""
import argparse
import os
import re
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(_ROOT))
os.chdir(_ROOT)

# agent imports only needed in real mode, but safe to import always
from agent import load_profile, prioritize_and_draft


def _reply_to_address(from_header: str) -> str:
    m = re.search(r"<([^>]+)>", from_header)
    return m.group(1).strip() if m else from_header.strip()


# ── Demo data ──────────────────────────────────────────────────────────────────

def fake_test_emails() -> list[dict]:
    """Realistic sample emails for demo mode — no Gmail required."""
    return [
        {
            "id": "demo_001",
            "thread_id": "thread_001",
            "from": "Sarah Chen <sarah.chen@bigcorpvendor.com>",
            "to": "alex@startup.io",
            "subject": "Partnership proposal – Q3 integration",
            "snippet": "Hi Alex, following up on our call last week about the API integration...",
            "body_preview": (
                "Hi Alex,\n\nFollowing up on our call last week about integrating our data pipeline "
                "with your platform. We'd love to move forward. Could we schedule a 30-minute call "
                "this week to discuss pricing tiers and contract terms?\n\nBest,\nSarah"
            ),
        },
        {
            "id": "demo_002",
            "thread_id": "thread_002",
            "from": "Marcus Rivera <m.rivera@teaminternal.io>",
            "to": "alex@startup.io",
            "subject": "URGENT: Production bug – checkout flow broken",
            "snippet": "Hey Alex, we have a critical bug affecting checkout. Users can't complete...",
            "body_preview": (
                "Hey Alex,\n\nWe have a critical bug in production — the checkout flow is broken for "
                "roughly 30% of users since the last deploy. I've looped in the eng team but we need "
                "PM sign-off to roll back. Can you confirm ASAP?\n\nThanks,\nMarcus"
            ),
        },
        {
            "id": "demo_003",
            "thread_id": "thread_003",
            "from": "newsletters@productdigest.io",
            "to": "alex@startup.io",
            "subject": "Your weekly Product Digest – Top reads for PMs",
            "snippet": "This week: The art of the roadmap, saying no to stakeholders, and...",
            "body_preview": (
                "Hi there,\n\nThis week in Product Digest:\n"
                "- The art of the roadmap\n"
                "- Saying no to stakeholders gracefully\n"
                "- Top 5 tools PMs swear by in 2025\n\n"
                "Click here to read more. Unsubscribe at any time."
            ),
        },
        {
            "id": "demo_004",
            "thread_id": "thread_004",
            "from": "Jamie Park <jamie@investorfirm.vc>",
            "to": "alex@startup.io",
            "subject": "Re: Intro – seed round conversation",
            "snippet": "Alex, great chatting at the summit. We'd love to learn more about your traction...",
            "body_preview": (
                "Alex,\n\nGreat chatting at the summit last Thursday. We'd love to learn more about "
                "your current traction and roadmap. Would you be open to a 20-minute intro call next "
                "week? We're actively deploying from our new seed fund.\n\nBest,\nJamie"
            ),
        },
    ]


def fake_ai_results(emails: list[dict]) -> list[dict]:
    """
    Assign hardcoded priorities and draft replies to demo emails.
    Bypasses prioritize_and_draft() and OpenAI entirely — no API key needed.
    """
    _decisions = {
        "demo_001": {
            "priority": "medium",
            "draft_reply": (
                "Hi Sarah, thanks for following up! I'd love to continue the conversation. "
                "I need to check a few things on our end before committing to a call — "
                "I'll get back to you by end of week with availability. Best, Alex"
            ),
        },
        "demo_002": {
            "priority": "high",
            "draft_reply": (
                "Hey Marcus, thanks for flagging this. Yes, go ahead and initiate the rollback — "
                "you have PM sign-off. Let's do a quick post-mortem once it's stable. "
                "Keep me posted. Best, Alex"
            ),
        },
        "demo_003": {
            "priority": "low",
            "draft_reply": (
                "Thanks for the digest — I'll take a look when I get a moment. Best, Alex"
            ),
        },
        "demo_004": {
            "priority": "high",
            "draft_reply": (
                "Hi Jamie, great to meet you at the summit! Happy to set up a 20-minute call "
                "next week. I'll check my calendar and send a few time slots shortly. "
                "Looking forward to it. Best, Alex"
            ),
        },
    }
    order = {"high": 0, "medium": 1, "low": 2}
    for e in emails:
        decision = _decisions.get(e["id"], {"priority": "medium", "draft_reply": "(No draft.)"})
        e["priority"] = decision["priority"]
        e["draft_reply"] = decision["draft_reply"]
    emails.sort(key=lambda x: order.get(x.get("priority", "medium"), 1))
    return emails


# ── Display helpers ────────────────────────────────────────────────────────────

PRIORITY_ORDER = ["high", "medium", "low"]
PRIORITY_LABELS = {"high": "[HIGH]", "medium": "[MED] ", "low": "[LOW] "}
PRIORITY_HEADERS = {"high": "🔴  HIGH PRIORITY", "medium": "🟡  MEDIUM PRIORITY", "low": "⚪  LOW PRIORITY"}


def _print_banner(demo: bool):
    mode = "DEMO MODE — no Gmail, no OpenAI, no real sends" if demo else "LIVE MODE — Gmail + OpenAI"
    print("\n" + "═" * 62)
    print("  📬  DAILY EMAIL INBOX AGENT")
    print(f"  {mode}")
    print("═" * 62)


def _print_email(i: int, e: dict):
    label = PRIORITY_LABELS.get(e.get("priority", "medium"), "      ")
    print(f"\n  {label}  #{i}  From:    {e['from']}")
    print(f"               Subject: {e['subject']}")
    snippet = (e.get("snippet") or "")[:80]
    ellipsis = "…" if len(e.get("snippet") or "") > 80 else ""
    print(f"               Preview: {snippet}{ellipsis}")
    draft = e.get("draft_reply", "")
    if draft:
        preview = draft[:220] + "…" if len(draft) > 220 else draft
        print(f"               Draft:   {preview}")
    print("  " + "─" * 58)


def _print_grouped(emails: list[dict]):
    indexed = list(enumerate(emails, 1))
    for prio in PRIORITY_ORDER:
        group = [(i, e) for i, e in indexed if e.get("priority") == prio]
        if not group:
            continue
        print("\n" + "━" * 62)
        print(f"  {PRIORITY_HEADERS[prio]}")
        print("━" * 62)
        for i, e in group:
            _print_email(i, e)


# ── Core run logic ─────────────────────────────────────────────────────────────

def run_once(demo: bool = False):
    _print_banner(demo)

    # Load profile once here — used in real mode for AI + send
    profile = load_profile()

    if demo:
        print("\n  Loading demo emails (no Gmail)…")
        emails = fake_test_emails()
        print(f"  Loaded {len(emails)} demo email(s). Applying mock AI prioritization…")
        emails = fake_ai_results(emails)       # ← no OpenAI call
    else:
        from gmail_client import get_service, fetch_unread
        print("\n  Connecting to Gmail…")
        service = get_service()
        emails = fetch_unread(service)
        if not emails:
            print("\n  No unread emails found. Done.\n")
            return
        print(f"\n  Found {len(emails)} email(s). Calling OpenAI to prioritize and draft replies…")
        emails = prioritize_and_draft(emails, profile)  # ← real AI call

    if not emails:
        print("\n  No emails to display. Done.\n")
        return

    _print_grouped(emails)

    print("\n" + "═" * 62)
    print("  Enter email numbers to send (e.g. 1 3), or press Enter to skip.")
    raw = input("  Send drafts for: ").strip()

    if not raw:
        print("\n  No emails sent. Exiting.\n")
        return

    indices = []
    for s in raw.split():
        try:
            idx = int(s)
            if 1 <= idx <= len(emails):
                indices.append(idx - 1)
        except ValueError:
            pass

    if not indices:
        print("\n  No valid email numbers entered. Exiting.\n")
        return

    if demo:
        for idx in indices:
            e = emails[idx]
            confirm = input(
                f"\n  Are you sure you want to send reply for #{idx + 1} "
                f"(to {_reply_to_address(e['from'])})? (y/n) "
            ).strip().lower()
            if confirm == "y":
                print("  Demo mode: Reply simulated (not actually sent).")
            else:
                print(f"  Skipped #{idx + 1}.")
    else:
        from gmail_client import get_service, send_reply
        service = get_service()
        for idx in indices:
            e = emails[idx]
            to = _reply_to_address(e["from"])
            confirm = input(
                f"\n  Are you sure you want to send reply for #{idx + 1} "
                f"(to {to})? (y/n) "
            ).strip().lower()
            if confirm != "y":
                print(f"  Skipped #{idx + 1}.")
                continue
            subject = (
                "Re: " + e["subject"]
                if not e["subject"].lower().startswith("re:")
                else e["subject"]
            )
            body = e.get("draft_reply", "") + "\n\n" + profile.get("sign_off", "Best")
            try:
                send_reply(service, to, subject, body, e.get("thread_id"))
                print(f"  ✓ Sent reply for #{idx + 1} to {to}")
            except Exception as err:
                print(f"  ✗ Failed to send #{idx + 1}: {err}")

    print("\n  Done.\n")


def run_scheduled():
    import schedule
    import time
    schedule.every().day.at("08:00").do(run_once, demo=False)
    print("  Scheduler started — will run at 08:00 AM daily. Ctrl+C to stop.\n")
    while True:
        schedule.run_pending()
        time.sleep(60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Daily email inbox agent")
    parser.add_argument("--demo", action="store_true",
                        help="Demo mode: fake emails + mock AI, no Gmail, no OpenAI, no real sends")
    parser.add_argument("--schedule", action="store_true",
                        help="Run every day at 8 AM in real mode (ignores --demo)")
    args = parser.parse_args()

    if args.schedule and args.demo:
        print("  --schedule runs in real Gmail mode only. Ignoring --demo flag.")
        run_scheduled()
    elif args.schedule:
        run_scheduled()
    else:
        run_once(demo=args.demo)
