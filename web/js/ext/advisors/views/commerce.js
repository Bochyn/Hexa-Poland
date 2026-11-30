import { esc, fin, el as mk, withAlpha } from "../core/util.js";
import { int, count3, compact, txt } from "../core/fmt.js";
import { barList, sizeLegend } from "../core/charts.js";

import { section, tiles, segmented, sourcesHtml } from "../core/view.js";

import { frameBox, focusPoint } from "../core/frame.js";
import { t, lang } from "../../../i18n.js";
import { dataText } from "../../../ui/tx.js";
import { RED, SLATE_DEEP, SLATE_LIGHT, SLATE_MID, WHITE, rgba } from "../../../palette.js";

export const FIELDS = ["population"];
export const SPARSE_FIELDS = ["port_t", "air_pax"];
const ROAD_COLOR = { motorway: RED, expressway: SLATE_DEEP, national: SLATE_LIGHT };
const roadClass = (road) => (/^A\d/.test(road || "") ? "motorway" : /^S\d/.test(road || "") ? "expressway" : "national");
const PORT_COLOR = SLATE_MID, AIR_COLOR = SLATE_LIGHT;

export async function mount(ctx) {
  const { app, el, link, data } = ctx;
  const [trade, infra] = await Promise.all([app.loadData("trade"), app.loadData("infrastructure")]);
  if (!trade && !infra) {
    el.innerHTML = `<p class="adv-empty pad">${esc(t("adv.com.no_data"))}</p>`;
    return {};
  }
  const grid = app.w.grid;
  const api = { hotRoute: null };
  const unit = trade ? dataText(trade, "unit_label") : "";

  const topRoute = trade?.corridors?.[0];
  const topPort = infra?.ports?.[0], topAir = [...(infra?.airports || [])].sort((a, b) => (b.passengers || 0) - (a.passengers || 0))[0];
  el.insertAdjacentHTML("beforeend", tiles([
    { label: t("adv.com.busiest_road"), value: topRoute ? count3(topRoute.value) : "–", sub: topRoute ? t("adv.com.road_sub", { road: topRoute.road, km: int(topRoute.length_km) }) : "" },
    { label: t("adv.com.busiest_port"), value: topPort ? `${compact(topPort.tons)} t` : "–", sub: topPort ? `${topPort.name} · ${topPort.year}` : "" },
    { label: t("adv.com.busiest_air"), value: topAir ? compact(topAir.passengers) : "–", sub: topAir ? `${topAir.name} · ${topAir.year}` : "" },
  ]) + (trade ? `<p class="adv-callout">${esc(t("adv.com.callout", { unit }))}</p>` : ""));

  let routes = [], routeCells = new Map(), overlayOff = null;
  const st = { cls: null, route: null };
  let routeBars = null;
  const rDetail = mk("div", "adv-detail");
  if (trade?.corridors?.length) {
    routes = trade.corridors.map((r) => {
      const pts = (r.path || []).filter((c) => c >= 0 && c < grid.size).map((c) => [grid.cx(c), grid.cy(c)]);
      return { ...r, key: r.id, label: r.road, cls: roadClass(r.road), pts, path2d: smoothPath(pts) };
    });
    routes.forEach((r) => { for (const c of r.path || []) { if (!routeCells.has(c)) routeCells.set(c, []); routeCells.get(c).push(r); } });
    for (const list of routeCells.values()) list.sort((a, b) => b.value - a.value);
    const vMax = Math.max(1, ...routes.map((r) => r.value_peak || r.value));

    const rBody = section(el, { title: t("adv.com.routes"), kicker: esc(`GDDKiA ${trade.year || ""}`), note: esc(txt(trade, "rule")) });
    const fRow = mk("div", "adv-row adv-filterbar");
    rBody.appendChild(fRow);
    fRow.addEventListener("click", (e) => { if (e.target.closest("[data-clear-cls]")) setClass(null); });
    segmented(rBody, {
      label: t("adv.com.road_class"), value: "all",
      options: [{ value: "all", label: t("adv.all") }, ...(infra?.road_classes || []).map((c) => ({ value: c.id, label: dataText(c, "name") }))],
      onChange: (v) => setClass(v === "all" ? null : v),
    });
    const rHost = mk("div");
    rBody.appendChild(rHost);
    rBody.appendChild(rDetail);
    rBody.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(txt(trade, "path_note"))} ${esc(t("adv.com.line_note"))}</p>`);

    const visibleRoutes = () => routes.filter((r) => !st.cls || r.cls === st.cls);
    const routeHighlight = (r) => ({ cells: new Set(r.path), label: r.label });
    const drawRoutes = () => {
      const vis = visibleRoutes();
      rHost.innerHTML = "";
      routeBars = barList(rHost, {
        rank: !st.cls, ariaLabel: t("adv.com.routes"), max: Math.max(1, ...routes.map((r) => r.value)),
        rows: vis.map((r) => ({
          key: r.key, label: r.road, value: r.value, text: compact(r.value), color: ROAD_COLOR[r.cls],
          sub: t("adv.com.km", { km: int(r.length_km) }), full: `#${r.rank} ${r.road}`,
        })),
        selected: st.route?.key,
        onHover: (row) => {
          const r = row ? routes.find((x) => x.key === row.key) : null;
          setHotRoute(r);
          link.hover(r ? routeHighlight(r) : null);
        },
        onClick: (row) => selectRoute(routes.find((x) => x.key === row.key)),
      });
      fRow.innerHTML = st.cls ? `<span class="adv-fchip">${esc(t("adv.com.class_chip", { name: dataText((infra?.road_classes || []).find((c) => c.id === st.cls) || {}, "name") }))}<button type="button" data-clear-cls aria-label="${esc(t("adv.clear"))}">✕</button></span>` : "";
      if (!vis.length) rHost.innerHTML = `<p class="adv-empty">${esc(t("adv.com.no_routes", { n: routes.length }))}</p>`;
      redraw();
    };
    function setClass(c) { st.cls = c; drawRoutes(); }
    function selectRoute(r) {
      st.route = st.route === r ? null : r;
      routeBars?.setSelected(st.route?.key ?? null);
      drawRouteDetail();
      redraw();
      if (st.route) frameRoute(st.route);
    }
    function frameRoute(r) {
      if (!r.pts.length) return;
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (const [x, y] of r.pts) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
      const R = grid.R * 3;
      frameBox(app, { x0: x0 - R, y0: y0 - R, x1: x1 + R, y1: y1 + R }, { pad: 40, maxScale: 2.6 });
    }
    function drawRouteDetail() {
      const r = st.route;
      if (!r) { rDetail.innerHTML = ""; return; }
      rDetail.innerHTML = `<div class="adv-card-detail"><h4 class="adv-h4">#${esc(r.rank)} ${esc(r.road)}</h4>
        ${tiles([
          { label: t("adv.com.per_day"), value: count3(r.value), sub: t("adv.com.avg_sub") },
          { label: t("adv.com.peak"), value: count3(r.value_peak), sub: r.peak_section?.name || t("adv.com.peak_sub") },
          { label: t("adv.com.length"), value: t("adv.com.km", { km: int(r.length_km) }), sub: t("adv.com.of_road", { km: int(r.road_total_km) }) },
        ])}
        <button type="button" class="adv-mini" data-unpin>${esc(t("adv.close"))}</button></div>`;
      rDetail.querySelector("[data-unpin]").addEventListener("click", () => selectRoute(st.route));
    }
    if (trade.links?.length) rBody.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(t("adv.com.links", { n: int(trade.links.length), k: trade.links.length }))} ${esc(txt(trade, "links_note"))}</p>`);

    const overlay = {
      id: "adv-commerce-routes", z: 18, space: "world",
      draw(ctx2, cam) {
        const s = cam.scale;
        ctx2.save();
        ctx2.lineCap = "round";
        ctx2.lineJoin = "round";
        const vis = visibleRoutes();
        const hot = api.hotRoute || st.route;
        for (const r of vis) {
          if (r === hot) continue;
          const wpx = 1.6 + 4.5 * Math.sqrt(r.value / vMax);
          ctx2.strokeStyle = rgba(WHITE, 0.6);
          ctx2.lineWidth = (wpx + 2) / s;
          ctx2.stroke(r.path2d);
          ctx2.strokeStyle = withAlpha(ROAD_COLOR[r.cls] || "#999", 0.85);
          ctx2.lineWidth = wpx / s;
          ctx2.stroke(r.path2d);
        }
        if (hot) {
          const wpx = 2.5 + 5 * Math.sqrt(hot.value / vMax);
          ctx2.strokeStyle = rgba(WHITE, 0.92);
          ctx2.lineWidth = (wpx + 4) / s;
          ctx2.stroke(hot.path2d);
          ctx2.strokeStyle = RED;
          ctx2.lineWidth = wpx / s;
          ctx2.stroke(hot.path2d);
          for (const p of [hot.pts[0], hot.pts[hot.pts.length - 1]]) {
            if (!p) continue;
            ctx2.beginPath();
            ctx2.arc(p[0], p[1], 5 / s, 0, Math.PI * 2);
            ctx2.fillStyle = RED;
            ctx2.fill();
            ctx2.strokeStyle = rgba(WHITE, 0.92);
            ctx2.lineWidth = 1.5 / s;
            ctx2.stroke();
          }
        }
        ctx2.restore();
      },
    };
    overlayOff = app.registerOverlay(overlay);
    ctx.cleanup(() => overlayOff?.());
    api.setHotRoute = (r) => { if (api.hotRoute !== (r || null)) { api.hotRoute = r || null; redraw(); } };
    api.selectRoute = selectRoute;
    api.drawRoutes = drawRoutes;
    api.visibleRoutes = visibleRoutes;
    drawRoutes();
  }
  function redraw() { app.requestDraw(); }

  if (trade?.rail?.flows?.length) {
    const rail = trade.rail;
    const rBody = section(el, { title: t("adv.com.rail"), kicker: esc(`Eurostat ${rail.year}`), note: esc(txt(rail, "rule")) });
    const reg = new Map((rail.regions || []).map((r) => [r.id, r]));
    const flows = rail.flows.filter((f) => fin(f.value)).sort((a, b) => b.value - a.value).slice(0, 12);
    barList(rBody, {
      rank: true, ariaLabel: t("adv.com.rail"),
      rows: flows.map((f) => ({ key: `${f.a}-${f.b}`, label: `${reg.get(f.a)?.name || f.a} ⇄ ${reg.get(f.b)?.name || f.b}`, value: f.value, text: `${f.partial ? "≥ " : ""}${compact(f.value)} t`, color: "#a3acb8", f })),
      onHover: (r) => link.hover(r ? { cells: new Set([reg.get(r.f.a)?.cell, reg.get(r.f.b)?.cell].filter((c) => c != null)), label: r.label } : null),
    });
    rBody.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(txt(rail, "note"))}</p>`);
  }

  let portBars = null, airBars = null, portBubbles = null, airBubbles = null;
  const flyTo = (it) => { if (it) focusPoint(app, it.x, it.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, (app.cam.fitScale || 1) * 3.2))); };
  if (infra) {
    const rule = (k) => (lang() === "pl" ? infra.rules_pl?.[k] : null) ?? infra.rules?.[k] ?? "";
    const pBody = section(el, { title: t("adv.com.ports"), kicker: esc(t("adv.com.kicker_gus", { year: infra.ports?.[0]?.year || "" })), note: esc(rule("ports")) });
    const ports = (infra.ports || []).map((p) => ({ ...p, key: `p${p.id}` }));
    const portHover = (p) => { link.hover(p ? { cells: new Set([p.cell]), label: p.name } : null); portBubbles?.setHot(p ? p.key : null); };
    portBars = barList(pBody, {
      rank: true, ariaLabel: t("adv.com.ports"),
      rows: ports.map((p) => ({ key: p.key, label: p.name, sub: p.type === "coastal" ? t("adv.com.coastal") : t("adv.com.inland"), value: p.tons, text: `${compact(p.tons)} t`, color: PORT_COLOR })),
      onHover: (x) => portHover(x ? ports.find((p) => p.key === x.key) : null),
      onClick: (x) => flyTo(ports.find((p) => p.key === x.key)),
    });
    pBody.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(t("adv.com.ports_note", { n: ports.length }))}</p>`);

    const aBody = section(el, { title: t("adv.com.airports"), kicker: esc(t("adv.com.kicker_gus", { year: infra.airports?.[0]?.year || "" })), note: esc(rule("airports")) });
    const airports = (infra.airports || []).map((a) => ({ ...a, key: `a${a.id}` }));
    let aMode = "passengers";
    const aHost = mk("div");
    segmented(aBody, { label: t("adv.com.rank_by"), value: aMode, options: [{ value: "passengers", label: t("adv.com.pax") }, { value: "cargo_t", label: t("adv.com.cargo") }], onChange: (m) => { aMode = m; drawAir(); } });
    aBody.appendChild(aHost);
    const airHover = (a) => { link.hover(a ? { cells: new Set([a.cell]), label: a.name } : null); airBubbles?.setHot(a ? a.key : null); };
    function drawAir() {
      aHost.innerHTML = "";
      const list = airports.filter((a) => fin(a[aMode])).sort((a, b) => b[aMode] - a[aMode]).slice(0, 15);
      airBars = barList(aHost, {
        rank: true, ariaLabel: t("adv.com.airports"),
        rows: list.map((a) => ({ key: a.key, label: a.name, sub: a.city_name, value: a[aMode], text: aMode === "cargo_t" ? `${compact(a.cargo_t)} t` : compact(a.passengers), color: AIR_COLOR })),
        onHover: (r) => airHover(r ? airports.find((a) => a.key === r.key) : null),
        onClick: (r) => flyTo(airports.find((a) => a.key === r.key)),
      });
    }
    drawAir();

    const sizeBox = mk("div");
    const showRow = mk("div", "adv-row");
    el.insertBefore(showRow, pBody.parentElement);
    segmented(showRow, {
      label: t("adv.com.on_map"), value: "both",
      options: [{ value: "both", label: t("adv.com.both") }, { value: "ports", label: t("adv.com.ports") }, { value: "air", label: t("adv.com.airports") }, { value: "none", label: t("adv.com.routes_only") }],
      onChange: (v) => drawCircles(v),
    });
    showRow.appendChild(sizeBox);
    portBubbles = ctx.bubbles("ports", {
      rMax: 20, minR: 4, alpha: 0.5,
      tip: (b) => `<b>${esc(b.it.name)}</b><br>${esc(t("adv.com.port"))} · <b>${compact(b.it.tons)} t</b> (${esc(b.it.year)})`,
      onHover: (b) => portBars?.setHot(b ? b.key : null),
      onClick: (b) => { portBars?.setHot(b.key); flyTo(b.it); },
    });
    airBubbles = ctx.bubbles("airports", {
      rMax: 16, minR: 4, alpha: 0.5,
      tip: (b) => `<b>${esc(b.it.name)}</b><br>${esc(t("adv.com.airport"))} · <b>${compact(b.it.passengers)}</b> ${esc(t("adv.com.pax_short"))} (${esc(b.it.year)})`,
      onHover: (b) => airBars?.setHot(b ? b.key : null),
      onClick: (b) => { airBars?.setHot(b.key); flyTo(b.it); },
    });
    const drawCircles = (show) => {
      const pMax = Math.max(1, ...ports.map((p) => p.tons || 0)), aMax = Math.max(1, ...airports.map((a) => a.passengers || 0));
      portBubbles.set(show === "both" || show === "ports" ? ports.filter((p) => fin(p.tons)).map((p) => ({ key: p.key, x: p.x, y: p.y, value: p.tons, color: PORT_COLOR, it: p })) : [], { vMax: pMax });
      airBubbles.set(show === "both" || show === "air" ? airports.filter((a) => fin(a.passengers)).map((a) => ({ key: a.key, x: a.x, y: a.y, value: a.passengers, color: AIR_COLOR, it: a })) : [], { vMax: aMax });
      sizeBox.innerHTML = (show === "both" || show === "ports" ? sizeLegend([1e7, 5e7], (x) => 20 * Math.sqrt(x / pMax), (x) => `${compact(x)} t`, t("adv.com.legend_ports")) : "")
        + (show === "both" || show === "air" ? sizeLegend([1e6, 1e7], (x) => 16 * Math.sqrt(x / aMax), (x) => compact(x), t("adv.com.legend_air")) : "");
    };
    drawCircles("both");
  }

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["gddkia_gpr", "eurostat_rago", "pl_bdoo", "pl_gus_transport", "ourairports", "gisco_ports"], [
    t("adv.com.care1"), t("adv.com.care2"), t("adv.com.care3"),
  ]));

  return {
    onMapHover(h) {
      if (!routes.length) return;
      const list = h.cell >= 0 ? (routeCells.get(h.cell) || []).filter((r) => api.visibleRoutes().includes(r)) : [];
      const r = list[0] || null;
      routeBars?.setHot(r ? r.key : null);
      api.setHotRoute?.(r);
    },
    onMapClick(ev) {
      const list = ev.cell >= 0 ? routeCells.get(ev.cell) || [] : [];
      const r = list.find((x) => api.visibleRoutes().includes(x));
      if (r && !ev.city) { api.selectRoute(r); return true; }
      return false;
    },
    onEscape() {
      if (st.route) { api.selectRoute(st.route); return true; }
      if (st.cls) { st.cls = null; api.drawRoutes?.(); return true; }
      return false;
    },
  };
}

function smoothPath(pts) {
  const p = new Path2D();
  if (!pts.length) return p;
  p.moveTo(pts[0][0], pts[0][1]);
  if (pts.length === 2) { p.lineTo(pts[1][0], pts[1][1]); return p; }
  for (let i = 1; i < pts.length - 1; i++) {
    const mx = (pts[i][0] + pts[i + 1][0]) / 2, my = (pts[i][1] + pts[i + 1][1]) / 2;
    p.quadraticCurveTo(pts[i][0], pts[i][1], mx, my);
  }
  const l = pts[pts.length - 1];
  p.lineTo(l[0], l[1]);
  return p;
}
