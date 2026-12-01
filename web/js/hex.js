export const SQRT3 = Math.sqrt(3);

const NEIGHBOURS = [
  [[1, 0], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1]],
  [[1, 0], [1, 1], [0, 1], [-1, 0], [0, -1], [1, -1]],
];

const round3 = (v) => Math.round(v * 1000) / 1000;

export function hexCellsPathData(grid, cells, grow = 1) {
  const K = grid.corners.map(([x, y]) => [x * grow, y * grow]);
  let d = "";
  for (const i of cells) {
    const x = grid.cx(i), y = grid.cy(i);
    d += `M${round3(x + K[0][0])} ${round3(y + K[0][1])}`;
    for (let k = 1; k < 6; k++) d += `L${round3(x + K[k][0])} ${round3(y + K[k][1])}`;
    d += "Z";
  }
  return d;
}

export function makeGrid({ radius: R, cols, rows }) {
  const W = SQRT3 * R;
  const H = 1.5 * R;
  const corners = [];
  for (let k = 0; k < 6; k++) {
    const a = ((60 * k - 30) * Math.PI) / 180;
    corners.push([R * Math.cos(a), R * Math.sin(a)]);
  }
  return {
    R, W, H, cols, rows, size: cols * rows, corners,
    cx(i) { const r = (i / cols) | 0; return W * ((i % cols) + 0.5 * (r & 1)); },
    cy(i) { return H * ((i / cols) | 0); },
    neighbour(i, d) {
      const c = i % cols, r = (i / cols) | 0;
      const [dc, dr] = NEIGHBOURS[r & 1][d];
      const nc = c + dc, nr = r + dr;
      return nc < 0 || nr < 0 || nc >= cols || nr >= rows ? -1 : nr * cols + nc;
    },
    cellAt(x, y) {
      const q = ((SQRT3 / 3) * x - y / 3) / R;
      const r = ((2 / 3) * y) / R;
      let rx = Math.round(q), rz = Math.round(r);
      const ry = Math.round(-q - r);
      const dx = Math.abs(rx - q), dy = Math.abs(ry - (-q - r)), dz = Math.abs(rz - r);
      if (dx > dy && dx > dz) rx = -ry - rz;
      else if (dy <= dz) rz = -rx - ry;
      const row = rz, col = rx + ((row - (row & 1)) >> 1);
      return col < 0 || row < 0 || col >= cols || row >= rows ? -1 : row * cols + col;
    },
    range(x0, y0, x1, y1) {
      return {
        r0: Math.max(0, Math.floor(y0 / H) - 1), r1: Math.min(rows - 1, Math.ceil(y1 / H) + 1),
        c0: Math.max(0, Math.floor(x0 / W) - 1), c1: Math.min(cols - 1, Math.ceil(x1 / W) + 1),
      };
    },
  };
}

export function hash01(i, salt = 0) {
  let h = (i * 374761393 + salt * 668265263) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}
