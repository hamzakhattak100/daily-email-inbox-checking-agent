# Daily Email Inbox Agent

An AI agent that checks your Gmail inbox, **prioritizes** unread emails, and **drafts quick replies** from your user profile so you only review and approve.

---

## Why this approach?

- **Single script, three modes**: `python run.py` for a live one-off run, `python run.py --demo` for a fully mocked demo (no Gmail, no OpenAI, no real sends), and `python run.py --schedule` for 8 AM daily. No separate daemon or cron to configure.
- **CLI-first**: Fast to build and "just works" on your machine. No frontend build step; you see a prioritized list + drafts and type which numbers to send.
- **User profile in JSON**: Easy to edit (`name`, `role`, `tone`, `sign_off`, `constraints`). The LLM receives the full profile so drafts match your voice and rules.
- **Approve-to-send**: Nothing is sent without you choosing which drafts to send (e.g. `1 3`) and confirming each one (`y/n`), so it's safe by default.

---

## Why these tools?

| Choice                   | Reason                                                                                                              |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------- |
| **Gmail API**            | Official, stable, and supports OAuth (no app passwords). One-time browser login → `token.json`; then it just works. |
| **OpenAI (gpt-4o-mini)** | One API key in `.env`, no extra setup. Good balance of speed/cost for prioritization + short drafts.                |
| **Python + `schedule`**  | Simple to run and debug. `schedule` keeps the process alive and runs at 08:00 daily without cron.                   |
| **`python-dotenv`**      | Keeps `OPENAI_API_KEY` out of the repo; copy `.env.example` → `.env` and fill once.                                 |

---

## Run on your computer

### 1. One-time setup

```bash
cd email-agent
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Gmail API credentials

1. Go to [Google Cloud Console](https://console.cloud.google.com/) → create a project (or pick one).
2. Enable **Gmail API** (APIs & Services → Library → Gmail API → Enable).
3. Create **OAuth 2.0 credentials**: APIs & Services → Credentials → Create Credentials → OAuth client ID → Application type: **Desktop app**.
4. Download the JSON and save it as `credentials.json` in the `email-agent` folder.

> **Not needed for `--demo` mode** — demo mode uses hardcoded fake emails and bypasses Gmail entirely.

### 3. Environment and profile

```bash
cp .env.example .env
# Edit .env and set OPENAI_API_KEY=sk-...
# Optional: edit user_profile.json (name, role, tone, sign_off, constraints)
# Optional: set USER_PROFILE_PATH in .env to use a custom profile location
```

### 4. Run

**Demo mode (no Gmail, no OpenAI, no real sends — great for trying it out):**

```bash
python run.py --demo
```

- Uses 4 realistic hardcoded
