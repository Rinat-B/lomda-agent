import { useCallback, useEffect, useReducer, useRef, useState } from 'react';
import GateCard from './GateCard.jsx';
import Markdown from './Markdown.jsx';
import Modal from './Modal.jsx';
import Sidebar from './Sidebar.jsx';
import { api, apiUrl, download, openEvents, post } from './api.js';
import { t } from './i18n.js';
import { initialState, reducer } from './store.js';

const MODAL_KINDS = ['yesno', 'confirm', 'choice'];

function ChatItem({ item, state, onAnswer, onBack, onPreview }) {
  switch (item.kind) {
    case 'user':
      return (
        <div className="msg user">
          <div className="bubble" dir="auto">
            {item.gate && <span className="muted gate-tag">{item.gate}: </span>}
            {item.text}
          </div>
        </div>
      );
    case 'node':
      return (
        <div className="status-line" title={item.name}>
          <span className="status-tag" dir="ltr">INFO</span>
          <span>{item.label}</span>
          {item.detail && <span className="muted" dir="ltr">({item.detail})</span>}
        </div>
      );
    case 'info':
      return (
        <div className="status-line" dir="auto">
          <span className="status-tag" dir="ltr">INFO</span>
          <span>{item.text}</span>
        </div>
      );
    case 'cost_line':
      return (
        <div className="status-line cost" dir="auto">
          <span className="status-tag" dir="ltr">COST</span>
          <span>{item.text.replace(/^\[COST\]\s*/, '')}</span>
        </div>
      );
    case 'error':
      return (
        <div className="msg agent">
          <div className="bubble error" role="alert">
            <strong>{t('error_title')}</strong>
            <span dir="auto">{item.text.replace(/^\[ERROR\]\s*/, '')}</span>
          </div>
        </div>
      );
    case 'markdown':
      return (
        <div className="msg agent">
          <div className="bubble">
            <Markdown text={item.text} />
          </div>
        </div>
      );
    case 'gate':
      if (MODAL_KINDS.includes(item.gate.kind)) {
        return (
          <div className="status-line">
            <span className="status-tag" dir="ltr">HITL</span>
            <span>{item.gate.title}</span>
          </div>
        );
      }
      return (
        <GateCard
          gate={item.gate}
          active={state.gate?.id === item.gate.id && !state.closedGates[item.gate.id]}
          onAnswer={onAnswer}
          onBack={onBack}
          onPreview={onPreview}
        />
      );
    case 'saved':
      return (
        <div className="msg agent">
          <div className="bubble success">
            <strong>{t('lesson_saved')}</strong>
            <span className="mono small" dir="ltr">{item.path}</span>
            {item.url && (
              <button type="button" className="btn primary" onClick={() => onPreview(item.url)}>
                {t('open_lesson')}
              </button>
            )}
          </div>
        </div>
      );
    default:
      return (
        <div className={`msg agent line ${item.style || ''}`}>
          <div className={`bubble ${item.style || ''}`} dir={item.style === 'path' ? 'ltr' : 'auto'}>
            {item.text}
          </div>
        </div>
      );
  }
}

function HitlModal({ gate, onAnswer }) {
  const [sending, setSending] = useState(false);
  const answer = async (action, choice) => {
    setSending(true);
    try {
      await onAnswer({ gate_id: gate.id, action, ...(choice ? { choice } : {}) });
    } finally {
      setSending(false);
    }
  };
  return (
    <Modal
      title={gate.title}
      footer={gate.kind === 'choice' ? (
        <div className="choice-buttons">
          {gate.options.map((o, i) => (
            <button
              key={o.value}
              type="button"
              className={`btn ${i === 0 ? 'primary' : ''}`}
              disabled={sending}
              onClick={() => answer('choice', o.value)}
            >
              {o.label}
            </button>
          ))}
        </div>
      ) : (
        <>
          <button type="button" className="btn primary" disabled={sending} onClick={() => answer('yes')}>
            {t('yes')}
          </button>
          <button type="button" className="btn" disabled={sending} onClick={() => answer('no')}>
            {t('no')}
          </button>
        </>
      )}
    >
      <Markdown text={gate.markdown} />
      {gate.question && <p className="gate-question">{gate.question}</p>}
    </Modal>
  );
}

