import { useEffect, useRef, useState } from 'react'
import { ArrowUp, FileText, LoaderCircle, Plus, Sparkles } from 'lucide-react'
import Markdown from 'react-markdown'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { request } from '@/lib/api'
import CareerGuidance from './CareerGuidance'

const chatStorageKey = 'zuno.active-chat'
const sessionPointerKey = 'zuno.session-pointer'
const guidanceHash = '#career-guidance'
const comingSoonHash = '#guidance-coming-soon'

function readSavedChat() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(chatStorageKey))
    if (saved?.session) return saved
    const pointer = JSON.parse(localStorage.getItem(sessionPointerKey))
    return { ...saved, ...pointer }
  } catch {
    return {}
  }
}

function Message({ role, text, action }) {
  return (
    <li className={`message message--${role}`}>
      {role === 'assistant' && <Sparkles className="message-icon" aria-hidden="true" />}
      <div className="message-body">
        <span className="sr-only">{role === 'assistant' ? 'ZUNO: ' : 'You: '}</span>
        {role === 'assistant' ? <Markdown>{text}</Markdown> : text}
        {action}
      </div>
    </li>
  )
}

export default function App() {
  const [savedChat] = useState(readSavedChat)
  const [userId, setUserId] = useState(savedChat.userId ?? '')
  const [userName, setUserName] = useState(savedChat.userName ?? '')
  const [session, setSession] = useState(savedChat.session ?? null)
  const [messages, setMessages] = useState(savedChat.messages ?? [])
  const [draft, setDraft] = useState('')
  const [phase, setPhase] = useState(savedChat.phase ?? 'chat')
  const [lookupUser, setLookupUser] = useState(savedChat.lookupUser ?? false)
  const [guidance, setGuidance] = useState(savedChat.guidance ?? null)
  const [comingSoon, setComingSoon] = useState(savedChat.comingSoon ?? false)
  const [view, setView] = useState(() => {
    if (savedChat.session && location.hash === comingSoonHash) return 'comingSoon'
    return location.hash === guidanceHash ? 'guidance' : 'chat'
  })
  const [pending, setPending] = useState(savedChat.session ? { type: 'restore' } : null)
  const [error, setError] = useState('')
  const [health, setHealth] = useState('')
  const inFlight = useRef(Boolean(savedChat.session))
  const userIdInput = useRef(null)
  const userNameInput = useRef(null)
  const composer = useRef(null)
  const transcriptEnd = useRef(null)
  const busy = pending !== null
  const profileLocked = Boolean(session) || busy
  const showComingSoon = comingSoon && view === 'comingSoon'
  const showProceed = phase === 'proceed' && !showComingSoon

  function showView(nextView) {
    setView(nextView)
    const hash = nextView === 'guidance' ? guidanceHash : nextView === 'comingSoon' ? comingSoonHash : ''
    history.replaceState(null, '', `${location.pathname}${location.search}${hash}`)
  }

  function applySnapshot(reply) {
    setMessages(reply.chat_history.map(({ role, content }) => ({ role, text: content })))
    setGuidance(reply.guidance)
    setComingSoon(Boolean(reply.guidance_coming_soon))
    if (reply.proceed_available) setPhase('proceed')
    else if (reply.session_closed) setPhase('closed')
    else if (reply.workflow_stage === 'guidance_ready') setPhase('guidance')
    else if (reply.open_button && reply.workflow_stage === 'ready_to_summarize') setPhase('ready')
    else setPhase('chat')
  }

  async function fetchSnapshot(activeSession, signal) {
    const path = `/api/sessions/${encodeURIComponent(activeSession.session_id)}`
    return request(`${path}?${new URLSearchParams({ user_id: activeSession.user_id })}`, undefined, signal)
  }

  useEffect(() => {
    const controller = new AbortController()
    request('/health', undefined, controller.signal)
      .then((data) => setHealth(data.status === 'ok' ? 'API connected' : 'API unavailable'))
      .catch((error) => {
        if (error.name !== 'AbortError') setHealth('API unavailable')
      })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!savedChat.session) return
    const controller = new AbortController()
    fetchSnapshot(savedChat.session, controller.signal)
      .then((reply) => {
        if (controller.signal.aborted) return
        applySnapshot(reply)
        if (!savedChat.lookupUser) setUserName(reply.user_name)
      })
      .catch((error) => {
        if (!controller.signal.aborted) setError(error.message)
      })
      .finally(() => {
        if (controller.signal.aborted) return
        inFlight.current = false
        setPending(null)
      })
    return () => controller.abort()
  }, [savedChat])

  useEffect(() => {
    try {
      sessionStorage.setItem(chatStorageKey, JSON.stringify({ userId, userName, session, messages, phase, lookupUser, guidance, comingSoon }))
      if (session && phase !== 'closed') localStorage.setItem(sessionPointerKey, JSON.stringify({ userId, userName, session, lookupUser }))
      else if (JSON.parse(localStorage.getItem(sessionPointerKey))?.session?.session_id === session?.session_id) {
        localStorage.removeItem(sessionPointerKey)
      }
    } catch {
      // The in-memory chat still works when browser storage is unavailable.
    }
  }, [userId, userName, session, messages, phase, lookupUser, guidance, comingSoon])

  useEffect(() => {
    if (messages.length || pending) transcriptEnd.current?.scrollIntoView({ block: 'end' })
  }, [messages, pending, showComingSoon])

  function newChat() {
    if (inFlight.current) return
    try {
      const pointer = JSON.parse(localStorage.getItem(sessionPointerKey))
      if (pointer?.session?.session_id === session?.session_id) localStorage.removeItem(sessionPointerKey)
    } catch {
      // Browser storage may be unavailable.
    }
    setSession(null)
    setMessages([])
    setDraft('')
    setPhase('chat')
    setGuidance(null)
    setComingSoon(false)
    showView('chat')
    setError('')
    requestAnimationFrame(() => (userId.trim() ? composer : userIdInput).current?.focus())
  }

  async function sendMessage(event) {
    event.preventDefault()
    const message = draft.trim()
    if (!message || inFlight.current || phase !== 'chat') return

    const profile = { user_id: userId.trim(), user_name: userName.trim() }
    if (!profile.user_id || (!session && !lookupUser && !profile.user_name)) {
      setError(lookupUser ? 'Enter your user ID to start chatting.' : 'Enter your user ID and name to start chatting.')
      const missingInput = profile.user_id ? userNameInput : userIdInput
      missingInput.current?.focus()
      return
    }

    inFlight.current = true
    setPending({ type: 'chat', message })
    setDraft('')
    setError('')

    try {
      let activeSession = session
      if (!activeSession) {
        const created = await request('/api/sessions', { ...profile, lookup_user_details: lookupUser })
        setHealth('API connected')
        if (!created.session_id) throw new Error('ZUNO did not return a session ID. Try again.')
        activeSession = { user_id: profile.user_id, session_id: created.session_id }
        setSession(activeSession)
        if (created.message) setMessages([{ role: 'assistant', text: created.message }])
      }

      const reply = await request('/api/chat', { ...activeSession, message })
      setHealth('API connected')
      setMessages((current) => [
        ...current,
        { role: 'user', text: message },
        ...(reply.message ? [{ role: 'assistant', text: reply.message }] : []),
      ])
      if (reply.open_button && reply.workflow_stage === 'ready_to_summarize') setPhase('ready')
    } catch (error) {
      setDraft((current) => current || draft)
      if (error.status === 409 && session) {
        try { applySnapshot(await fetchSnapshot(session)) } catch { /* Keep the original error visible. */ }
      }
      if (error.status === 410) setPhase('closed')
      setError(error.message)
    } finally {
      inFlight.current = false
      setPending(null)
    }
  }

  async function sessionAction(type, path, body, nextView) {
    if (!session || inFlight.current) return
    inFlight.current = true
    setPending({ type })
    setError('')

    try {
      const reply = await request(path, body)
      setHealth('API connected')
      applySnapshot(reply)
      if (nextView) showView(nextView)
    } catch (error) {
      if (error.status === 410) setPhase('closed')
      setError(error.message)
    } finally {
      inFlight.current = false
      setPending(null)
    }
  }

  function proceed() {
    if (!showProceed || inFlight.current) return
    if (comingSoon) showView('comingSoon')
    else sessionAction('guidance', '/api/career-guidance', session, 'guidance')
  }

  function finishGuidance(action) {
    const path = `/api/sessions/${encodeURIComponent(session.session_id)}/${action}`
    sessionAction(action, path, { user_id: session.user_id }, action === 'resume' ? 'chat' : undefined)
  }

  function handleComposerKey(event) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      event.currentTarget.form.requestSubmit()
    }
  }

  const placeholder = {
    chat: 'Message ZUNO…',
    ready: 'Your conversation is ready to summarize.',
    proceed: showComingSoon ? 'Your summary is saved.' : 'Select Proceed to continue.',
    guidance: 'Open your guidance to return to the chat.',
    closed: 'Start a new chat to continue.',
  }[phase]

  return (
    <div className="chat-app">
      <header className="top-bar">
        <div className="brand">
          <div className="brand-icon"><Sparkles size={20} aria-hidden="true" /></div>
          <div>
            <h1>ZUNO</h1>
            {health && <p className="api-status"><span data-connected={health === 'API connected'} />{health}</p>}
          </div>
        </div>

        <div className="header-actions">
          <Button variant="outline" onClick={newChat} disabled={busy}><Plus /> New chat</Button>
          <div className="profile" role="group" aria-label="Chat profile">
            <label>
              <span>User ID</span>
              <Input ref={userIdInput} required maxLength={120} value={userId} onChange={(event) => setUserId(event.target.value)} placeholder="Your ID" readOnly={profileLocked} />
            </label>
            <label>
              <span>Name</span>
              <Input ref={userNameInput} required={!lookupUser} maxLength={120} value={userName} onChange={(event) => setUserName(event.target.value)} placeholder={lookupUser ? 'Optional with lookup' : 'Your name'} autoComplete="name" readOnly={profileLocked} />
            </label>
            <label className="profile-lookup">
              <input type="checkbox" checked={lookupUser} onChange={(event) => setLookupUser(event.target.checked)} disabled={profileLocked} />
              Fetch user details
            </label>
          </div>
        </div>
      </header>

      {view === 'guidance' && guidance ? (
        <CareerGuidance guidance={guidance} busy={busy} closed={phase === 'closed'} error={error}
          onReturn={() => finishGuidance('resume')} onClose={() => finishGuidance('close')} />
      ) : <main className="chat-main">
        <section className="transcript" aria-label="Conversation">
          {!messages.length && !pending ? (
            <div className="welcome">
              <div className="welcome-icon"><Sparkles size={29} aria-hidden="true" /></div>
              <h2>What’s on your mind?</h2>
              <p>Share what you’d like to talk through with ZUNO.</p>
            </div>
          ) : (
            <div className="transcript-inner">
              <ol aria-live="polite" aria-label="Messages">
                {messages.map(({ role, text }, index) => (
                  <Message key={index} role={role} text={text} action={
                    showProceed && role === 'assistant' && index === messages.length - 1
                      ? <Button variant="outline" disabled={busy} onClick={proceed}>Proceed</Button>
                      : null
                  } />
                ))}
                {pending?.type === 'chat' && <Message role="user" text={pending.message} />}
              </ol>
              {showComingSoon && (
                <p className="reply-notice" role="status"><strong>Coming soon</strong> · Guidance for this category is on the way.</p>
              )}
              {pending && (
                <p className="pending" role="status">
                  <LoaderCircle className="size-4 motion-safe:animate-spin" aria-hidden="true" />
                  {{ summary: 'Creating your summary…', guidance: 'Creating career guidance…', restore: 'Restoring your chat…' }[pending.type] ?? 'ZUNO is thinking…'}
                </p>
              )}
              <div ref={transcriptEnd} />
            </div>
          )}
        </section>

        <div className="composer-area">
          {error && <p className="request-error" role="alert">{error}</p>}
          <form className="composer" onSubmit={sendMessage}>
            <Textarea
              aria-label="Message ZUNO"
              ref={composer}
              rows={2}
              maxLength={3000}
              value={phase === 'chat' ? draft : ''}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={handleComposerKey}
              placeholder={placeholder}
              disabled={phase !== 'chat'}
              className="resize-none border-0 px-4 py-3 focus-visible:ring-inset"
            />
            <div className="composer-actions">
              {guidance ? (
                <Button variant="outline" onClick={() => showView('guidance')} disabled={busy}><FileText /> View guidance</Button>
              ) : showProceed ? (
                <Button onClick={proceed} disabled={busy}>Proceed</Button>
              ) : !showComingSoon && (
                <Button variant="outline" onClick={() => sessionAction('summary', '/api/summarize', session)} disabled={phase !== 'ready' || busy} className="summary-button">
                  <FileText /> Summarize now
                </Button>
              )}
              <Button type="submit" size="icon" aria-label="Send message" disabled={busy || phase !== 'chat' || !draft.trim()}>
                <ArrowUp />
              </Button>
            </div>
          </form>
          <p className="composer-hint" role="status">
            {phase === 'closed' ? 'This chat is closed.' : !guidance && phase !== 'proceed' ? 'Summarize now becomes available when ZUNO has enough context.' : ''}
          </p>
        </div>
      </main>}
    </div>
  )
}
