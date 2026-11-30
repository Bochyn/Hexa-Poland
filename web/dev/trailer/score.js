import { fadeOf } from "./timing.js";

export const SR = 48000;
export const KEY = { tonic: "A", mode: "minor" };
export const BPM = 126;
export const BEAT = 60 / BPM;
const TARGET_LUFS = -16;
const CEILING_DB = -1.2;

const mtof = (m) => 440 * 2 ** ((m - 69) / 12);
const dbToGain = (db) => 10 ** (db / 20);

function prng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function clock(sb) {
  const S = Object.fromEntries(sb.shots.map((s) => [s.id, s]));
  const need = ["title", "tatry", "warszawa", "lenses", "layers", "city", "corridors", "end"];
  for (const id of need) if (!S[id]) throw new Error(`score: storyboard has no "${id}" shot`);
  const hit = (id) => {
    const s = S[id], f = fadeOf(sb, s);
    return s.t0 + (s.trans === "dip" ? f * 0.5 : s.trans === "punch" ? f * 0.4 : 0);
  };
  const at = (id, f) => S[id].t0 + (S[id].t1 - S[id].t0) * f;
  const cue = (id, k, fb) => S[id].t0 + (S[id].cues?.[k] ?? fb);
  return { S, hit, at, cue, end: sb.duration };
}

const CH = {
  Am: { root: 9, pad: [57, 60, 64, 69] }, F: { root: 5, pad: [57, 60, 65, 69] }, C: { root: 0, pad: [55, 60, 64, 67] },
  G: { root: 7, pad: [55, 59, 62, 67] }, Dm: { root: 2, pad: [57, 62, 65, 69] }, E: { root: 4, pad: [56, 59, 64, 68] },
  Em: { root: 4, pad: [55, 59, 64, 67] }, A: { root: 9, pad: [57, 61, 64, 69] }, Am9: { root: 9, pad: [59, 60, 64, 69] },
  Fmaj7: { root: 5, pad: [57, 60, 64, 65] },
};
const BASS = { Am: 33, F: 41, C: 36, G: 43, Dm: 38, E: 40, Em: 40, A: 33, Am9: 33, Fmaj7: 41 };
const PEDAL = { Am: 1, Am9: 1, A: 1, F: 0.7, Dm: 0.7, C: 0.5, E: 0.35, G: 0.12, Em: 0.15, Fmaj7: 0.7 };
const A1 = 33, E2 = 40;
const isRootOrFifth = (c, m) => [0, 7].includes((((m - c.root) % 12) + 12) % 12);
export const PROGRESSION = ["Am", "F", "C", "G", "Dm", "E", "Am", "F", "C", "G", "Em", "E", "Am", "A"];

export const MOTIF = [64, 69, 72, 71, 68, 69];
const CELL = [0, 1, 1.5, 2, 3, 4];
const motifAt = (t0, unit, n = 6) => CELL.slice(0, n).map((u) => t0 + u * unit);