function SettingsModal({ onClose, onNotice, fake }) {
  const [info, setInfo] = useState(null);
  const [key, setKey] = useState('');
  const [error, setError] = useState('');
  useEffect(() => {
    api('/api/settings').then(setInfo).catch((e) => setError(e.message));
  }, []);
  const save = async () => {
    setError('');
    try {
      const r = await post('/api/settings', { openrouter_api_key: key });
      setInfo((i) => ({ ...i, key_set: true, key_hint: r.key_hint }));
      setKey('');
      onNotice(t('key_saved'));
    } catch (e) {
      setError(e.message);
    }
  };
  return (
    <Modal title={t('settings_title')} onClose={onClose}>
      {fake && <p className="notice">{t('fake_mode')}</p>}
      <label className="field">
        <span>{t('key_label')}</span>
        <input
          type="password"
          dir="ltr"
          value={key}
          placeholder={t('key_placeholder')}
          onChange={(e) => setKey(e.target.value)}
          autoComplete="off"
        />
      </label>
      <p className="small">{info?.key_set ? t('key_set', { hint: info.key_hint }) : t('key_missing')}</p>
      {info && (
        <p className="small muted">
          {t('key_where')} <span dir="ltr" className="mono">{info.file}</span>
        </p>
      )}
      {error && <p className="error-text" role="alert">{error}</p>}
      <div className="btn-row">
        <button type="button" className="btn primary" disabled={!key.trim()} onClick={save}>
          {t('save')}
        </button>
      </div>
    </Modal>
  );
}

function ResumeModal({ onClose, onResume }) {
  const [sessions, setSessions] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    api('/api/sessions').then((r) => setSessions(r.sessions)).catch((e) => setError(e.message));
  }, []);
  return (
    <Modal title={t('resume_title')} onClose={onClose}>
      {error && <p className="error-text">{error}</p>}
      {sessions && !sessions.length && <p>{t('resume_none')}</p>}
      <ul className="resume-list">
        {(sessions || []).map((s, i) => (
          <li key={s.thread_id}>
            <span>
              {`${i + 1}. `}
              {t('resume_item', {
                date: s.date,
                files: s.files.length ? s.files.join(', ') : t('resume_no_files'),
                gate: s.gate_label,
              })}
            </span>
            <button type="button" className="btn small primary" onClick={() => onResume(s.thread_id)}>
              {t('resume_go')}
            </button>
          </li>
        ))}
      </ul>
    </Modal>
  );
}

function HelpModal({ onClose }) {
  const [text, setText] = useState('');
  useEffect(() => {
    api('/api/help').then((r) => setText(r.markdown)).catch((e) => setText(e.message));
  }, []);
  return (
    <Modal title={t('help')} onClose={onClose} wide>
      <Markdown text={text} />
    </Modal>
  );
}

function ConfirmModal({ title, text, onYes, onNo }) {
  return (
    <Modal
      title={title}
      onClose={onNo}
      footer={(
        <>
          <button type="button" className="btn primary" onClick={onYes}>
            {t('yes')}
          </button>
          <button type="button" className="btn" onClick={onNo}>
            {t('no')}
          </button>
        </>
      )}
    >
      <Markdown text={text} />
    </Modal>
  );
}

