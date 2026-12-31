# ZUNO orchestration build plan and Codex handoff

## Current checkpoint: confirmed, mandatory-engine Career flow

The latest product flow supersedes the challenge-draft experiment. Every topic is
explicitly confirmed before discovery. New Career sessions use a `CareerConversation`
LangGraph node, relevant profile metadata, and a maximum of five short follow-up
questions. The summary is saved before the user sees a single Proceed action; the
Career Engine overview is mandatory. Saved guidance remains available when the user
reverts to chat to ask follow-up questions. The next-step button is a placeholder only:
no challenge or downstream workflow is implemented. Historical challenge drafts restore
at summary/Proceed, and legacy closed consultations are preserved. The remaining plan
below records earlier milestones and legacy behavior.

Acceptance checks for live-model evaluation (in addition to mocked regression tests):

| Reference case | Behavior to verify |
| --- | --- |
| First job | Discover actual interests and evidence, such as a project, before proposing options. |
| Leadership | Separate the immediate promotion trigger from the desire for ownership and income continuity. |
| Career restart | Recognize informal experience and respect available hours and personal milestones. |
| Family business | Explore decision authority, demand, permissions and financial constraints before commitments. |
| Filmmaking | Explore creative and technical strengths without assuming a sudden transition is required. |
| Exam preparation | Respect the user's desire to earn while continuing preparation. |
| Layoff | Address the immediate family conversation before proposing a short job-search plan. |
| Relocation offer | Clarify actual work, compensation and schedule instead of assuming the higher offer is best. |
| Course choice | Explore curiosity and eligibility while preserving options. |
| Automation | Find demonstrated review skills and propose an approved, realistic experiment. |

All cases must support a conversationally appropriate number of turns, no unsupported
profile inferences, explicit category confirmation, and the mandatory engine step. The mocked API tests in
`tests/test_adaptive_career.py` verify lifecycle and persistence, not actual model quality.

## Start here

| Checkpoint | Recorded state |
| --- | --- |
| Repository | `Zuno-ChatBot-V2` |
| Checkout at handoff | Branch `malay`, commit `e74ce19`, with an existing user edit in `SystemPrompt.py` |
| Project status | Phase 5 Coming soon flow verified. Remaining external integrations are deferred. |
| Last completed milestone | The Career adapter is wired through orchestration. All 35 backend tests and the local browser guidance walkthrough passed with mocked services. |
| Next implementation task | Resume external integrations when requested. |
| External engine dependency | Career has a gateway contract in the repository. Relationship, Health, Wealth, Finance, Growth, and Other have no supplied external engine contracts. |

On another machine, open the ZUNO checkout and give Codex this file with the request below. The checkout supplies the application code. Bring over any uncommitted work through your normal Git workflow and configure local credentials separately. This plan uses repository-relative paths and contains no credentials or live user data.

> Read `ZUNO_ORCHESTRATION_BUILD_PLAN.md` and resume from its latest verified checkpoint. Check the live repository, preserve existing work, and update the handoff as you complete the next phase.

Use the recorded branch and commit to identify the original baseline. If the checkout has moved forward, inspect the current code and Git diff before deciding which checklist items remain. Preserve the user's `SystemPrompt.py` changes if they are present on that checkout. Add a progress entry after each verified phase so the next session can pick up from the actual state of the code.

## 1. Complete system design prompt for Codex