function plan(sb) {
  const { S, hit, at, cue, end } = clock(sb);
  const t = (id, k) => S[id][k];
  const chord = (time, name, up) => ({ t: time, bass: BASS[name], pad: CH[name].pad, root: CH[name].root, ...(up ? { up } : {}), name });
  const chords = [
    chord(0, "Am"),
    chord(hit("tatry") + 0.1, "F"),
    chord(at("tatry", 0.5), "C"),
    chord(hit("warszawa"), "G"),
    chord(at("warszawa", 0.5), "Dm"),
    chord(t("warszawa", "t1") - 1.0, "E"),
    chord(t("lenses", "t0"), "Am", true),
    chord(cue("lenses", 1, 2.3), "F", true),
    chord(cue("lenses", 2, 3.8), "C", true),
    chord(t("lenses", "t1") - 0.9, "G", true),
    chord(t("layers", "t0"), "Am", true),
    chord(cue("layers", 1, 1.85), "F", true),
    chord(cue("layers", 3, 3.25), "Dm", true),
    chord(t("layers", "t1") - 0.7, "E", true),
    chord(t("city", "t0") + 0.2, "Am9"),
    chord(cue("city", 0, 1.1), "F"),
    chord(at("city", 0.6), "Em"),
    chord(t("city", "t1") - 0.9, "E"),
    chord(hit("corridors"), "F", true),
    chord(at("corridors", 0.45), "G", true),
    chord(t("corridors", "t1") - 0.85, "E", true),
    chord(t("end", "t0"), "A", true),
  ];
  const timp = [
    [0.04, A1, 0.26],
    [hit("tatry"), A1 + 12, 0.4],
    [hit("warszawa"), A1 + 12, 0.8],
    [t("lenses", "t0"), A1 + 12, 0.64],
    [hit("corridors"), E2, 0.82],
    [t("end", "t0"), A1 + 12, 0.9],
  ];
  const risers = [[hit("warszawa"), 0.7, 1], [hit("corridors"), 0.8, 1], [t("end", "t0"), 0.9, 0.55]];
  const bells = [];
  motifAt(0.3, BEAT * 0.7, 3).forEach((x, i) => bells.push([x, MOTIF[i], i ? 0.5 : 0.55, i === 2 ? 1.6 : 1.3]));
  bells.push(
    [cue("lenses", 1, 2.3), 76, 0.45, 1], [cue("lenses", 2, 3.8), 81, 0.42, 1],
    [cue("layers", 0, 1.15), 76, 0.5, 1], [cue("layers", 1, 1.85), 79, 0.5, 1],
    [cue("layers", 2, 2.55), 81, 0.5, 1], [cue("layers", 3, 3.25), 84, 0.55, 1.2],
    [cue("layers", 3, 3.25) + 0.11, 88, 0.25, 1.2],
    [cue("city", 0, 1.1), 84, 0.35, 1.2],
  );
  motifAt(cue("city", 1, 1.3) + 0.9, BEAT * 0.6, 3).forEach((x, i) => bells.push([x, MOTIF[i], i ? 0.3 : 0.32, i === 2 ? 1.5 : 1.2]));
  const chordAt = (time) => chords.filter((c) => c.t <= time).pop() ?? chords[0];
  const lilt = (a, b) => {
    for (let bar = a; bar < b; bar += 3 * BEAT) {
      const c = chordAt(bar);
      const top = c.pad.map((m) => m + 12).filter((m) => isRootOrFifth(c, m - 12));
      bells.push([bar + BEAT, top[0] ?? c.pad[3] + 12, 0.2, 0.3], [bar + 2 * BEAT, top[1] ?? top[0] ?? c.pad[3] + 12, 0.13, 0.3]);
    }
  };
  lilt(t("lenses", "t0") + 0.4, t("city", "t0") - 0.5);
  lilt(hit("corridors") + 0.2, t("corridors", "t1") - 0.9);
  const horn = [];
  const lu = BEAT / 2;
  motifAt(t("lenses", "t0") + 0.08, lu, 3).forEach((x, i) => horn.push([x, MOTIF[i], i === 2 ? 1.2 : (CELL[i + 1] - CELL[i]) * lu + 0.06, 0.5]));
  const e0 = t("end", "t0"), eu = BEAT * 0.55, lastEnd = end - 1.6;
  const eon = motifAt(e0 - CELL[5] * eu, eu);
  MOTIF.forEach((m, i) => {
    const len = i === 5 ? lastEnd - e0 : eon[i + 1] - eon[i] + 0.06;
    horn.push([eon[i], m, len, i === 5 ? 0.72 : 0.66]);
    bells.push([eon[i], m, i === 5 ? 0.62 : 0.5, i === 5 ? 1.8 : 1.1]);
  });
  const city0 = t("city", "t0"), lens0 = t("lenses", "t0"), wond = cue("layers", 3, 3.25);
  const levels = {
    strings: [[0, 0.2], [t("tatry", "t0"), 0.26], [hit("tatry") + 0.8, 0.52], [hit("warszawa"), 0.56], [lens0 - 0.4, 0.62],
      [lens0 - 0.02, 0.5], [lens0 + 0.35, 0.8], [t("layers", "t0"), 0.82], [t("layers", "t1") - 0.3, 0.92],
      [city0 + 0.6, 0.3], [t("city", "t1") - 0.5, 0.38], [hit("corridors"), 0.85], [t("end", "t0"), 1.0], [end, 1.0]],
    brass: [[0, 0], [hit("warszawa"), 0], [hit("warszawa") + 1.2, 0.35], [lens0 - 0.4, 0.45], [lens0 - 0.02, 0.38], [lens0 + 0.4, 0.6],
      [t("layers", "t0"), 0.58], [wond, 0.72], [t("layers", "t1") - 0.4, 0.68],
      [city0 + 0.8, 0], [t("city", "t1") - 0.4, 0], [hit("corridors") + 0.5, 0.75], [t("end", "t0"), 1.0], [end, 1.0]],
    drone: [[0, 0.32], [hit("tatry"), 0.7], [lens0, 0.85], [city0 + 0.5, 0.5], [t("end", "t0"), 1], [end, 1]],
  };
  return { chords, timp, risers, bells, horn, levels, end, lastEnd, fadeFrom: end - 2.4 };
}

