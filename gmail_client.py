"""
Gmail API client: fetch unread emails and send replies.
Uses OAuth2; credentials.json + one-time browser login → token.json.
"""
import os
import base64
from email.mime.text import MIMEText

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]
TOKEN_PATH = "token.json"
CREDENTIALS_PATH = "credentials.json"


def get_service():
    """Build Gmail API service with stored or new OAuth credentials."""
    creds = None
    if os.path.exists(TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDENTIALS_PATH):
                raise FileNotFoundError(
                    f"Missing {CREDENTIALS_PATH}. Download from Google Cloud Console:\n"
                    "1. Create a project → Enable Gmail API\n"
                    "2. Create OAuth 2.0 credentials (Desktop app)\n"
                    "3. Download JSON and save as credentials.json here."
                )
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_PATH, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_PATH, "w") as f:
            f.write(creds.to_json())
    return build("gmail", "v1", credentials=creds)


def _parse_headers(msg):
    headers = msg.get("payload", {}).get("headers", [])
    return {h["name"].lower(): h["value"] for h in headers}


def _get_body(msg):
    payload = msg.get("payload", {})
    if "body" in payload and payload["body"].get("data"):
        return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="replace")
    for part in payload.get("parts", []):
        if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"):
            return base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", errors="replace")
    return "(no body)"


def fetch_unread(service, max_results=20):
    """Fetch unread messages; return list of dicts with id, from, to, subject, snippet, body."""
    result = (
        service.users()
        .messages()
        .list(userId="me", q="is:unread", maxResults=max_results)
        .execute()
    )
    messages = result.get("messages", [])
    out = []
    for m in messages:
        full = service.users().messages().get(userId="me", id=m["id"], format="full").execute()
        headers = _parse_headers(full)
        body = _get_body(full)
        out.append(
            {
                "id": m["id"],
                "thread_id": m.get("threadId"),
                "from": headers.get("from", ""),
                "to": headers.get("to", ""),
                "subject": headers.get("subject", ""),
                "snippet": full.get("snippet", ""),
                "body_preview": (body[:500] + "…") if len(body) > 500 else body,
            }
        )
    return out


def send_reply(service, to: str, subject: str, body: str, thread_id: str = None):
    """Send a reply in the same thread. Plain text only."""
    msg = MIMEText(body, _subtype="plain", _charset="utf-8")
    msg["to"] = to
    msg["subject"] = subject
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    payload = {"raw": raw}          # ← was `body = {"raw": raw}`, collided with parameter
    if thread_id:
        payload["threadId"] = thread_id
    service.users().messages().send(userId="me", body=payload).execute()