> You are implementing the next version of ZUNO in the existing `Zuno-ChatBot-V2` repository. Use this document as the design and handoff. Inspect `git status`, applicable repository instructions, the current source, and tests before editing. The code and the user's latest instructions govern where the recorded baseline differs from the live checkout. Preserve existing work. When asked to resume implementation, start at the first incomplete step confirmed by the repository and the progress log. If the request is for review or planning, leave application code untouched.
>
> Build a dedicated orchestration layer for every structured model task. Keep FastAPI responsible for the HTTP API and request/session coordination. Keep LangGraph responsible for the conversation workflow and SQLite responsible for persisted state. Keep the existing React frontend, Gemini and RunPod provider options, and Career Engine gateway. Use the current working flows as regression fixtures.
>
> Implement six orchestration responsibilities: intent detection, context building, safety guardrails, agent routing, decision aggregation, and response composition. Register each prompt under a named task with an input contract, output schema, permitted workflow stage, context requirements, and engine policy. Reuse the current shared persona and provider adapter. Make supported domain overrides explicit and keep the task schemas consistent across domains. Apply the repository's ZUNO conversation prompting guidance if available. Ground questions in the concern, profile, and conversation, skip facts already supplied, and ask one focused question at a time.
>
> Register Career, Relationship, Health, Wealth, Finance, Growth, and Other. Each domain has its own agent configuration and engine binding. Use one confirmed domain per session. Identify the concern with a shared prompt, ask the user to confirm, and route deeper discovery only after confirmation. Treat a correction as a new proposal. Support unrelated requests, small talk, and profile questions as intents. Reserve Other for meaningful personal concerns outside the six named domains.
>
> Use the existing Career provider contract for its real engine adapter. Preserve the Career question bank, summary, Proceed action, four guidance cards, Return to Chat action, Start My Journey action, and saved session restore. Preserve Relationship's current finish-at-summary behavior until guidance is explicitly enabled for it. Enable discovery and summary for new domains independently of external engine availability. Leave an external binding unavailable until its service contract and credentials are supplied. Implement engine integrations one at a time and test their success, partial results, failure, and retry paths before enabling them.
>
> Enforce domain safety rules and provide an urgent-safety path that can interrupt ordinary chat progression. Keep data passed to models and engines task-specific. Treat external engine results and user profile values as data. Validate model and engine responses before persistence and preserve the last successful state if generation fails. Reuse the existing chat reply limits, response shapes, workflow fields, and session behavior for existing clients. Keep provider details, internal prompts, credentials, and sensitive session contents out of operational logs and user-facing errors.
>
> Start with the smallest migration that runs current traffic through the new layer. Then enable new domains, migrate the Career Engine behind its binding, and connect additional engines where contracts exist. Run the relevant checks after each phase. Update the checklist and progress log with the files changed, commands run, results, remaining dependencies, and the next concrete task. If an engine contract is missing, complete the independent work and record exactly what is needed for that integration.

This is the engineering prompt for a Codex session. At runtime, the app should resolve the shared persona, registered task prompt, domain instructions, safety rules, and scoped input context through the orchestration layer.

## 2. Current application and compatibility baseline

| Area | Already implemented | Source |
| --- | --- | --- |
| HTTP and session lifecycle | Session creation and restore, chat, summarize, Career guidance, resume, close, and health. Per-session mutation locks are process-local. | [`app.py`](app.py) |
| Workflow | Separate LangGraph chat and summary graphs. Chat routes identification and confirmation to discovery. | [`graph.py`](graph.py), [`state.py`](state.py) |
| Prompts and provider | Shared persona and stage prompts. A common model-call helper adds profile context. Structured calls can use Gemini or RunPod. | [`SystemPrompt.py`](SystemPrompt.py), [`Nodes/common.py`](Nodes/common.py), [`Services/llm.py`](Services/llm.py) |
| Domain routing | Only `career` and `relationship` are routable consultation categories. | [`Nodes/schemas.py`](Nodes/schemas.py), [`Nodes/InitialQueryIdentification.py`](Nodes/InitialQueryIdentification.py) |
| Discovery and output | Career uses a five-question plan with a 25-question bank and replacement generation. Relationship uses a shorter generated plan with fallbacks. Both can produce a structured summary. | [`Nodes/MoreInsights.py`](Nodes/MoreInsights.py), [`Nodes/career_question_bank.py`](Nodes/career_question_bank.py), [`Nodes/SummarizeConversation.py`](Nodes/SummarizeConversation.py) |
| External data | Optional user profile lookup during session creation. Career Engine overview during Career guidance generation. These are separate integrations. | [`Services/career_gateway.py`](Services/career_gateway.py), [`Services/career_guidance.py`](Services/career_guidance.py) |
| Persistence | `sessions` stores active and closed state. Closing a session writes the completed `consultations` record in the same SQLite transaction. | [`Services/storage.py`](Services/storage.py) |
| Browser | React chat and Career guidance screens, a tab cache, and a local pointer used to restore an active session from the API. | [`frontend/src/App.jsx`](frontend/src/App.jsx), [`frontend/src/CareerGuidance.jsx`](frontend/src/CareerGuidance.jsx) |

Use source and tests for current behavior. Some endpoint and persistence descriptions in [`BACKEND_API_WORKFLOW.md`](BACKEND_API_WORKFLOW.md) reflect an earlier version.