function rc(a, b, n = 64) {
  const c = new Float32Array(n);
  for (let i = 0; i < n; i++) c[i] = a + (b - a) * (0.5 - 0.5 * Math.cos((Math.PI * i) / (n - 1)));
  return c;
}
function sustainEnv(param, t0, t1, att, rel, peak) {
  att = Math.max(0.005, Math.min(att, t1 - t0));
  param.value = 0;
  param.setValueCurveAtTime(rc(0, peak), t0, att);
  param.setValueCurveAtTime(rc(peak, 0), Math.max(t1, t0 + att + 1e-3), rel);
}
function strikeEnv(param, t0, att, tau, len, peak) {
  const n = Math.max(32, Math.round(len * 1000));
  const c = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const x = (i / (n - 1)) * len;
    const a = x < att ? 0.5 - 0.5 * Math.cos((Math.PI * x) / att) : 1;
    const tail = i > 0.85 * n ? 0.5 + 0.5 * Math.cos((Math.PI * (i - 0.85 * n)) / (0.15 * n)) : 1;
    c[i] = peak * a * Math.exp(-Math.max(0, x - att) / tau) * tail;
  }
  c[n - 1] = 0;
  param.value = 0;
  param.setValueCurveAtTime(c, t0, len);
}

function makeIR(ctx, rnd, seconds = 3.2) {
  const n = Math.round(seconds * SR);
  const ir = ctx.createBuffer(2, n, SR);
  const pre = Math.round(0.014 * SR);
  for (let ch = 0; ch < 2; ch++) {
    const d = ir.getChannelData(ch);
    let y = 0, e = 0;
    for (let i = pre; i < n; i++) {
      const tt = (i - pre) / SR;
      const x = (rnd() * 2 - 1) * Math.exp(-tt / 0.45);
      const k = 0.85 - 0.62 * Math.min(1, tt / 2.2);
      y += k * (x - y);
      d[i] = y;
    }
    for (let r = 0; r < 9; r++) {
      const at = pre + Math.round((0.006 + rnd() * 0.07) * SR);
      d[at] += (rnd() < 0.5 ? -1 : 1) * (0.25 + 0.3 * rnd()) * (1 - r / 12);
    }
    const f0 = Math.round(n * 0.7);
    for (let i = f0; i < n; i++) d[i] *= 0.5 + 0.5 * Math.cos((Math.PI * (i - f0)) / (n - f0));
    for (let i = 0; i < n; i++) e += d[i] * d[i];
    let m = 0;
    for (let i = 0; i < n; i++) m += d[i];
    m /= n;
    const s = 1 / Math.sqrt(e);
    for (let i = 0; i < n; i++) d[i] = (d[i] - m) * s;
  }
  return ir;
}