export default function App({ health }) {
  const [state, dispatch] = useReducer(reducer, initialState);
  const [connected, setConnected] = useState(true);
  const [input, setInput] = useState('');
  const [dialog, setDialog] = useState(null); // help | settings | resume | {confirm} | {preview}
  const [toast, setToast] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [keySet, setKeySet] = useState(true);
  const [refreshKey, setRefreshKey] = useState(0);
  const endRef = useRef(null);
  const fileRef = useRef(null);
  const dragDepth = useRef(0);

  const showError = useCallback((text) => setToast({ kind: 'error', text }), []);
  const showNotice = useCallback((text) => setToast({ kind: 'notice', text }), []);

  useEffect(() => {
    document.title = t('app_title');
    api('/api/state')
      .then((s) => {
        dispatch({ type: 'snapshot', state: s });
        setKeySet(s.key_set);
      })
      .catch((e) => showError(e.message));
    const source = openEvents((event) => {
      dispatch({ type: 'event', event });
      if (event.type === 'run_finished') setRefreshKey((k) => k + 1);
    }, setConnected);
    return () => source.close();
  }, [showError]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [state.items.length]);

  useEffect(() => {
    if (!toast) return undefined;
    const id = setTimeout(() => setToast(null), toast.kind === 'error' ? 9000 : 4000);
    return () => clearTimeout(id);
  }, [toast]);

  const answerGate = useCallback(async (answer) => {
    try {
      await post('/api/gate', answer);
    } catch (e) {
      showError(e.message);
      throw e;
    }
  }, [showError]);

  const goBack = useCallback(async (gate, target, change) => {
    try {
      const r = await api(`/api/gate/back?target=${encodeURIComponent(target)}&change=${encodeURIComponent(change || '')}`);
      setDialog({
        confirm: {
          title: t('back_confirm'),
          text: r.text,
          onYes: () => {
            setDialog(null);
            answerGate({ gate_id: gate.id, action: 'back', target, text: change || '' }).catch(() => {});
          },
        },
      });
    } catch (e) {
      showError(e.message);
    }
  }, [answerGate, showError]);

  const send = async () => {
    const text = input.trim();
    if (!text) return;
    setInput('');
    if (text.toLowerCase() === '/resume') {  // the list as buttons; '/resume N' goes to the server
      setDialog('resume');
      return;
    }
    try {
      await post('/api/message', { text });
    } catch (e) {
      showError(e.message);
    }
  };

  const uploadFiles = async (fileList) => {
    const files = Array.from(fileList || []);
    if (!files.length) return;
    const form = new FormData();
    for (const f of files) form.append('files', f, f.name);
    showNotice(t('uploading', { name: files.map((f) => f.name).join(', ') }));
    try {
      await api('/api/files', { method: 'POST', form });
    } catch (e) {
      showError(e.message);
    }
  };

  const summary = async () => {
    try {
      const name = await download('/api/summary');
      showNotice(t('summary_done', { name }));
    } catch (e) {
      showError(e.message);
    }
  };

  const newSession = () => setDialog({
    confirm: {
      title: t('new'),
      text: t('new_confirm'),
      onYes: async () => {
        setDialog(null);
        try {
          await post('/api/sessions/new');
          setRefreshKey((k) => k + 1);
        } catch (e) {
          showError(e.message);
        }
      },
    },
  });

  const resume = async (threadId) => {
    setDialog(null);
    try {
      await post('/api/sessions/resume', { thread_id: threadId });
    } catch (e) {
      showError(e.message);
    }
  };

  const switchProfile = (p) => setDialog({
    confirm: {
      title: t('profile_confirm', { profile: p.name }),
      text: p.explain,
      onYes: async () => {
        setDialog(null);
        try {
          await post('/api/model', { profile: p.name });
          setRefreshKey((k) => k + 1);
        } catch (e) {
          showError(e.message);
        }
      },
    },
  });

  const onDragEnter = (e) => {
    if (!e.dataTransfer?.types?.includes('Files')) return;
    e.preventDefault();
    dragDepth.current += 1;
    setDragging(true);
  };
  const onDragLeave = () => {
    dragDepth.current = Math.max(0, dragDepth.current - 1);
    if (!dragDepth.current) setDragging(false);
  };
  const onDrop = (e) => {
    e.preventDefault();
    dragDepth.current = 0;
    setDragging(false);
    uploadFiles(e.dataTransfer.files);
  };

  const modalGate = state.gate && MODAL_KINDS.includes(state.gate.kind) ? state.gate : null;
  let status = t('status_idle');
  if (state.gate) status = t('status_waiting');
  else if (state.busy) status = t('status_working', { node: state.node || '…' });

  return (
    <div
      className="app"
      onDragEnter={onDragEnter}
      onDragOver={(e) => e.preventDefault()}
      onDragLeave={onDragLeave}
      onDrop={onDrop}
    >
      <header className="topbar">
        <div className="brand">
          <span className="logo" aria-hidden="true">ל</span>
          <h1>{t('app_title')}</h1>
          {health?.version && <span className="muted version" dir="rtl">{t('version', { version: `⁦${health.version}⁩` })}</span>}
          {health?.fake && <span className="pill warn">{t('fake_mode')}</span>}
        </div>
        <div className={`status ${state.gate ? 'waiting' : state.busy ? 'working' : ''}`} aria-live="polite">
          <span className="status-dot" aria-hidden="true" />
          {status}
        </div>
        <nav className="toolbar">
          <button type="button" className="btn ghost" onClick={() => setDialog('help')}>{t('help')}</button>
          <button type="button" className="btn ghost" onClick={summary}>{t('summary')}</button>
          <button type="button" className="btn ghost" onClick={() => setDialog('resume')}>{t('resume')}</button>
          <button type="button" className="btn ghost" onClick={newSession}>{t('new')}</button>
          <button type="button" className="btn ghost" onClick={() => setDialog('settings')}>{t('settings')}</button>
        </nav>
      </header>

      {!connected && <div className="banner error">{t('offline')}</div>}
      {!keySet && !health?.fake && (
        <div className="banner warn">
          {t('key_missing')}{' '}
          <button type="button" className="link-btn" onClick={() => setDialog('settings')}>{t('settings')}</button>
        </div>
      )}

      <div className="layout">
        <main className="chat">
          <div className="messages">
            <div className="msg agent">
              <div className="bubble welcome">{t('welcome')}</div>
            </div>
            {state.items.map((item) => (
              <ChatItem
                key={item.key}
                item={item}
                state={state}
                onAnswer={answerGate}
                onBack={goBack}
                onPreview={(url) => setDialog({ preview: url })}
              />
            ))}
            <div ref={endRef} />
          </div>
          <form
            className="composer"
            onSubmit={(e) => {
              e.preventDefault();
              send();
            }}
          >
            <button type="button" className="icon-btn" onClick={() => fileRef.current?.click()} aria-label={t('attach')} title={t('attach')}>
              📎
            </button>
            <input
              ref={fileRef}
              type="file"
              multiple
              hidden
              accept=".pptx,.docx,.pdf,.txt,.md"
              onChange={(e) => {
                uploadFiles(e.target.files);
                e.target.value = '';
              }}
            />
            <textarea
              value={input}
              rows={1}
              dir="auto"
              placeholder={state.gate ? t('placeholder_gate') : t('placeholder')}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  send();
                }
              }}
            />
            <button type="submit" className="btn primary" disabled={!input.trim()}>{t('send')}</button>
          </form>
        </main>
        <Sidebar
          files={state.files}
          totals={state.totals}
          profile={state.profile}
          onSwitchProfile={switchProfile}
          onError={showError}
          onNotice={showNotice}
          refreshKey={refreshKey}
        />
      </div>

      {dragging && <div className="drop-overlay">{t('drop_here')}</div>}
      {modalGate && <HitlModal key={modalGate.id} gate={modalGate} onAnswer={answerGate} />}
      {dialog === 'help' && <HelpModal onClose={() => setDialog(null)} />}
      {dialog === 'settings' && (
        <SettingsModal
          fake={health?.fake}
          onClose={() => setDialog(null)}
          onNotice={(text) => {
            setKeySet(true);
            showNotice(text);
          }}
        />
      )}
      {dialog === 'resume' && <ResumeModal onClose={() => setDialog(null)} onResume={resume} />}
      {dialog?.confirm && (
        <ConfirmModal
          title={dialog.confirm.title}
          text={dialog.confirm.text}
          onYes={dialog.confirm.onYes}
          onNo={() => setDialog(null)}
        />
      )}
      {dialog?.preview && (
        <Modal title={t('preview_title')} onClose={() => setDialog(null)} wide>
          <iframe className="preview-frame" title={t('preview_title')} src={apiUrl(dialog.preview)} />
        </Modal>
      )}
      {toast && (
        <div className={`toast ${toast.kind}`} role={toast.kind === 'error' ? 'alert' : 'status'}>
          {toast.text}
        </div>
      )}
    </div>
  );
}