## 3. Complete target design

### Data flow and ownership

```mermaid
flowchart TD
    User[User] <--> UI[React chat and guidance]
    UI <--> API[FastAPI]
    API <--> DB[(SQLite sessions and consultations)]
    API <--> Workflow[LangGraph and guidance handlers]
    Workflow <--> Core[Orchestration core]
    Core <--> Provider[Gemini or RunPod]
    Core <--> Agent[Confirmed domain agent]
    Agent <--> Binding[Domain engine binding]
    Binding <--> Engine[External domain engine when enabled]
    API <--> Lookup[Optional user lookup]
```

The API loads the session, validates ownership and lifecycle, and coordinates saves. LangGraph or the guidance handler requests an orchestration task. The orchestrator resolves the task and the confirmed agent where applicable. It builds scoped context, applies guardrails, collects any permitted engine evidence, and sends the structured result back to the workflow. The workflow applies the state transition and returns the response through FastAPI. The workflow's save is the commit point for state changes.

| Orchestration responsibility | Required behavior |
| --- | --- |
| Intent detection | Handle initial classification, confirm/correct, pending-question assessment, profile queries, small talk, and out-of-scope requests. Keep intent and selected domain separate. |
| Context builder | Reuse profile normalization. Select fields and recent messages per task. Supply the original concern and relevant answers to discovery and summary. Send the engine its own allowlisted request rather than the full conversation state. |
| Safety guardrails | Apply a shared policy across all domains and explicit health, relationship, and money-related boundaries where relevant. Support an urgent-safety outcome before committing workflow updates. Validate output schemas and response constraints. |
| Agent router | Consult one domain registry. Initial identification and confirmation use shared tasks. A confirmed domain selects discovery, summary, and enabled guidance behavior. An invalid or ambiguous route stays in clarification. |
| Decision aggregator | Keep user facts, model interpretation, and engine evidence distinct. Preserve engine confidence, warnings, and unavailable results. Assemble validated output and the proposed state update for the caller. |
| Response composer | Reuse chat sentence and question rules, summary formatting, and the existing Career guidance shape. Use one focused question when the turn needs one. Preserve chat progress and action flags that React uses. |

### Task and prompt registry

Names below are proposed identifiers. Match local naming conventions when implementing. The registry must make each call site auditable without duplicating prompt text across handlers.

| Task | Context and output | Engine policy |
| --- | --- | --- |
| `identify_intent` | Latest message, recent context, and available profile facts → intent, optional candidate category, acknowledgement or clarifier | No external engine |
| `confirm_category` | Proposed category and latest message → confirm, correct, clarify, or other intent | No external engine |
| `plan_discovery` | Confirmed domain, goal, profile, and history → opening and validated question plan. Career additionally uses the 25-question bank. | No external engine |
| `replace_career_questions` | Known facts, excluded IDs, and selected questions → distinct replacements for missing plan slots | No external engine |
| `assess_discovery_answer` | Current question, later planned questions, and current turn → intent and applicable answers | No external engine |
| `summarize_consultation` | Confirmed category, original concern, profile, answers, and relevant conversation → `your_question` and `what_we_understand` | No external engine |
| `generate_guidance` | Saved summary, relevant answers, and validated evidence → domain guidance payload | Invoke the enabled domain binding after explicit Proceed. Preserve the Career payload on its existing endpoint. |
| `answer_follow_up` | Saved summary and guidance, recent turns, and latest question → bounded chat reply | Reuse saved guidance and any evidence retained with it. Preserve the existing bounded retry behavior. |

Register task-specific runtime instructions separately from the user-supplied context. Reuse shared prompt rules, and attach domain instructions only where they apply. Domain overrides may add guidance, schemas for new guidance screens, or narrower context requirements. Shared task constraints still govern the common chat and summary contracts.

### Domains and engine bindings

| Domain ID | Classification scope | First working path | External status |
| --- | --- | --- | --- |
| `career` | Work, jobs, career direction, or study decisions tied to a career | Existing bank-based discovery, summary, guidance, and follow-up | Adapt the existing Career Engine gateway |
| `relationship` | Partners, family, friends, communication, and boundaries | Existing discovery and summary, with domain-specific policy | Contract needed |
| `health` | Physical or mental wellbeing and navigating care | Discovery and summary with scope and urgent escalation rules | Contract needed |
| `wealth` | Investing goals, long-term assets, and preserving or building wealth | Discovery and summary focused on goals, horizon, and risk | Contract needed |
| `finance` | Income, expenses, debt, budgeting, bills, and cash flow | Discovery and summary focused on near-term needs and constraints | Contract needed |
| `growth` | Habits, confidence, personal learning, and development | Discovery and summary focused on goals, barriers, and previous attempts | Contract needed |
| `other` | A meaningful personal concern outside the other categories | General personal discovery and summary | Contract needed |