class Synth {
  constructor(ctx, rnd) {
    this.ctx = ctx;
    this.rnd = rnd;
    const hp = ctx.createBiquadFilter();
    hp.type = "highpass"; hp.frequency.value = 38; hp.Q.value = 0.6;
    const air = ctx.createBiquadFilter();
    air.type = "highshelf"; air.frequency.value = 3000; air.gain.value = 2;
    this.master = ctx.createGain();
    air.connect(hp).connect(this.master).connect(ctx.destination);
    this.mix = ctx.createGain();
    this.mix.connect(air);
    this.verb = ctx.createConvolver();
    this.verb.normalize = false;
    this.verb.buffer = makeIR(ctx, rnd);
    const wet = ctx.createGain();
    wet.gain.value = 0.5;
    const verbIn = ctx.createBiquadFilter();
    verbIn.type = "highpass"; verbIn.frequency.value = 160; verbIn.Q.value = 0.5;
    verbIn.connect(this.verb).connect(wet).connect(air);
    this.verbIn = verbIn;
    const nb = ctx.createBuffer(1, SR * 2, SR);
    const nd = nb.getChannelData(0);
    for (let i = 0; i < nd.length; i++) nd[i] = rnd() * 2 - 1;
    this.noise = nb;
    this.count = 0;
  }
  bus(points, send, dry = 1) {
    const g = this.ctx.createGain();
    g.gain.setValueAtTime(points[0][1], 0);
    for (const [t, v] of points.slice(1)) g.gain.linearRampToValueAtTime(v, t);
    const d = this.ctx.createGain();
    d.gain.value = dry;
    g.connect(d).connect(this.mix);
    const s = this.ctx.createGain();
    s.gain.value = send;
    g.connect(s).connect(this.verbIn);
    return g;
  }
  osc(type, f, t0, t1, detune = 0) {
    const o = this.ctx.createOscillator();
    o.type = type;
    o.frequency.value = f;
    o.detune.value = detune;
    o.start(t0);
    o.stop(t1);
    this.count++;
    return o;
  }
  vibrato(t0, t1, delay, cents, rate) {
    const l = this.osc("sine", rate, t0, t1);
    const g = this.ctx.createGain();
    g.gain.setValueAtTime(0, t0);
    g.gain.setValueAtTime(0, t0 + delay);
    g.gain.linearRampToValueAtTime(cents, t0 + delay + 0.8);
    l.connect(g);
    return g;
  }
  strings(dest, m, t0, t1, { vel = 1, att = 0.8, rel = 1.3, bright = 1, pan = 0, spread = 1, vib = 4 } = {}) {
    const f = mtof(m), end = t1 + rel + 0.05;
    const out = this.ctx.createGain();
    sustainEnv(out.gain, t0, t1, att, rel, vel * 0.045);
    const lp1 = this.ctx.createBiquadFilter(), lp2 = this.ctx.createBiquadFilter();
    lp1.type = lp2.type = "lowpass";
    const fc = Math.min(7000, (600 + 2.4 * f) * bright);
    lp1.frequency.value = fc; lp1.Q.value = 0.5;
    lp2.frequency.value = fc * 1.5; lp2.Q.value = 0.4;
    lp1.connect(lp2).connect(out).connect(dest);
    [-7, -3, 0, 4, 8].forEach((dt, i) => {
      const o = this.osc("sawtooth", f, t0, end, (dt + (this.rnd() - 0.5) * 3) * spread);
      const rate = 4.5 + this.rnd() * 1.5;
      this.vibrato(Math.max(0, t0 - this.rnd() / rate), end, 0.4, vib * (0.6 + 0.5 * this.rnd()), rate).connect(o.detune);
      const g = this.ctx.createGain();
      g.gain.value = 0.7 + 0.3 * this.rnd();
      const p = this.ctx.createStereoPanner();
      p.pan.value = Math.max(-1, Math.min(1, pan + (i - 2) * 0.2));
      o.connect(g).connect(p).connect(lp1);
    });
  }
  brass(dest, m, t0, t1, { vel = 1, att = 0.9, rel = 1.1, pan = 0, bright = 1 } = {}) {
    const f = mtof(m), end = t1 + rel + 0.05;
    const out = this.ctx.createGain();
    sustainEnv(out.gain, t0, t1, att, rel, vel * 0.05);
    const lp = this.ctx.createBiquadFilter();
    lp.type = "lowpass"; lp.Q.value = 0.7;
    const top = Math.min(5000, (500 + 2.2 * f) * bright);
    lp.frequency.setValueAtTime(220, 0);
    lp.frequency.setValueAtTime(220, t0);
    lp.frequency.exponentialRampToValueAtTime(top, t0 + Math.max(0.1, att));
    lp.frequency.setTargetAtTime(top * 0.75, t0 + Math.max(0.1, att), 0.6);
    const p = this.ctx.createStereoPanner();
    p.pan.value = pan;
    lp.connect(out).connect(p).connect(dest);
    const vib = this.vibrato(t0, end, 0.5, 5, 5.1);
    for (const [type, k, dt, g] of [["sawtooth", 1, -5, 1], ["sawtooth", 1, 6, 1], ["square", 1, 0, 0.3]]) {
      const o = this.osc(type, f * k, t0, end, dt);
      vib.connect(o.detune);
      const og = this.ctx.createGain();
      og.gain.value = g;
      o.connect(og).connect(lp);
    }
  }
  bass(dest, m, t0, t1, { vel = 1, att = 0.7, rel = 1.2 } = {}) {
    this.strings(dest, m, t0, t1, { vel: vel * 1.05, att, rel, bright: 0.6, pan: 0, spread: 0.3, vib: 2.5 });
    const f = mtof(m), end = t1 + rel + 0.05;
    const g = this.ctx.createGain();
    sustainEnv(g.gain, t0, t1, att, rel, vel * 0.035);
    this.osc("sine", f, t0, end).connect(g).connect(dest);
  }
  timp(dest, m, t, vel) {
    const f = mtof(m);
    const ratios = [1, 1.5, 1.98, 2.44, 2.9], amps = [1, 0.5, 0.3, 0.16, 0.08];
    ratios.forEach((r, i) => {
      const tau = (0.85 / r ** 0.8) * (0.6 + 0.6 * vel);
      const len = Math.min(5, tau * 7);
      const o = this.osc("sine", f * r, t, t + len + 0.02);
      o.frequency.setValueAtTime(f * r * 1.018, t);
      o.frequency.exponentialRampToValueAtTime(f * r, t + 0.08);
      const g = this.ctx.createGain();
      strikeEnv(g.gain, t, 0.004, tau, len, vel * 0.27 * amps[i]);
      o.connect(g).connect(dest);
    });
    if (vel > 0.6) {
      const len = 2.4;
      const o = this.osc("sine", f / 2, t, t + len + 0.02);
      o.frequency.setValueAtTime(f * 0.505, t);
      o.frequency.exponentialRampToValueAtTime(f / 2, t + 0.08);
      const g = this.ctx.createGain();
      strikeEnv(g.gain, t, 0.008, 0.45, len, vel * 0.19);
      o.connect(g).connect(dest);
    }
    const n = this.ctx.createBufferSource();
    n.buffer = this.noise;
    const bp = this.ctx.createBiquadFilter();
    bp.type = "bandpass"; bp.frequency.value = 220 + 160 * vel; bp.Q.value = 0.9;
    const g = this.ctx.createGain();
    strikeEnv(g.gain, t, 0.002, 0.035, 0.3, vel * 0.22);
    n.connect(bp).connect(g).connect(dest);
    n.start(t, this.rnd());
    n.stop(t + 0.32);
    const n2 = this.ctx.createBufferSource();
    n2.buffer = this.noise;
    const bp2 = this.ctx.createBiquadFilter();
    bp2.type = "bandpass"; bp2.frequency.value = 2000; bp2.Q.value = 0.8;
    const g2 = this.ctx.createGain();
    strikeEnv(g2.gain, t, 0.001, 0.008, 0.06, vel * 0.08);
    n2.connect(bp2).connect(g2).connect(dest);
    n2.start(t, this.rnd());
    n2.stop(t + 0.08);
  }
  bell(dest, m, t, vel, decay = 1) {
    const f = mtof(m);
    const p = this.ctx.createStereoPanner();
    p.pan.value = (this.rnd() - 0.5) * 0.7;
    p.connect(dest);
    const parts = [[1, 1, 2.4], [1.0009, 0.5, 2.4], [2.0, 0.28, 1.4], [2.76, 0.32, 0.95], [4.07, 0.14, 0.55], [5.43, 0.07, 0.35]];
    for (const [r, a, tau0] of parts) {
      if (f * r > 14000) continue;
      const tau = tau0 * decay;
      const len = Math.min(6, tau * 6);
      const o = this.osc("sine", f * r, t, t + len + 0.02);
      const g = this.ctx.createGain();
      strikeEnv(g.gain, t, 0.003, tau, len, vel * 0.075 * a);
      o.connect(g).connect(p);
    }
  }
  riser(dest, t, len, vel = 1) {
    const t0 = Math.max(0, t - len);
    const n = this.ctx.createBufferSource();
    n.buffer = this.noise;
    n.loop = true;
    const bp = this.ctx.createBiquadFilter();
    bp.type = "bandpass"; bp.Q.value = 1.1;
    bp.frequency.setValueAtTime(350, t0);
    bp.frequency.exponentialRampToValueAtTime(2600, t);
    const g = this.ctx.createGain();
    const N = 128, c = new Float32Array(N), dur = t + 0.06 - t0;
    for (let i = 0; i < N; i++) {
      const x = (i / (N - 1)) * dur;
      c[i] = x <= t - t0 ? ((x / (t - t0)) ** 2.5) * 0.05 * vel : 0.05 * vel * (0.5 + 0.5 * Math.cos((Math.PI * (x - (t - t0))) / 0.06));
    }
    c[N - 1] = 0;
    g.gain.value = 0;
    g.gain.setValueCurveAtTime(c, t0, dur);
    const pn = this.ctx.createStereoPanner();
    pn.pan.value = 0;
    n.connect(bp).connect(g).connect(pn).connect(dest);
    n.start(t0);
    n.stop(t + 0.1);
  }
  drone(dest, fadeFrom, end, duck) {
    const lp = this.ctx.createBiquadFilter();
    lp.type = "lowpass"; lp.frequency.value = 420; lp.Q.value = 0.3;
    const g = this.ctx.createGain();
    sustainEnv(g.gain, 0, fadeFrom, 0.3, end - fadeFrom - 0.05, 0.045);
    const breathe = this.osc("sine", 0.11, 0, end);
    const bg = this.ctx.createGain(), bm = this.ctx.createGain();
    bg.gain.value = 0.2;
    breathe.connect(bg).connect(bm.gain);
    const dk = this.ctx.createGain();
    dk.gain.setValueAtTime(duck[0][1], 0);
    for (let i = 1; i < duck.length; i++) {
      const [t, v] = duck[i];
      dk.gain.setValueAtTime(duck[i - 1][1], Math.max(duck[i - 1][0], t - 0.6));
      dk.gain.linearRampToValueAtTime(v, t);
    }
    lp.connect(bm).connect(dk).connect(g).connect(dest);
    for (const [m, a, dt] of [[45, 1, 0], [57, 0.35, -3]]) {
      const o = this.osc("triangle", mtof(m), 0, end, dt);
      const og = this.ctx.createGain();
      og.gain.value = a;
      o.connect(og).connect(lp);
    }
  }
}

