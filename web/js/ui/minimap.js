import { MAP } from "../palette.js";
import { neighboursFor } from "../render/neighbours.js";

export class Minimap {
  constructor(canvas, world, camera, onJump) {
    this.canvas = canvas;
    this.w = world;
    this.cam = camera;
    const W = 230;
    this.k = W / world.raw.width;
    this.cssW = W;
    this.cssH = Math.round(world.raw.height * this.k);
    const dpr = window.devicePixelRatio || 1;
    canvas.width = this.cssW * dpr;
    canvas.height = this.cssH * dpr;
    canvas.style.width = this.cssW + "px";
    canvas.style.height = this.cssH + "px";
    this.dpr = dpr;
    this.base = document.createElement("canvas");
    this.base.width = canvas.width;
    this.base.height = canvas.height;

    let dragging = false;
    const jump = (e) => {
      const r = canvas.getBoundingClientRect();
      onJump((e.clientX - r.left) / this.k, (e.clientY - r.top) / this.k);
    };
    canvas.addEventListener("pointerdown", (e) => { dragging = true; canvas.setPointerCapture(e.pointerId); jump(e); });
    canvas.addEventListener("pointermove", (e) => dragging && jump(e));
    canvas.addEventListener("pointerup", () => (dragging = false));
  }

  rebuild() {
    const g = this.w.grid, owner = this.w.raw.owner;
    const ctx = this.base.getContext("2d");
    const k = this.k * this.dpr;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = MAP.sea;
    ctx.fillRect(0, 0, this.base.width, this.base.height);
    const N = neighboursFor(this.w);
    ctx.fillStyle = MAP.fog;
    ctx.save();
    ctx.scale(k, k);
    if (N.data) {
      for (const p of N.fills) ctx.fill(p, "evenodd");
      ctx.fillStyle = MAP.sea;
      ctx.fill(N.lakes, "evenodd");
    } else ctx.fill(N.foreignHexes);
    ctx.restore();
    const cw = g.W * k + 1, ch = g.H * k + 1;
    const lakes = new Set(N.lakeCells);
    for (let i = 0; i < g.size; i++) {
      if (owner[i] < 0 && !lakes.has(i)) continue;
      ctx.fillStyle = this.w.colors[i];
      ctx.fillRect((g.cx(i) - g.W / 2) * k, (g.cy(i) - g.H / 2) * k, cw, ch);
    }
    this.sig = "";
    this.built = true;
    this.draw();
  }

  backdrop(ctx, cam) {
    if (!this.built) return false;
    const [x, y] = cam.toScreen(0, 0);
    const k = cam.scale / (this.k * this.dpr);
    ctx.drawImage(this.base, x, y, this.base.width * k, this.base.height * k);
    return true;
  }

  draw() {
    const v = this.cam.view();
    const sig = `${v.x0},${v.y0},${v.x1},${v.y1}`;
    if (sig === this.sig) return;
    this.sig = sig;
    const ctx = this.canvas.getContext("2d");
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.drawImage(this.base, 0, 0);
    const k = this.k * this.dpr;
    for (const [color, width] of [[MAP.viewHalo, 3.5], [MAP.view, 1.5]]) {
      ctx.strokeStyle = color;
      ctx.lineWidth = width * this.dpr;
      ctx.strokeRect(v.x0 * k, v.y0 * k, (v.x1 - v.x0) * k, (v.y1 - v.y0) * k);
    }
  }
}