Use a small in-code registry for domain capabilities, prompt overrides, and engine bindings. Keep service settings in server-side configuration. An engine binding can be available, unavailable, or intentionally inactive for a given task. The app can run domain-specific discovery and summary without external evidence. Generate no placeholder scores, forecasts, or engine recommendations.

For each additional integration, record the service owner, endpoint and version, authentication mechanism, permitted request fields, response schema, representative fixtures, timeout behavior, and expected handling of partial or stale results. Decide what can be persisted and displayed before enabling a new guidance screen. If a domain engine itself must be built, define its rules and evidence requirements with the owner before writing the adapter.

Career already calls `POST /api/v1/career/subengines/overview`. Preserve its user ID, current UTC date, 12-month horizon, `EXACT_REPORTED` birth-time accuracy, and input exclusion setting. Retain the existing handling for an overview that lacks displayable Direction rankings. `USER_LOOKUP_URL` is for the separate optional profile lookup. Use the existing configuration keys without copying local key values into this plan.

### Session flow and API compatibility

```mermaid
flowchart TD
    Create[Create session] --> Identify[Identify and confirm category]
    Identify --> Discover[Discover until summary is ready]
    Discover --> Summary[Summarize and save]
    Summary -->|Engine deferred| Saved[Close and save consultation]
    Saved -->|Proceed| ComingSoon[Show Coming soon]
    Summary -->|Guidance enabled| Proceed[Wait for Proceed]
    Proceed --> Guidance[Generate and save guidance]
    Guidance -->|Return to Chat| FollowUp[Follow-up chat]
    Guidance -->|Start My Journey| Closed
    FollowUp -->|Close| Closed
```

| Current endpoint | Behavior to preserve |
| --- | --- |
| `POST /api/sessions` | Optional profile lookup, then session ID and greeting. |
| `POST /api/chat` | Accept a message and session identity. Return a validated chat reply, stage, and progress. After Career resume, follow-up uses saved guidance. |
| `POST /api/summarize` | Save the summary and offer Proceed for every domain. Career opens guidance. A deferred domain closes the consultation and offers a Coming soon notice. |
| `POST /api/career-guidance` | Existing Career-only contract and four sections `overall_guidance`, `career_outlook`, `what_you_need`, and `action_steps`, plus engine display data when available. |
| `GET /api/sessions/{session_id}` | Restore persisted transcript, summary, guidance, and closure status, including closed sessions for the supplied user. |
| `POST /api/sessions/{session_id}/resume` | Transition from saved Career guidance into follow-up chat. |
| `POST /api/sessions/{session_id}/close` | Close the session and persist the final consultation. Repeated closure returns the saved snapshot. |
| `GET /health` | Existing API status and configured provider metadata without calling external engines. |

Keep `open_button`, `proceed_available`, `workflow_stage`, `session_closed`, and `question_progress` compatible for existing clients. Use additive defaults if new persisted fields are needed. Read old state without a bulk migration. Derive the domain binding from the saved confirmed category. When a second guidance domain is ready, add a session-scoped guidance action or an equivalent additive API based on its agreed payload and UI. Retain `/api/career-guidance` for existing callers.

### Safety, failures, and state

- Define an urgent-safety result that can interrupt identification, confirmation, discovery, or follow-up. Route to a brief, appropriate safety response. Keep the normal question unanswered and skip generation of routine plans or guidance on that turn. Validate the result with controlled test fixtures.
- Keep Health within supportive discovery and summary, with no diagnoses or treatment instructions. Keep Wealth and Finance grounded in user goals and general considerations, with no personalized investment picks or guaranteed outcomes. Apply the shared policy on user-provided and engine-provided text.
- Use the existing session mutation lock and reload current state before writing. Its protection is per API process. A future multi-worker rollout needs coordination if it must prevent duplicate work across workers.
- Save the result only after validation. Failed guidance keeps the summary and Proceed eligibility. Successful repeated guidance requests return the saved result. A retry after upstream success and a local save failure may still call the engine again. Use an upstream idempotency key if the engine supports one.
- Log the task, domain, outcome, duration, and prompt version where useful. Exclude credentials, full prompts, transcripts, and raw engine payloads. Preserve user-facing retry messages and existing HTTP behavior.