export async function buildScore(sb, opts = {}) {
  const P = plan(sb);
  const len = Math.round(SR * P.end);
  const ctx = new OfflineAudioContext(2, len, SR);
  const rnd = prng(20261125);
  const S = new Synth(ctx, rnd);
  const strings = S.bus(P.levels.strings, 0.55);
  const brass = S.bus(P.levels.brass, 0.5);
  const low = S.bus(P.levels.strings.map(([t, v]) => [t, 0.08 + 0.72 * v]), 0.25);
  const drone = S.bus(P.levels.drone, 0.15);
  const perc = S.bus([[0, 1]], 0.35);
  const chimes = S.bus([[0, 1]], 0.7, 0.9);
  const lead = S.bus([[0, 1]], 0.5);
  for (const [name, b] of Object.entries({ strings, brass, low, drone, perc, chimes, lead })) {
    if (opts.mute?.includes(name)) { b.gain.cancelScheduledValues(0); b.gain.value = 0; }
  }

  const duck = [];
  for (const c of P.chords) {
    const v = PEDAL[c.name];
    if (!duck.length || duck[duck.length - 1][1] !== v) duck.push([c.t, v]);
  }
  S.drone(drone, P.lastEnd, P.end, duck);

  const LEAD = 0.1, XREL = 0.3;
  const nChords = P.chords.length;
  const segs = (fn) => {
    const runs = [], open = [];
    P.chords.forEach((c, k) => {
      const notes = fn(c);
      const nv = Math.max(notes.length, open.length);
      for (let v = 0; v < nv; v++) {
        const m = notes[v] ?? null, cur = open[v];
        if (cur && cur.m === m) continue;
        if (cur) { cur.t1 = c.t - 0.02; cur.rel = m === null ? 0.6 : XREL; open[v] = null; }
        if (m === null) continue;
        const r = { m, t0: Math.max(0, c.t - (k === 0 ? 0 : LEAD)), t1: P.lastEnd, k, enter: !cur, rel: 1.3 };
        (runs[v] ??= []).push(r);
        open[v] = r;
      }
    });
    return runs;
  };
  const upVoices = (c) => (c.up === true ? [2, 3] : Array.isArray(c.up) ? c.up : []);
  const pans = [-0.7, -0.25, 0.25, 0.7];
  const attOf = (r, slow) => (r.k === 0 ? 0.9 : r.k === nChords - 1 ? 0.5 : r.enter ? slow : 0.45);
  segs((c) => c.pad).forEach((runs, v) => {
    for (const r of runs) S.strings(strings, r.m, r.t0, r.t1, { vel: 0.85, att: attOf(r, 0.75), rel: r.rel, pan: pans[v] });
  });
  segs((c) => c.pad.map((m, v) => (upVoices(c).includes(v) ? m + 12 : null))).forEach((runs, v) => {
    for (const r of runs) S.strings(strings, r.m, r.t0, r.t1, { vel: 0.45, att: attOf(r, 0.9) + 0.1, rel: r.rel, bright: 1.05, pan: -pans[v] });
  });
  segs((c) => c.pad.map((m) => (isRootOrFifth(c, m) ? m : null))).forEach((runs, v) => {
    for (const r of runs) S.brass(brass, r.m, r.t0, r.t1, { vel: 0.8, att: r.k === nChords - 1 ? 0.6 : r.enter ? 0.9 : 0.5, rel: r.rel, pan: pans[v] * 0.6 });
  });
  segs((c) => [c.bass])[0].forEach((r) => S.bass(low, r.m, r.t0, r.t1, { vel: 0.9, att: r.k === 0 ? 0.5 : 0.45, rel: r.rel }));

  for (const [t, m, v] of P.timp) S.timp(perc, m, t, v);
  for (const [t, l, v] of P.risers) S.riser(perc, t, l, v);
  for (const [t, m, v, d] of P.bells) S.bell(chimes, m, t, v, d);
  for (const [t, m, l, v] of P.horn) {
    const t1 = Math.min(t + l, P.lastEnd);
    S.brass(lead, m, t, t1, { vel: v * 2.1, att: 0.09, rel: t1 >= P.lastEnd ? 1.0 : 0.25, pan: 0.1, bright: 1.35 });
  }

  const fadeLen = P.end - 0.02 - P.fadeFrom;
  S.master.gain.setValueAtTime(1, 0);
  S.master.gain.setValueCurveAtTime(rc(1, 0, 256), P.fadeFrom, fadeLen);

  const t0 = performance.now();
  const buffer = await ctx.startRendering();
  const renderMs = Math.round(performance.now() - t0);
  const stats = opts.master === false ? {} : master(buffer);
  return { buffer, stats: { ...stats, renderMs, nodes: S.count, chords: P.chords.map((c) => +c.t.toFixed(2)), hits: P.timp.map((h) => +h[0].toFixed(3)), bells: P.bells.map((b) => +b[0].toFixed(3)) } };
}

