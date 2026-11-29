import { useCallback, useEffect, useState } from 'react';
import { api, post } from './api.js';
import { t } from './i18n.js';

function money(value) {
  return `$${(value || 0).toFixed(4)}`;
}

function Section({ title, children, action }) {
  return (
    <section className="side-section">
      <div className="side-head">
        <h3>{title}</h3>
        {action}
      </div>
      {children}
    </section>
  );
}

function Files({ files }) {
  if (!files.length) return <p className="muted">{t('no_files')}</p>;
  return (
    <ul className="file-list">
      {files.map((f) => (
        <li key={f.name}>
          <span className="file-kind">{f.kind}</span>
          <span className="file-name" dir="auto">{f.name}</span>
          {f.units != null && <span className="muted small">{t('file_units', f)}</span>}
        </li>
      ))}
    </ul>
  );
}

function Mcp({ onError, onNotice }) {
  const [servers, setServers] = useState(null);
  const [secrets, setSecrets] = useState({});
  const load = useCallback(() => {
    api('/api/mcp').then((r) => setServers(r.servers)).catch((e) => onError(e.message));
  }, [onError]);
  useEffect(load, [load]);

  const save = async (name) => {
    try {
      const r = await post('/api/mcp/auth', { name, secret: secrets[name] || '' });
      setSecrets((s) => ({ ...s, [name]: '' }));
      onNotice(r.message);
      load();
    } catch (e) {
      onError(e.message);
    }
  };

  return (
    <Section
      title={t('mcp_title')}
      action={(
        <button type="button" className="link-btn small" onClick={load}>
          {t('mcp_refresh')}
        </button>
      )}
    >
      {servers === null ? (
        <p className="muted">…</p>
      ) : (
        <ul className="mcp-list">
          {servers.map((s) => (
            <li key={s.name}>
              <div className="mcp-row">
                <span className={`dot ${s.connected ? 'ok' : 'bad'}`} aria-hidden="true" />
                <span dir="ltr" className="mono">{s.name}</span>
                <span className="muted small">{s.connected ? t('mcp_connected') : t('mcp_failed')}</span>
              </div>
              {s.tools.map((tool) => (
                <div key={tool.name} className="mcp-tool small">
                  <span dir="ltr" className="mono">{tool.name}</span>
                  {tool.description && <span className="muted"> · {tool.description}</span>}
                </div>
              ))}
              {s.needs_auth && (
                <div className="mcp-auth">
                  <span className="small">{s.auth_set ? t('mcp_auth_set') : t('mcp_auth_needed')}</span>
                  <input
                    type="password"
                    value={secrets[s.name] || ''}
                    placeholder={t('mcp_auth_placeholder')}
                    onChange={(e) => setSecrets((x) => ({ ...x, [s.name]: e.target.value }))}
                  />
                  <button type="button" className="btn small" onClick={() => save(s.name)} disabled={!secrets[s.name]}>
                    {t('save')}
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

function Cost({ totals, refreshKey }) {
  const [detail, setDetail] = useState(null);
  useEffect(() => {
    api('/api/cost').then(setDetail).catch(() => setDetail(null));
  }, [refreshKey]);
  const total = totals || detail?.total;
  return (
    <Section title={t('cost_title')}>
      {!total || !total.calls ? (
        <p className="muted">{t('no_cost')}</p>
      ) : (
        <>
          <div className="stats">
            <div>
              <span className="stat-num">{total.calls}</span>
              <span className="stat-label">{t('calls')}</span>
            </div>
            <div>
              <span className="stat-num">{total.total_tokens.toLocaleString('he-IL')}</span>
              <span className="stat-label">{t('tokens')}</span>
            </div>
            <div>
              <span className="stat-num" dir="ltr">{money(total.cost)}</span>
              <span className="stat-label">{t('cost')}</span>
            </div>
          </div>
          {detail && detail.by_node.length > 0 && (
            <details className="cost-detail">
              <summary>{t('by_node')}</summary>
              <table>
                <tbody>
                  {detail.by_node.map((r) => (
                    <tr key={r.name}>
                      <td dir="ltr" className="mono">{r.name}</td>
                      <td>{r.calls}</td>
                      <td dir="ltr">{money(r.cost)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </details>
          )}
          {detail && detail.by_model.length > 0 && (
            <details className="cost-detail">
              <summary>{t('by_model')}</summary>
              <table>
                <tbody>
                  {detail.by_model.map((r) => (
                    <tr key={r.name}>
                      <td dir="ltr" className="mono">{r.name}</td>
                      <td>{r.calls}</td>
                      <td dir="ltr">{money(r.cost)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </details>
          )}
        </>
      )}
    </Section>
  );
}

function Profile({ profile, onSwitch, refreshKey }) {
  const [model, setModel] = useState(null);
  useEffect(() => {
    api('/api/model').then(setModel).catch(() => setModel(null));
  }, [profile, refreshKey]);
  if (!model) return null;
  return (
    <Section title={t('profile_title')}>
      <div className="profile-row">
        {model.profiles.map((p) => (
          <button
            key={p.name}
            type="button"
            className={`chip ${p.name === model.profile ? 'on' : ''}`}
            onClick={() => p.name !== model.profile && onSwitch(p)}
            aria-pressed={p.name === model.profile}
            dir="ltr"
          >
            {p.name}
          </button>
        ))}
      </div>
      <ul className="roles small">
        {model.roles.map((r) => (
          <li key={r.role}>
            <span>{r.label}</span>
            <span dir="ltr" className="mono muted">{r.models[0]}</span>
          </li>
        ))}
      </ul>
    </Section>
  );
}

export default function Sidebar({ files, totals, profile, onSwitchProfile, onError, onNotice, refreshKey }) {
  return (
    <aside className="sidebar">
      <Section title={t('files_title')}>
        <Files files={files} />
      </Section>
      <Mcp onError={onError} onNotice={onNotice} />
      <Cost totals={totals} refreshKey={refreshKey} />
      <Profile profile={profile} onSwitch={onSwitchProfile} refreshKey={refreshKey} />
    </aside>
  );
}
