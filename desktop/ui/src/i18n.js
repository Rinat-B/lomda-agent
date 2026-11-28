// Every user-facing string comes from agent/assets/messages_he.json (bundled at build time).
import messages from '../../../agent/assets/messages_he.json';

function lookup(key) {
  let node = messages;
  for (const part of key.split('.')) {
    if (node == null || typeof node !== 'object' || !(part in node)) return null;
    node = node[part];
  }
  return node;
}

function format(text, vars) {
  if (!vars) return text;
  return text.replace(/\{(\w+)(?::[^}]*)?\}/g, (whole, name) => (name in vars ? String(vars[name]) : whole));
}

/** A UI string: desktop.ui.<key>. */
export function t(key, vars) {
  const text = lookup(`desktop.ui.${key}`);
  return typeof text === 'string' ? format(text, vars) : key;
}

/** Any string by its full dotted key (e.g. "gate.back.going.topics"). */
export function m(key, vars) {
  const text = lookup(key);
  return typeof text === 'string' ? format(text, vars) : key;
}
