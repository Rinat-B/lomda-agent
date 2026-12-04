import { useState } from 'react';
import Clamp from './Clamp.jsx';
import Markdown from './Markdown.jsx';
import { apiUrl } from './api.js';
import { t } from './i18n.js';

// A gate in the chat: topic map, structure, review (approve / change / back / ask), the lesson type,
// and the clarifying question. Yes/no gates and confirmations are modals (see HitlModal).
export default function GateCard({ gate, active, onAnswer, onBack, onPreview }) {
  const [mode, setMode] = useState(null); // null | 'change' | 'ask' | 'back'
  const [text, setText] = useState('');
  const [motif, setMotif] = useState(0);
  const [facts, setFacts] = useState([]);
  const [option, setOption] = useState(gate.default_option || null);
  const [sending, setSending] = useState(false);

  const send = async (answer) => {
    setSending(true);
    try {
      await onAnswer({ gate_id: gate.id, ...(option ? { choice: option } : {}), ...answer });
      setMode(null);
      setText('');
    } finally {
      setSending(false);
    }
  };

  const approve = () => {
    // words typed in the box go with the button: the agent reads them (question, change or approval)
    const answer = { action: 'approve', ...(text.trim() ? { text } : {}) };
    if (gate.motifs.length) answer.motif_choice = motif;
    if (gate.unverified.length) answer.accepted_facts = facts;
    send(answer);
  };

  const isReview = gate.kind === 'review';
  const toggleFact = (id) => setFacts((f) => (f.includes(id) ? f.filter((x) => x !== id) : [...f, id]));

  return (
    <section className={`gate-card ${active ? 'active' : 'closed'}`} aria-label={gate.title}>
      <header className="gate-head">
        <span className="gate-badge">{gate.title}</span>
      </header>
      {gate.answer ? (
        <div className="gate-answer">
          <Markdown text={gate.answer} />
        </div>
      ) : (
        active ? (
          <div className="gate-body">
            <Markdown text={gate.markdown} />
          </div>
        ) : (
          <Clamp className="gate-body">
            <Markdown text={gate.markdown} />
          </Clamp>
        )
      )}
      {gate.answer && (
        <details className="gate-item">
          <summary>{gate.title}</summary>
          <Markdown text={gate.markdown} />
        </details>
      )}

      {gate.preview_url && (
        <div className="gate-preview">
          <iframe
            className={gate.gate === 'structure' ? 'short' : ''}
            title={t('preview_title')}
            src={apiUrl(gate.preview_url)}
          />
          <button type="button" className="link-btn" onClick={() => onPreview(gate.preview_url)}>
            {t('open_preview')}
          </button>
        </div>
      )}

      {active && gate.motifs.length > 0 && !gate.answer && (
        <fieldset className="gate-choice">
          <legend>{t('motif_pick')}</legend>
          {gate.motifs.map((mo, i) => (
            <label key={mo.description} className="choice">
              <input type="radio" name={`motif-${gate.id}`} checked={motif === i} onChange={() => setMotif(i)} />
              <span>
                <strong>{t('motif_option', { index: i + 1 })}</strong> {mo.description}
              </span>
            </label>
          ))}
        </fieldset>
      )}

      {active && (gate.options || []).length > 0 && (
        <fieldset className="gate-choice">
          {gate.options.map((o) => (
            <label key={o.value} className="choice">
              <input
                type="radio"
                name={`option-${gate.id}`}
                checked={option === o.value}
                onChange={() => setOption(o.value)}
              />
              <span>{o.label}</span>
            </label>
          ))}
        </fieldset>
      )}

      {active && gate.unverified.length > 0 && !gate.answer && (
        <fieldset className="gate-choice">
          <legend>{t('unverified_pick')}</legend>
          {gate.unverified.map((f) => (
            <label key={f.id} className="choice">
              <input type="checkbox" checked={facts.includes(f.id)} onChange={() => toggleFact(f.id)} />
              <span>{f.fact}</span>
            </label>
          ))}
        </fieldset>
      )}

      {active && (
        <div className="gate-actions">
          {gate.question && <p className="gate-question">{gate.question}</p>}
          {gate.kind === 'clarify' ? (
            <>
              <textarea
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder={t('answer_placeholder')}
                rows={2}
              />
              <div className="btn-row">
                <button type="button" className="btn primary" disabled={sending} onClick={() => send({ action: 'approve', ...(text.trim() ? { text } : {}) })}>
                  {t('accept_defaults')}
                </button>
                <button
                  type="button"
                  className="btn"
                  disabled={sending || !text.trim()}
                  onClick={() => send({ action: 'text', text })}
                >
                  {t('send_answer')}
                </button>
              </div>
            </>
          ) : (
            <>
              <div className="btn-row">
                <button type="button" className="btn primary" disabled={sending} onClick={approve}>
                  {gate.kind === 'type' ? t('yes') : t('approve')}
                </button>
                {gate.kind === 'type' ? (
                  <button type="button" className="btn" disabled={sending} onClick={() => send({ action: 'change' })}>
                    {t('type_other')}
                  </button>
                ) : (
                  <button type="button" className={`btn ${mode === 'change' ? 'on' : ''}`} onClick={() => setMode('change')}>
                    {t('change')}
                  </button>
                )}
                {isReview && gate.back_targets.length > 0 && (
                  <button type="button" className={`btn ${mode === 'back' ? 'on' : ''}`} onClick={() => setMode('back')}>
                    {t('back')}
                  </button>
                )}
                <button type="button" className={`btn ${mode === 'ask' ? 'on' : ''}`} onClick={() => setMode('ask')}>
                  {t('ask')}
                </button>
              </div>
              {mode === 'back' && (
                <div className="btn-row">
                  {gate.back_targets.map((target) => (
                    <button key={target} type="button" className="btn" onClick={() => onBack(gate, target, text)}>
                      {t(`back_to.${target}`)}
                    </button>
                  ))}
                </div>
              )}
              {(mode === 'change' || mode === 'ask') && (
                <div className="gate-input">
                  <textarea
                    autoFocus
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                    placeholder={mode === 'change' ? t('change_placeholder') : t('ask_placeholder')}
                    rows={3}
                  />
                  <div className="btn-row">
                    <button
                      type="button"
                      className="btn primary"
                      disabled={sending || !text.trim()}
                      onClick={() => send({ action: mode, text })}
                    >
                      {mode === 'change' ? t('send_change') : t('send_question')}
                    </button>
                    <button type="button" className="btn ghost" onClick={() => setMode(null)}>
                      {t('cancel')}
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
          <button type="button" className="link-btn muted" onClick={() => send({ action: 'pause' })}>
            {t('pause')}
          </button>
        </div>
      )}
    </section>
  );
}
