import { useState } from 'react'
import Markdown from 'react-markdown'
import { Button } from '@/components/ui/button'

const cards = [
  ['overall_guidance', 'Overall Guidance'],
  ['career_outlook', 'Career Outlook'],
  ['what_you_need', 'What You Need'],
  ['action_steps', 'Action Steps'],
]

const percent = new Intl.NumberFormat(undefined, { style: 'percent', maximumFractionDigits: 1 })

export default function CareerGuidance({ guidance, busy, closed, error, onReturn }) {
  const { sections, engine, engine_overview: overview } = guidance
  const [nextStepPending, setNextStepPending] = useState(false)
  const additionalResults = (overview?.results ?? []).filter((result) => result.sub_engine !== 'direction' || !engine)

  return (
    <main className="guidance-page">
      <h2>Your career guidance</h2>
      <div className="guidance-grid">
        {cards.map(([key, title]) => (
          <section className="guidance-card" key={key}>
            <h3>{title}</h3>
            <Markdown>{sections[key]}</Markdown>
            {key === 'overall_guidance' && engine && (
              <div className="engine-details">
                <p>{engine.headline}</p>
                <p>Engine confidence: {engine.confidence.level}</p>
                {!!engine.warnings.length && <ul>{engine.warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul>}
              </div>
            )}
            {key === 'career_outlook' && engine && (
              <div className="engine-details">
                {!!engine.answer.top_professions.length && <>
                  <h4>Suggested roles · engine estimates</h4>
                  <ul>{engine.answer.top_professions.map((item, index) => (
                    <li key={index}>{item.standard_profession} · {item.industry} · {percent.format(item.probability)}</li>
                  ))}</ul>
                </>}
                {!!engine.answer.top_categories.length && <>
                  <h4>Suggested industries · engine estimates</h4>
                  <ul>{engine.answer.top_categories.map((item, index) => (
                    <li key={index}>{item.industry} · {percent.format(item.probability)}</li>
                  ))}</ul>
                </>}
              </div>
            )}
          </section>
        ))}
      </div>
      {!!additionalResults.length && <section className="guidance-card">
        <h3>Additional Career Engine results</h3>
        {additionalResults.map((result, index) => <div className="engine-details" key={`${result.sub_engine}-${index}`}>
          <h4>{result.sub_engine.replaceAll('_', ' ')}</h4>
          <p>{result.headline}</p>
          <p>Engine confidence: {result.confidence.level}</p>
          {!!result.warnings?.length && <ul>{result.warnings.map((warning, i) => <li key={i}>{warning}</li>)}</ul>}
        </div>)}
      </section>}
      {!!overview?.unavailable_sub_engines?.length && <p className="reply-notice">Unavailable results: {overview.unavailable_sub_engines.join(', ')}.</p>}
      <p className="reply-notice">Engine results are estimates, not guaranteed placement outcomes.</p>
      {error && <p className="request-error" role="alert">{error}</p>}
      {closed ? <p role="status">Your guidance is saved and this chat is closed.</p> : (
        <div className="guidance-actions">
          <Button variant="outline" onClick={onReturn} disabled={busy}>Revert back to chat</Button>
          <Button onClick={() => setNextStepPending(true)} disabled={busy}>Proceed with the next step</Button>
        </div>
      )}
      {nextStepPending && <p role="status">The next step is not implemented yet.</p>}
    </main>
  )
}
