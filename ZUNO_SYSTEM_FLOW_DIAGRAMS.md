# ZUNO data flow, system flow, and routing logic

## Confirmed Career conversation (current new-session path)

```mermaid
flowchart TD
    Start[New session] --> Identify{Identify category}
    Identify -->|Unclear or small talk| Clarify[Short reply]
    Clarify --> Identify
    Identify -->|Clear career concern| Confirm{Confirm Career with user}
    Confirm -->|No or unclear| Identify
    Confirm -->|Yes| Explore[Use profile and ask relevant follow-up]
    Explore --> Ready{Enough context or five follow-ups?}
    Ready -->|No| Explore
    Ready -->|Yes| Summary[Summarize Now]
    Summary --> Proceed[Proceed to Career Engine]
    Proceed --> Engine[Call required Career Engine API]
    Engine --> Guidance[Show saved guidance and prospects]
    Guidance -->|Revert back to chat| FollowUp[Follow-up chat with saved results]
    FollowUp -->|View guidance| Guidance
    Guidance -->|Proceed with the next step| Stop[Stop - future integration]
```

The category must be explicitly confirmed before discovery. The backend enforces the
five-question budget. The existing profile and conversation are reused throughout. The
Career Engine is required after summary; its results are estimates, not guarantees.
The next-step button has no backend action. No challenge is generated or locked.

## Legacy question-plan workflow and shared boundaries

All seven domains support discovery, a saved summary, and **Proceed**. Career opens engine-backed guidance. Relationship, Health, Wealth, Finance, Growth, and Other show **Coming soon** alongside the saved summary.

## 1. Data flow and system boundaries

```mermaid
flowchart LR
    User["User"] <-->|"Profile, messages, actions, replies and results"| UI
    subgraph Browser["Browser"]
        UI["React chat and Career guidance"]
        Cache[("Session storage: transcript, UI state and guidance cache")]
        Pointer[("Local storage: session pointer")]
        UI <-->|"Save and restore chat cache"| Cache
        UI <-->|"Save and restore session reference"| Pointer
    end
    subgraph Backend["FastAPI backend"]
        API["Session, chat, summary and guidance routes"]
        Graph["LangGraph chat and summary graphs"]
        Core["Task routing, context building and validation"]
        Registry["Seven-domain registry and prompt configuration"]
        Adapter["Career Engine adapter and gateway client"]
        API <-->|"Session state and workflow result"| Graph
        Graph <-->|"Task, selected context and structured result"| Core
        API <-->|"Career guidance and follow-up tasks"| Core
        Registry -->|"Domain scope, task instructions and engine binding"| Core
        Core <-->|"User ID and validated overview evidence"| Adapter
    end
    UI -->|"HTTP request with user and session identity"| API
    API -->|"JSON reply, snapshot and action flags"| UI
    API <-->|"Read state and save validated updates"| Sessions[("SQLite sessions")]
    API -->|"Write final consultation on closure"| Records[("SQLite consultations")]
    API <-->|"Optional user ID lookup and profile response"| Lookup["User profile lookup service"]
    Adapter <-->|"Overview request and sub-engine results"| Career["Career Engine"]
    Core <-->|"Task prompt, selected context and structured output"| LLM["Configured model provider: Gemini or RunPod"]
```

| Data | Source and destination |
| --- | --- |
| Identity and profile | React sends the user ID, optional name, and lookup choice. If lookup is enabled, the lookup service receives the user ID. FastAPI normalizes the returned profile and saves it with the session. |
| Conversation | FastAPI loads session state from SQLite. The task context builder selects relevant profile facts, messages, questions, answers, or saved guidance for the configured model. |
| Career evidence | The adapter requests the overview with the user ID, UTC reference date, 12-month horizon, and existing gateway settings. The guidance prompt receives results, confidence, warnings, and unavailable sub-engine names. Valid Direction rankings also go into the saved payload for display. |
| Persisted state | SQLite holds the category, stage, transcript, plans, answers, summary, and guidance when generated. Session closure and the final consultation record are saved in one transaction. |
| Browser restore | React reads the cached state and requests an authoritative snapshot. The URL fragment restores the Career guidance screen or Coming soon notice when the corresponding session is present. |

## 2. System flow from first message to completion

```mermaid
flowchart TD
    Start["First message"] --> Session["Create session and optionally fetch profile"]
    Session --> Identify["Identify the concern and propose a domain"]
    Identify --> Confirm{"Is the proposed domain confirmed?"}
    Confirm -->|"Correction or ambiguity"| Recheck["Update the proposal or ask for clarification"]
    Recheck --> Confirm
    Confirm -->|"Explicit confirmation"| Discover["Select a plan and ask one question per turn"]
    Discover --> Done{"All planned questions answered?"}
    Done -->|"No"| Discover
    Done -->|"Yes"| Summary["Summarize now generates and saves the summary"]
    Summary --> Capability{"Configured guidance engine?"}

    Capability -->|"Career"| CareerSummary["Keep the session active at summarized"]
    CareerSummary --> CareerProceed["Proceed calls the Career guidance API"]
    CareerProceed --> Ready{"Guidance saved successfully?"}
    Ready -->|"Failure"| Retry["Keep the summary and offer retry"]
    Retry --> CareerProceed
    Ready -->|"Success"| Cards["Show four guidance cards and any available Direction rankings"]
    Cards -->|"Revert back to chat"| FollowUp["Resume with saved summary and guidance"]
    FollowUp -->|"View guidance"| Cards
    Cards -->|"Proceed with the next step"| Close["Stop - future integration"]

    Capability -->|"Six deferred domains"| Saved["Close session and save final summary"]
    Saved --> DeferredProceed["Proceed opens Coming soon in the browser"]
    DeferredProceed --> Notice["Keep the saved summary visible"]
```