function kWeight(x) {
  const y = new Float32Array(x.length);
  const st = [
    [1.53512485958697, -2.69169618940638, 1.19839281085285, -1.69065929318241, 0.73248077421585],
    [1, -2, 1, -1.99004745483398, 0.99007225036621],
  ];
  let src = x;
  for (const [b0, b1, b2, a1, a2] of st) {
    let x1 = 0, x2 = 0, y1 = 0, y2 = 0;
    for (let i = 0; i < src.length; i++) {
      const v = src[i];
      const o = b0 * v + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2;
      x2 = x1; x1 = v; y2 = y1; y1 = o;
      y[i] = o;
    }
    src = y;
  }
  return y;
}

function truePeak(x) {
  const taps = 12, R = 4;
  const k = [];
  for (let p = 1; p < R; p++) {
    const ph = [];
    for (let j = -taps + 1; j <= taps; j++) {
      const d = j - p / R;
      const w = 0.5 + 0.5 * Math.cos((Math.PI * d) / taps);
      ph.push((Math.sin(Math.PI * d) / (Math.PI * d)) * w);
    }
    k.push(ph);
  }
  let pk = 0;
  for (let i = 0; i < x.length; i++) {
    pk = Math.max(pk, Math.abs(x[i]));
    if (Math.max(Math.abs(x[i]), Math.abs(x[i + 1] || 0)) < pk * 0.5) continue;
    for (const ph of k) {
      let s = 0;
      for (let j = 0; j < ph.length; j++) {
        const idx = i + j - taps + 1;
        if (idx >= 0 && idx < x.length) s += ph[j] * x[idx];
      }
      if (Math.abs(s) > pk) pk = Math.abs(s);
    }
  }
  return pk;
}