## 4. Implementation checklist and acceptance steps

### Phase 1 — Verify the baseline

- [x] Inspect the live checkout and applicable instructions. Review `git status --short`, the current branch and commit, and `git diff -- SystemPrompt.py`.
- [x] Inventory every model call, including replacement questions and the Career follow-up retry. Record the input and output schema, workflow stage, and save path for each call.
- [x] Run the existing backend tests and frontend build. Record any baseline failures with commands and output summaries in the progress log.

#### Verified model call inventory at e74ce19

Ten call sites map to eight proposed tasks. Discovery has two plan schemas and follow-up has a retry. Each call takes a Pydantic output type, task instructions, a context string and session state. `Nodes/common.py` adds the shared persona and profile context. `Services/llm.py` dispatches to Gemini structured output or RunPod JSON validated against the schema. The input context currently consists of formatted text. Phase 2 should make its fields explicit.

| Source and line | Stage | Inputs beyond shared context | Output schema | Save path |
| --- | --- | --- | --- | --- |
| Nodes/InitialQueryIdentification.py 97 | identify | Latest message and full history | InitialClassification | Chat |
| Nodes/InitialQueryIdentification.py 43 | confirm_category | Proposed category, latest message, full history | CategoryConfirmation | Chat |
| Nodes/MoreInsights.py 154 | insights | Career concern, latest message, last 40 messages, question bank | CareerPlan | Chat |
| Nodes/MoreInsights.py 172 | insights, fewer than five usable questions | Career plan inputs, selected questions, excluded IDs, missing count | ReplacementCareerQuestions | Chat |
| Nodes/MoreInsights.py 228 | insights | Relationship concern, last 40 messages, numbered fallbacks | RelationshipPlan | Chat |
| Nodes/MoreInsights.py 336 | insights | Category, concern, name, pending and upcoming questions, latest message, last 40 messages | InsightTurn | Chat |
| Nodes/SummarizeConversation.py 23 | ready_to_summarize | Category, concern, answer pairs, last 60 user messages | ConversationSummary | Summary |
| Services/career_guidance.py 40 | summarized | Concern, summary, overview results and unavailable engines, answer pairs, last 35 user messages | GuidanceSections | Guidance |
| Services/career_guidance.py 62 | follow_up | Summary, saved guidance, last 35 messages, latest question | FollowUpReply | Chat |
| Services/career_guidance.py 68 | follow_up, invalid reply format | Same context with stricter length instructions | FollowUpReply | Chat |

All writes go through `Services/storage.py::save_session`. The following line numbers refer to `app.py`.

- **Chat** saves the active state at line 330 after reply validation. Confirmation and discovery can share one turn. A replacement or retry shares the caller's save. A second invalid follow-up uses the fallback.
- **Summary** saves at line 380. Career stays active at `summarized`. Relationship closes and writes the consultation in the same transaction.
- **Guidance** saves sections and optional Direction data at line 407 with stage `guidance_ready`. A repeat request with saved guidance returns the existing snapshot.

### Phase 2 — Extract the orchestration core

The Phase 1 inventory refers to the original checkout. The live task registry and dispatch now reside in [core.py](Orchestration/core.py), with scoped context builders in [context.py](Orchestration/context.py).

- [x] Create the task registry and routing interfaces. Move shared context assembly and structured provider dispatch behind the new entry point.
- [x] Route identification, confirmation, discovery, answer handling, summaries, guidance, and follow-up through registered tasks. Reuse existing renderers and adapters where they fit the new interfaces.
- [x] Add tests for a registered-task call, required context, and output validation across the normal API paths. Verify existing Career and Relationship transitions, response shapes, and restores.

### Phase 3 — Enable seven domain agents

[The domain registry](Orchestration/domains.py) supplies routing descriptions, discovery guidance, fallback questions, summary emphasis, safety rules, and guidance availability. Career can proceed to guidance. The six other domains close at summary pending their engine contracts.

