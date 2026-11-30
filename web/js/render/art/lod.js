export const LOD = Object.freeze({ FAR: "far", MID: "mid", NEAR: "near", CLOSE: "close" });
export const LOD_ORDER = [LOD.FAR, LOD.MID, LOD.NEAR, LOD.CLOSE];
export const LOD_MIN_RPX = { far: 0, mid: 10, near: 22, close: 44 };

export function lodFor(Rpx) {
  return Rpx < 10 ? LOD.FAR : Rpx < 22 ? LOD.MID : Rpx < 44 ? LOD.NEAR : LOD.CLOSE;
}

export const atLeast = (lod, min) => LOD_ORDER.indexOf(lod) >= LOD_ORDER.indexOf(min);

export function hexAt(ctx, x, y, R, f = 1) {
  for (let k = 0; k < 6; k++) {
    const a = ((60 * k - 30) * Math.PI) / 180;
    const px = x + R * f * Math.cos(a), py = y + R * f * Math.sin(a);
    k ? ctx.lineTo(px, py) : ctx.moveTo(px, py);
  }
  ctx.closePath();
}