export function loudness(chs, sr = SR, withTruePeak = true) {
  const kw = chs.map(kWeight);
  const blk = Math.round(0.4 * sr), hop = Math.round(0.1 * sr);
  const L = [];
  for (let s = 0; s + blk <= kw[0].length; s += hop) {
    let z = 0;
    for (const c of kw) {
      let e = 0;
      for (let i = s; i < s + blk; i++) e += c[i] * c[i];
      z += e / blk;
    }
    L.push(z);
  }
  const lk = (z) => -0.691 + 10 * Math.log10(z);
  const abs = L.filter((z) => lk(z) > -70);
  const mean = (a) => a.reduce((s, v) => s + v, 0) / a.length;
  const rel = lk(mean(abs)) - 10;
  const gated = abs.filter((z) => lk(z) > rel);
  let sp = 0;
  for (const c of chs) for (let i = 0; i < c.length; i++) sp = Math.max(sp, Math.abs(c[i]));
  return { lufs: gated.length ? lk(mean(gated)) : -Infinity, samplePeak: 20 * Math.log10(sp), truePeak: withTruePeak ? 20 * Math.log10(Math.max(...chs.map(truePeak))) : null };
}

function master(buffer) {
  const out = [buffer.getChannelData(0), buffer.getChannelData(1)];
  for (const c of out) {
    let m = 0;
    for (let i = 0; i < c.length; i++) m += c[i];
    m /= c.length;
    if (Math.abs(m) > 1e-6) for (let i = 0; i < c.length; i++) c[i] -= m;
  }
  const src = out.map((c) => c.slice());
  const before = loudness(src, SR, false);
  let gainDb = TARGET_LUFS - before.lufs, ceiling = dbToGain(CEILING_DB - 0.25), maxGR = 0, after;
  for (let pass = 0; pass < 5; pass++) {
    const g = dbToGain(gainDb);
    for (let k = 0; k < 2; k++) for (let i = 0; i < src[k].length; i++) out[k][i] = src[k][i] * g;
    maxGR = limit(out, ceiling);
    after = loudness(out);
    const off = TARGET_LUFS - after.lufs;
    if (after.truePeak > CEILING_DB) ceiling *= dbToGain(CEILING_DB - after.truePeak - 0.05);
    else if (Math.abs(off) < 0.05) break;
    gainDb += off;
  }
  const masterOk = Math.abs(after.lufs - TARGET_LUFS) <= 0.3 && after.truePeak <= CEILING_DB + 0.01;
  if (!masterOk) console.warn(`score: mastering missed its targets (${after.lufs.toFixed(2)} LUFS, ${after.truePeak.toFixed(2)} dBTP)`);
  return { masterOk, inputLufs: +before.lufs.toFixed(2), gainDb: +gainDb.toFixed(2), limiterMaxGrDb: +maxGR.toFixed(2), lufs: +after.lufs.toFixed(2), truePeakDb: +after.truePeak.toFixed(2), samplePeakDb: +after.samplePeak.toFixed(2) };
}