Urgent-safety detection uses the structured model flag. The application owns the escalation reply and preserves the saved workflow stage, locked category, and question progress when the flag is set. Verification used mocked provider outputs.

- [x] Add all seven identifiers to the shared category schema and registry. Generate or validate the classifier's labels from the same definitions.
- [x] Configure domain discovery instructions, fallback questions, summary emphasis, and safety rules. Wire each category to its own engine binding and capability flags.
- [x] Configure the urgent-safety outcome and verify it bypasses ordinary progression at each chat stage.
- [x] Test one complete discovery-to-summary path per domain and representative correction, ambiguity, scope, Wealth versus Finance, already-answered questions, and legacy session cases.

### Phase 4 — Migrate the Career engine

The orchestration core resolves the Career engine binding and validates the task before fetching evidence. The [Career adapter](Services/career_engine.py) provides engine results and warnings for the prompt and validates the optional Direction rankings for display. The existing HTTP client validates the overview and preserves the upstream request contract.

- [x] Move Career overview fetching and validation into the configured adapter. Combine its results with scoped conversation context through the orchestration core.
- [x] Verify Proceed through the React screen and existing API, including the four cards and the optional rankings panel. Verify Return to Chat, restore after refresh, and Start My Journey.
- [x] Test empty or partial results, gateway failures, repeated Proceed, retry after failure, and final SQLite records. Use mocked services for automated tests.

### Phase 5 — Connect remaining engines as contracts arrive

External integrations for Relationship, Health, Wealth, Finance, Growth, and Other are deferred. Each domain saves its summary and offers Proceed. Proceed shows an inline Coming soon notice and keeps the saved summary visible. The notice restores on refresh. Career proceeds to its engine-backed guidance.

For the first integration, capture the endpoint and HTTP method, authentication scheme and header names, required request fields and their data sources, a successful response, and the behavior for partial results and errors. Use redacted fixtures and keep live credentials in local configuration. Review the supplied result fields before deciding what to show in guidance.

- [x] Inventory existing engine contracts and identify the first integration candidate.
- [x] Verify that domains with unavailable bindings finish at summary and do not invoke the Career gateway.
- [x] Offer Proceed for all six deferred domains and verify the Coming soon notice after refresh.
- [ ] Add the approved contract and fixtures for each engine. Implement its adapter and scoped request mapping.
- [ ] Verify credentials, timeout behavior, partial results, response validation, and retry. Test that disabled and unconfigured domains can finish at summary.
- [ ] Add a compatible API action and UI presentation for each newly enabled guidance capability. Enable only the domains verified end to end.

### Phase 6 — Verify and hand off

- [ ] Run the backend suite and frontend build. Smoke-test the browser workflow from create to restore and close using test users and configured test services.
- [ ] Update the repository's API workflow documentation to match the implemented routes, categories, and storage behavior.
- [ ] Update this file with the verified checkpoint, commit or diff, checks and results, remaining engine contracts, and next concrete action.

The first release is complete when all seven categories can be confirmed, discovered, and summarized, while the existing Career guidance path still works. The full engine rollout is complete when every agreed external binding has a verified contract, passes integration checks, and is enabled through its intended UI flow.

## 5. Verification on another machine

Run from the repository root. Use the checkout's current README and lockfiles if prerequisites have changed. The current frontend requires Node.js 20.19 or newer within 20.x, or 22.12 or newer.

```powershell
git status --short
git branch --show-current
git rev-parse --short HEAD
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
npm --prefix frontend ci
npm --prefix frontend run build
```

On macOS or Linux, use `python3 -m venv .venv` and `.venv/bin/python` in place of the Windows Python paths. To smoke-test the browser, run the backend with `.\.venv\Scripts\python.exe -m uvicorn app:app --reload` and the frontend in a second terminal with `npm --prefix frontend run dev`. Use test accounts and provider settings for any live engine call. See [`README.md`](README.md) for local environment variable names and Vite proxy behavior.

## 6. Progress log and resume checkpoint

