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
entered ID from the Career Engine gateway before creating the session. Leave it
off to create the session using just the information you entered.

For career chats, **Summarize now** saves the summary. **Proceed** generates four
career guidance sections for that same session. **Return to Chat** resumes the
conversation, and **Start My Journey** saves and closes it. Relationship chats
finish when summarized. **New chat** keeps the profile fields and starts a fresh
session on the next send.

Set `CAREER_GATEWAY_URL` in the root `.env` to the gateway base URL (without
`/api/v1`). Set `CAREER_GATEWAY_API_KEY` there if the gateway requires an API key.
The entered ID must already exist at the gateway to generate career guidance,
including when the lookup is off.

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