function limit(chs, ceiling) {
  const n = chs[0].length, W = Math.round(0.003 * SR);
  const need = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const p = Math.max(Math.abs(chs[0][i]), Math.abs(chs[1][i]));
    need[i] = p > ceiling ? ceiling / p : 1;
  }
  const g1 = new Float32Array(n);
  const dq = [];
  for (let i = n - 1; i >= 0; i--) {
    while (dq.length && need[dq[dq.length - 1]] >= need[i]) dq.pop();
    dq.push(i);
    while (dq[0] > i + W) dq.shift();
    g1[i] = need[dq[0]];
  }
  const rel = 1 - Math.exp(-1 / (0.12 * SR));
  let sum = W, g = 1, maxGR = 0;
  for (let i = 0; i < n; i++) {
    sum += g1[i] - (i >= W ? g1[i - W] : 1);
    const g2 = Math.min(1, sum / W);
    g = g2 < g ? g2 : g + (g2 - g) * rel;
    if (g < 1) {
      chs[0][i] *= g;
      chs[1][i] *= g;
      maxGR = Math.max(maxGR, -20 * Math.log10(g));
    }
  }
  return maxGR;
}

export function toWav(buffer) {
  const nch = buffer.numberOfChannels, n = buffer.length, bps = 3;
  const data = new Uint8Array(44 + n * nch * bps);
  const dv = new DataView(data.buffer);
  const str = (o, s) => [...s].forEach((c, i) => (data[o + i] = c.charCodeAt(0)));
  str(0, "RIFF"); dv.setUint32(4, 36 + n * nch * bps, true); str(8, "WAVE");
  str(12, "fmt "); dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, nch, true);
  dv.setUint32(24, buffer.sampleRate, true); dv.setUint32(28, buffer.sampleRate * nch * bps, true);
  dv.setUint16(32, nch * bps, true); dv.setUint16(34, 24, true);
  str(36, "data"); dv.setUint32(40, n * nch * bps, true);
  const chs = [...Array(nch)].map((_, c) => buffer.getChannelData(c));
  let p = 44;
  for (let i = 0; i < n; i++) {
    for (let c = 0; c < nch; c++) {
      const v = Math.max(-8388608, Math.min(8388607, Math.round(chs[c][i] * 8388607)));
      data[p++] = v & 255; data[p++] = (v >> 8) & 255; data[p++] = (v >> 16) & 255;
    }
  }
  return new Blob([data], { type: "audio/wav" });
}
