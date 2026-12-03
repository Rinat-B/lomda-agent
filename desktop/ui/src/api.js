import { t } from './i18n.js';

// In the browser (Vite proxy or the sidecar serving the UI) the API is on the same origin.
// In Tauri the page asks the shell for the sidecar's port.
let base = '';

export async function initBase() {
  const invoke = window.__TAURI__?.core?.invoke;
  if (invoke) {
    const port = await invoke('api_port');
    base = `http://127.0.0.1:${port}`;
  }
  return base;
}

export const apiUrl = (path) => (path && path.startsWith('/') ? base + path : path);

export class ApiError extends Error {}

export async function api(path, { method = 'GET', body, form } = {}) {
  let res;
  try {
    res = await fetch(base + path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: form || (body ? JSON.stringify(body) : undefined),
    });
  } catch {
    throw new ApiError(t('network'));
  }
  const type = res.headers.get('content-type') || '';
  if (!res.ok) {
    let message = '';
    if (type.includes('json')) {
      try {
        message = (await res.json()).message || '';
      } catch {
        message = '';
      }
    }
    throw new ApiError(message || t('error_generic', { detail: res.status }));
  }
  return type.includes('json') ? res.json() : res;
}

export const post = (path, body) => api(path, { method: 'POST', body: body || {} });

export async function waitForSidecar(onTry) {
  for (let i = 0; ; i += 1) {
    try {
      const res = await fetch(`${base}/api/health`);
      if (res.ok) return res.json();
    } catch {
      // not up yet
    }
    onTry?.(i);
    await new Promise((r) => setTimeout(r, i < 20 ? 250 : 1000));
  }
}

export function openEvents(onEvent, onState) {
  const source = new EventSource(`${base}/api/events?after=0`);
  const types = ['node', 'line', 'markdown', 'error', 'gate', 'gate_closed', 'cost', 'cost_line', 'lesson_saved',
    'files', 'run_started', 'run_finished', 'profile', 'session_new', 'user', 'info'];
  for (const type of types) {
    source.addEventListener(type, (e) => {
      onState?.(true); // an event arrived: the connection is back, even if onopen was missed after a retry
      try {
        onEvent(JSON.parse(e.data));
      } catch {
        // a malformed event is skipped
      }
    });
  }
  source.onopen = () => onState?.(true);
  source.onerror = () => onState?.(false);
  return source;
}

export async function download(path) {
  const res = await api(path);
  const blob = await res.blob();
  const header = res.headers.get('content-disposition') || '';
  const match = header.match(/filename="?([^";]+)"?/);
  const name = match ? match[1] : 'summary.txt';
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 5000);
  return name;
}
