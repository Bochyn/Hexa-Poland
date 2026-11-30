import { motionMs, easeOut } from "../palette.js";

let cur = { key: null, t0: 0, ms: 0 };

export function selectionProgress(key, now = performance.now(), reduced) {
  if (key == null) { cur = { key: null, t0: 0, ms: 0 }; return 1; }
  if (!now) return 1;
  if (cur.key !== key) cur = { key, t0: now, ms: motionMs("mid", reduced) };
  return cur.ms <= 0 ? 1 : easeOut((now - cur.t0) / cur.ms);
}

export function selectionBusy(now = performance.now()) {
  return cur.key != null && cur.ms > 0 && now - cur.t0 < cur.ms;
}

export function resetSelectionFade() {
  cur = { key: null, t0: 0, ms: 0 };
}
