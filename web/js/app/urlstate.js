export function parseHash(hash) {
  const p = new URLSearchParams(String(hash || "").replace(/^#/, ""));
  const out = { lens: p.get("lens") || null, city: p.get("city") || null, state: p.get("state") || null, card: p.get("card") || null, src: p.get("src") || null, almanac: p.get("almanac") || null, at: null };
  const at = (p.get("at") || "").split(",").map(Number);
  if (at.length === 3 && at.every(Number.isFinite)) out.at = at;
  return out;
}

export function formatHash(o) {
  const parts = [];
  if (o.lens) parts.push(`lens=${encodeURIComponent(o.lens)}`);
  if (o.city) parts.push(`city=${encodeURIComponent(o.city)}`);
  if (o.state) parts.push(`state=${encodeURIComponent(o.state)}`);
  if (o.card) parts.push(`card=${encodeURIComponent(o.card)}`);
  if (o.at) parts.push(`at=${Math.round(o.at[0])},${Math.round(o.at[1])},${(+o.at[2]).toFixed(2).replace(/\.?0+$/, "") || "0"}`);
  return parts.length ? "#" + parts.join("&") : "";
}