| Checkpoint | Files and verification | Next action |
| --- | --- | --- |
| Planning handoff | This plan records the code at `e74ce19` and the existing `SystemPrompt.py` edit. Baseline `python -m unittest discover -s tests -q` passed all 26 tests using the repository virtual environment. Orchestration implementation and the frontend build check are pending. | Start Phase 1 in the live checkout. The missing engine contracts affect the corresponding Phase 5 integrations. |
| Phase 1.1 | `git status --short --branch` and `git rev-parse --short HEAD` confirmed `malay` at `e74ce19`. No repository AGENTS.md found. Reviewed the three existing chat style additions in `SystemPrompt.py` and preserved them. This plan is untracked. | Trace model calls. |
| Phase 1.2 | Searched Python sources for model invocations and session saves. Recorded ten call sites and three save paths in Phase 1. | Run both baseline checks. |
| Phase 1.3 complete | `.\.venv\Scripts\python.exe -m unittest discover -s tests -q` passed 26 tests. `npm.cmd --prefix frontend run build` passed with Vite 8.4.2 and 1,895 modules transformed. Both exited 0. Only the plan required edits. | Phase 2 starts with the task registry. |
| Phase 2.1 | Added Orchestration/core.py and context.py and consolidated output types in Nodes/schemas.py. Imported both registry tables and verified seven shared entries plus two discovery variants. | Migrate ten call sites. |
| Phase 2.2 | Migrated all ten calls in the three graph nodes and Services/career_guidance.py. Moved mocks to Services.llm.generate_structured and supplied the real follow-up stage in the retry fixture. All 26 existing tests passed. | Verify routing failures and SQLite restore through FastAPI. |
| Phase 2.3 | Added tests/test_orchestration.py. The repository virtual environment ran python -m unittest discover -s tests -q with 30 passing tests. Temporary SQLite and mocked providers verified both API flows, restoration, invalid output rollback and routing checks. git diff --check passed. | Start Phase 3 with the seven-domain registry. |
| Phase 3.1 | Added seven domains and generated the classification and confirmation prompt options from their registry. Corrections now use the corrected concern. | Verify with the seven-domain API matrix. |
| Phase 3.2 | Wired domain-specific discovery prompts, fallback questions, summary emphasis, and guardrails. Career has the configured guidance engine. The other six bindings are unavailable pending contracts. All 30 existing backend tests passed. | Add the urgent-safety outcome. |
| Phase 3.3 | Added a structured urgent-safety flag to chat task outputs. A flagged turn returns a fixed escalation reply and saves the transcript without changing consultation progress. API tests covered identify, confirm, discovery assessment, legacy discovery planning, and follow-up. | Record the full verification results. |
| Phase 3.4 complete | All seven domains passed discovery-to-summary API tests with mocked model outputs and isolated SQLite. Coverage included ambiguity, Wealth-to-Finance correction, excluded fallback questions, scope, volunteered answers, and legacy cases. All 34 backend tests passed. The frontend production build and git diff --check passed. | Begin Phase 4 with the Career overview adapter. |

| Phase 4.1 | Added the Career overview adapter and registered it with the orchestration core. The adapter provides validated evidence and optional Direction display data. The existing gateway request and response contracts passed all 34 backend tests. | Verify the React guidance flow. |
| Phase 4.2 | Browser smoke test passed against the built React frontend and FastAPI on localhost with a synthetic saved summary and mocked services. Proceed rendered all four cards and Direction rankings. Refresh restored them, Return to Chat reopened the composer, and Start My Journey closed the session. | Phase 4 lifecycle verified. |
| Phase 4.3 complete | Passed 35 backend tests and the frontend production build. The new FastAPI and temporary SQLite regression covers gateway failure, empty and malformed results, identity mismatch, partial Direction evidence, retry, repeated Proceed, restore, follow-up, and final consultation records. | Resume with the first available Phase 5 engine contract. |
| Phase 5 intake | Searched the checkout for external engine contracts. Career is the only documented integration. Requested the Relationship Engine contract first. | Use the first available contract to build its adapter and fixtures. |
| Phase 5 summary-only verification | Extended API regression coverage for the six unavailable domains. Each stores its final summary and restores the closed session. A Career guidance request against each closed session returns 410 with zero gateway calls. All 35 backend tests and git diff --check passed. | Adapter, integration tests, and guidance presentation depend on the first contract. |
| Phase 5 Coming soon | Added Proceed to summaries for all six deferred domains. The browser fixture verified Summarize now, Proceed, the visible summary and notice, and restore after refresh. All 35 backend tests and the frontend build passed. | Resume external integrations when requested. |

Add a row with the phase, commit or working diff, changed files, commands and results, remaining dependencies, and the next concrete action. Mark checklist items complete only when their acceptance checks pass.
