import { drawBanners } from "../../render/banners.js";

export function createBannerFocus(app) {
  let model = null;
  let saved = null;
  const probe = document.createElement("canvas");
  probe.width = probe.height = 1;
  const pctx = probe.getContext("2d");

  function set(m) {
    const st = app.state;
    model = m || null;
    if (!m) {
      if (saved) {
        if (st.cities === saved.narrowed) st.cities = saved.cities;
        st.bannerFocus = saved.focus;
      }
      saved = null;
      return;
    }
    if (!saved) saved = { cities: st.cities, focus: st.bannerFocus ?? null, narrowed: null };
    const g = app.w.grid;
    const b = m.bbox;
    const inside = (c) => c.cell != null && (m.mask.has(c.cell)
      || (b && g.cx(c.cell) >= b.x0 && g.cx(c.cell) <= b.x1 && g.cy(c.cell) >= b.y0 && g.cy(c.cell) <= b.y1));
    saved.narrowed = saved.cities.filter((c) => c === m.city || !inside(c));
    st.cities = saved.narrowed;
    st.bannerFocus = m.city;
  }

  function focusRect(ctx, cam) {
    if (!model || model.city.cell == null) return null;
    const t = typeof ctx.getTransform === "function" ? ctx.getTransform() : null;
    const k = t && t.a > 0 ? t.a : 1;
    pctx.setTransform(k, 0, 0, k, 0, 0);
    const st = { cities: [], selectedCity: model.city, bannerFocus: model.city, hoverCell: -1, nation: app.data.nation, cityBadges: app.state.cityBadges };
    const h = drawBanners(pctx, cam, app.w, st, app.data.nation?.yields || [], app.data.nation)[0];
    return h ? { x: h.x, y: h.y, w: h.w, h: h.h } : null;
  }

  return { set, focusRect };
}
