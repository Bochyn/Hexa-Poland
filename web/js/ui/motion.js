const timers = new WeakMap();

export function leaveMs() {
  const v = getComputedStyle(document.documentElement).getPropertyValue("--dur-mid").trim();
  const n = parseFloat(v);
  return Number.isFinite(n) ? (v.endsWith("ms") ? n : n * 1000) : 0;
}

export function growOnce(el, ms = 1500) {
  if (!el) return;
  el.classList.add("grow");
  clearTimeout(timers.get(el));
  timers.set(el, setTimeout(() => el.classList.remove("grow"), ms));
}

export function afterLeave(el, fn) {
  const ms = leaveMs();
  if (!ms) return fn();
  setTimeout(() => { if (el.hidden) fn(); }, ms + 60);
}

export function rememberFocus() {
  const el = document.activeElement;
  return () => { if (el && el !== document.body && el.isConnected) el.focus?.({ preventScroll: true }); };
}
