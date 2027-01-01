STEPS:
python -m venv .venv
.venv\Scripts\Activate
pip install -r requirements.txt
uvicorn app:app --reload
deactivate

## Docker deployment

For VM deployment with Docker Compose, see [DOCKER_DEPLOYMENT.md](DOCKER_DEPLOYMENT.md).
For automated CI/CD to that VM, see [GITHUB_ACTIONS_SETUP.md](GITHUB_ACTIONS_SETUP.md).
The stack builds the backend and React frontend separately, persists SQLite in a
Docker volume, and supports optional password-protected HTTPS ingress.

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
on `http://127.0.0.1:8000`. Enter your user ID (name is optional), then send your first
message to start a session. **Fetch user details** defaults to enabled for new
browser preferences so the user lookup service can supply the profile. The checkbox
remains available for manual/development sessions.
ZUNO uses the fetched name and relevant profile facts to personalize replies and avoid
repeating known questions. New Career sessions use adaptive conversation; other domains
and previously saved Career sessions retain the existing short question-plan flow.

Each model turn begins with the global language rules: English messages receive English
replies, and Hindi or Hinglish messages receive natural Roman-script Hinglish replies.
Language is selected again on every message. Neutral messages and actions without new
input retain the previously resolved language.

### Confirmed Career conversations

ZUNO keeps initial replies short, identifies a category and asks the user explicitly
whether to lock it for the conversation. Only after confirmation does Career discovery
begin. The conversation uses normalized profile facts, relevant additional metadata,
and the user's earlier answers. It asks a maximum of five follow-up questions, or
fewer if sufficient context is known. The initial confirmation does not use the budget.
**Summarize now** becomes available when discovery is ready. After the summary there is
one **Proceed to Career Engine** action. It calls the required gateway and generates
four guidance cards from the returned evidence, including available placement prospects
and validated Direction rankings. Estimates are not guarantees of placement.

The guidance screen provides **Revert back to chat** (continue asking questions about the
same saved results, with **View guidance** available) and **Proceed with the next step**
(a placeholder only; no new workflow, challenge, or closure). Previously generated
optional-engine drafts are restored to the summary/Proceed path. Historical closed
consultations remain unchanged. Other categories retain their existing discovery and
Coming soon behavior. **New chat** starts a fresh consultation.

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
