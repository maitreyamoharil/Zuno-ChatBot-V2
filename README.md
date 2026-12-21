STEPS:
python -m venv .venv
.venv\Scripts\Activate
pip install -r requirements.txt
uvicorn app:app --reload
deactivate

## Chat UI

Start FastAPI from the repository root with `uvicorn app:app --reload` after
configuring an LLM provider in the root `.env`.

In a second terminal, use Node.js 20.19+ or 22.12+ and run:

```powershell
cd frontend
npm ci
npm run dev
```

Open <http://localhost:3000>. Vite forwards `/api` and `/health` to FastAPI
on `http://127.0.0.1:8000`. Enter your user ID and name, then send your first
message to start a session. Turn on **Fetch user details** to retrieve the
entered ID from the user lookup service before creating the session. Leave it
off to create the session using just the information you entered.
ZUNO uses the fetched name, profile fields, and additional `metadata` to personalize
replies and skip questions the profile already answers. Each chat reply has at most two
sentences, with at most eight words per sentence.

For career chats, **Summarize now** saves the summary. **Proceed** generates four
career guidance sections for that same session. **Return to Chat** resumes the
conversation, and **Start My Journey** saves and closes it. Relationship chats
finish when summarized. **New chat** keeps the profile fields and starts a fresh
session on the next send.

Set the two base URLs in the root `.env`, omitting `/api/v1` from each.

```dotenv
USER_LOOKUP_URL=http://34.14.211.75:8001
CAREER_GATEWAY_URL=http://34.14.211.75:8100
```

`USER_LOOKUP_URL` serves `/api/v1/users/{user_id}`. `CAREER_GATEWAY_URL` serves
`POST /api/v1/career/subengines/overview` when the user selects **Proceed**.
The request uses the current UTC date, a 12-month horizon, and
`EXACT_REPORTED` birth-time accuracy, with engine inputs excluded. Set
`CAREER_GATEWAY_API_KEY` if the career gateway requires a key. The entered
ID must already exist to generate career guidance, including when lookup is off.

Restart FastAPI after changing either value. Environment variables inherited
by the server override its worktree's `.env`. If the request log shows a
different port, run this from the checkout and PowerShell session that starts
the backend to check the effective destination.

```powershell
python -c "from config import USER_LOOKUP_URL; print(USER_LOOKUP_URL)"
```

Run `npm run build` to output the frontend to `frontend/dist`. A deployed
frontend expects the API on the same origin. To use a separate host, set
`VITE_API_ORIGIN` before building and include the frontend origin in the
API's `ALLOWED_ORIGINS` setting.

## LLM provider

Gemini is the default. Set `GEMINI_API_KEY` in the root `.env` and leave
`LLM_PROVIDER` unset or set it to `gemini`.

To use a RunPod Pod serving a model through vLLM's OpenAI-compatible API, set:

```dotenv
LLM_PROVIDER=runpod
LLM_BASE_URL=https://<pod-id>-8080.proxy.runpod.net/v1
LLM_MODEL=Qwen/Qwen3-8B
# LLM_API_KEY=your-key-if-required
```

Use the API root and the exact served model ID. Restart FastAPI after changing
providers. `GET /health` reports the selected provider, model, and whether its
local settings are present. Career Engine gateway settings are independent.
