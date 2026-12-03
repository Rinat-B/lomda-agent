// The chat state, rebuilt from the sidecar's events (a reload replays them from id 0).

export const initialState = {
  items: [],
  gate: null,
  closedGates: {},
  busy: false,
  node: null,
  totals: null,
  files: [],
  profile: null,
  lastId: 0,
};

export function reducer(state, action) {
  if (action.type === 'local') {
    return { ...state, items: [...state.items, { key: `local-${Date.now()}-${Math.random()}`, ...action.item }] };
  }
  if (action.type === 'clear') {
    return { ...state, items: [], gate: null, node: null, files: [], totals: null };
  }
  if (action.type === 'snapshot') {
    const s = action.state;
    return { ...state, busy: s.busy, files: s.files, totals: s.totals, profile: s.profile };
  }
  if (action.type !== 'event') return state;
  const ev = action.event;
  if (ev.id <= state.lastId) return state;
  const next = { ...state, lastId: ev.id };
  const push = (item) => {
    next.items = [...state.items, { key: `e${ev.id}`, ...item }];
  };
  switch (ev.type) {
    case 'session_new':
      return { ...initialState, lastId: ev.id, profile: state.profile };
    case 'run_started':
      next.busy = true;
      break;
    case 'run_finished':
      next.busy = false;
      next.node = null;
      next.totals = ev.totals;
      next.files = ev.files;
      break;
    case 'node':
      if (!ev.history) next.node = ev.label || ev.name;
      push({ kind: 'node', label: ev.label || ev.name, name: ev.name, detail: ev.detail });
      break;
    case 'user':
      push({ kind: 'user', text: ev.text, gate: ev.gate || '', history: !!ev.history });
      break;
    case 'line':
      push({ kind: 'line', text: ev.text, style: ev.style });
      break;
    case 'info':
      push({ kind: 'info', text: ev.text });
      break;
    case 'markdown':
      push({ kind: 'markdown', text: ev.text });
      break;
    case 'error':
      push({ kind: 'error', text: ev.text });
      break;
    case 'cost_line':
      next.totals = ev.totals || state.totals;
      push({ kind: 'cost_line', text: ev.text });
      break;
    case 'cost':
      next.totals = ev.totals;
      break;
    case 'files':
      next.files = ev.files;
      break;
    case 'profile':
      next.profile = ev.profile;
      break;
    case 'gate':
      if (ev.history) {
        // a gate of a resumed conversation: shown closed, in its place
        next.closedGates = { ...state.closedGates, [ev.gate.id]: true };
      } else {
        next.gate = ev.gate;
      }
      push({ kind: 'gate', gate: ev.gate, history: !!ev.history });
      break;
    case 'gate_closed':
      next.closedGates = { ...state.closedGates, [ev.gate_id]: true };
      if (state.gate && state.gate.id === ev.gate_id) next.gate = null;
      break;
    case 'lesson_saved':
      push({ kind: 'saved', url: ev.url, path: ev.path });
      break;
    default:
      break;
  }
  return next;
}
