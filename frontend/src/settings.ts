/**
 * How the user arranged the view. The browser keeps it per address, and every start of the
 * program has another one: so the program keeps it too, and hands it back at the start.
 */
import { api } from './api';

let waiting: Record<string, string> = {};
let timer: number | undefined;

function send() {
  window.clearTimeout(timer);
  if (!Object.keys(waiting).length) return;
  const changes = waiting;
  waiting = {};
  api.saveSettings(changes).catch(() => { /* the program is gone: remembered for this visit only */ });
}

window.addEventListener('pagehide', send);

/** Remembers a setting. Several changes in a row, as while dragging, are sent together. */
export function keep(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // private mode: the program still keeps it
  }
  waiting[key] = value;
  window.clearTimeout(timer);
  timer = window.setTimeout(send, 300);
}

/** Before the interface reads its settings. It starts without them if they cannot be had. */
export async function restoreSettings() {
  try {
    for (const [key, value] of Object.entries(await api.settings())) localStorage.setItem(key, value);
  } catch {
    // the defaults then
  }
}