Career Proceed calls the guidance API and reuses saved guidance when a request is repeated. For deferred domains, Proceed changes the browser view while the saved session stays closed. The API snapshot exposes both `proceed_available` and `guidance_coming_soon` for those domains.

## 3. Chat routing and decision logic

```mermaid
flowchart TD
    Chat["POST /api/chat"] --> Gate{"Session exists, belongs to user and can accept chat?"}
    Gate -->|"Rejected"| Reject["Return session or stage error"]
    Gate -->|"Accepted"| Stage{"Saved workflow stage"}
    Stage -->|"identify"| Classify["Classify the concern or conversation intent"]
    Stage -->|"confirm_category"| Check["Assess confirmation or correction"]
    Stage -->|"insights"| PlanCheck{"Question plan usable?"}
    Stage -->|"follow_up"| Follow["Answer from saved summary and guidance"]

    Classify -->|"Supported domain"| Propose["Save proposal and ask the user to confirm"]
    Classify -->|"Ambiguity, profile question, small talk or out of scope"| StayIdentify["Reply and stay in identification"]
    Check -->|"Correction"| Change["Update category and concern, then ask for confirmation"]
    Check -->|"Ambiguity or other intent"| StayConfirm["Reply and keep category unlocked"]
    Check -->|"Explicit confirmation"| PlanCheck
    PlanCheck -->|"No"| Domain{"Confirmed domain"}
    Domain -->|"Career"| Bank["Select five Career questions using the bank and replacements if needed"]
    Domain -->|"Other six"| Custom["Generate tailored questions and use eligible domain fallbacks"]
    Bank --> Ask["Save plan and ask the first question"]
    Custom --> Ask
    PlanCheck -->|"Yes, questions pending"| Assess{"Assess the latest message against pending and upcoming questions"}
    PlanCheck -->|"Yes, plan complete"| SummaryReady["Set ready_to_summarize and expose Summarize now"]
    Assess -->|"Relevant answer"| Record["Record the answer and credit matching later questions"]
    Assess -->|"Other intent"| Hold["Reply while keeping the pending question"]
    Record --> Remaining{"Questions remain?"}
    Remaining -->|"Yes"| Next["Ask the next unanswered question"]
    Remaining -->|"No"| SummaryReady
    Follow --> FollowReply["Validate reply, retry formatting once if needed, or use fallback"]

    Propose --> Save["Validate reply and save transcript plus state"]
    StayIdentify --> Save
    Change --> Save
    StayConfirm --> Save
    Ask --> Save
    Hold --> Save
    Next --> Save
    SummaryReady --> Save
    FollowReply --> Save
```

### Model outcome for each task

```mermaid
flowchart LR
    Task["Registered task"] --> Resolve["Check stage, category and required context"]
    Resolve --> Scope["Build task context and apply domain instructions"]
    Scope --> Model["Dispatch to configured provider"]
    Model --> Valid{"Output passes schema validation?"}
    Valid -->|"Failure"| Error["Return error and keep the last saved state"]
    Valid -->|"Success"| Safety{"Chat output flags urgent safety?"}
    Safety -->|"Yes"| Escalate["Save escalation reply and retain category, stage and question progress"]
    Safety -->|"No"| Return["Return structured result to the calling workflow"]
```

## 4. API and persistence map

| Route | Behavior |
| --- | --- |
| `GET /health` | Reports API status and model configuration. |
| `POST /api/sessions` | Optionally fetches a profile, creates a SQLite session, and returns the greeting. |
| `POST /api/chat` | Validates the session and stage, runs the task for the current turn, and saves a successful response. |
| `POST /api/summarize` | Saves the validated summary. Career stays active at `summarized`. A deferred domain closes at `completed` and exposes the Coming soon action. |
| `POST /api/career-guidance` | Validates Career eligibility, fetches the overview, and saves the four guidance sections with optional Direction rankings. |
| `GET /api/sessions/{session_id}` | Returns the authoritative snapshot for the supplied user and session, including closed sessions. |
| `POST /api/sessions/{session_id}/resume` | Moves an active session with saved guidance to `follow_up`. |
| `POST /api/sessions/{session_id}/close` | Moves the session to `completed` and saves the closed session and final consultation together. |

FastAPI serializes session mutations using a per-session lock inside the API process. A missing session returns `404`, an ownership mismatch returns `403`, and a disallowed closed-session mutation returns `410`. An incompatible workflow stage can return `409`.

Implementation references for this snapshot are [FastAPI routes](app.py), [LangGraph routing](graph.py), [orchestration core](Orchestration/core.py), [domain registry](Orchestration/domains.py), [context builders](Orchestration/context.py), [Career adapter](Services/career_engine.py), [SQLite storage](Services/storage.py), and [React application](frontend/src/App.jsx).
