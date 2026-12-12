STEPS:
python -m venv .venv
.venv\Scripts\Activate
pip install -r requirements.txt
uvicorn app:app --reload
deactivate

## Chat UI

Start FastAPI from the repository root with `uvicorn app:app --reload`. Set
`GEMINI_API_KEY` in the root `.env` to enable chat replies and summaries.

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
