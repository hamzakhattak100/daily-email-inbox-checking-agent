"""
Prioritize emails and generate draft replies using OpenAI and user profile.
"""
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

USER_PROFILE_PATH = os.environ.get("USER_PROFILE_PATH", "user_profile.json")


def load_profile():
    path = Path(USER_PROFILE_PATH)
    if not path.exists():
        return {"name": "User", "tone": "Professional and concise.", "sign_off": "Best"}
    with open(path) as f:
        return json.load(f)


def prioritize_and_draft(emails: list[dict], profile: dict) -> list[dict]:
    """
    Call OpenAI to assign priority (high/medium/low) and a short draft reply for each email.
    Returns same list with added "priority" and "draft_reply" keys.
    """
    if not emails:
        return []
    client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
    if not client.api_key:
        raise ValueError("OPENAI_API_KEY not set. Add it to .env (see .env.example).")
    profile_str = json.dumps(profile, indent=2)
    emails_str = json.dumps(
        [{"from": e["from"], "subject": e["subject"], "body_preview": e["body_preview"][:800]} for e in emails],
        indent=2,
    )
    prompt = f"""You are an email assistant. Given the user's fact profile and a list of unread emails:

User profile:
{profile_str}

Unread emails (body_preview may be truncated):
{emails_str}

For each email, output valid JSON only, no markdown, with this exact structure (one object per email, same order):
[
  {{ "priority": "high" | "medium" | "low", "draft_reply": "2-4 sentence reply in the user's voice, no subject/headers" }},
  ...
]

Rules:
- priority: high = needs quick reply or is from important person/urgent; low = newsletter, marketing, can wait.
- draft_reply: write as the user would, using their tone and sign-off. Match the profile constraints. Keep it short.
"""
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
    )
    text = resp.choices[0].message.content.strip()
    # Strip markdown code block if present
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    try:
        decisions = json.loads(text)
    except json.JSONDecodeError:
        decisions = [{"priority": "medium", "draft_reply": "(Could not generate reply.)"} for _ in emails]
    if len(decisions) != len(emails):
        decisions = (decisions + [{"priority": "medium", "draft_reply": "(No draft.)"}])[: len(emails)]
    for e, d in zip(emails, decisions):
        e["priority"] = d.get("priority", "medium")
        e["draft_reply"] = d.get("draft_reply", "")
    # Sort by priority order: high, medium, low
    order = {"high": 0, "medium": 1, "low": 2}
    emails.sort(key=lambda x: order.get(x.get("priority", "medium"), 1))
    return emails
