import "./texts.js";
import { t } from "../../i18n.js";
import { buildModel, placeDistricts, cityFor, isTownEntry } from "./model.js";
import { townPanel, townHtml, townLinkText } from "./town.js";
import { badgeOf } from "./districts.js";
import { createMapLayer } from "./mapLayer.js";
import { createBannerFocus } from "./bannerFocus.js";
import { render, goToSection } from "./screen.js";
import { icon } from "../../ui/icon.js";
import { esc } from "../../format.js";
import { plural } from "../../i18n.js";
import { powiatLabel } from "../../ui/infoPanel.js";
import { openCountyCard } from "../../app/share.js";

const MODE = "city";
const CSS_HREF = new URL("../../../css/cityview.css", import.meta.url).href;

function injectCss() {
  if (document.getElementById("cityview-css")) return Promise.resolve();
  const l = document.createElement("link");
  l.id = "cityview-css";
  l.rel = "stylesheet";
  l.href = CSS_HREF;
  const done = new Promise((resolve) => {
    l.onload = l.onerror = () => resolve();
    setTimeout(resolve, 1500);
  });
  document.head.appendChild(l);
  return done;
}

export async function install(app) {
  await injectCss();
  const banners = createBannerFocus(app);
  const layer = createMapLayer(app, { focusRect: banners.focusRect });
  const cv = {
    city: null, model: null, dock: null, legend: null, highlight: null,
    pinned: -1, prevCam: null, fromPreview: false, restoreCam: true, exiting: false, resForced: false, timer: 0,
  };
  const origCityPanel = app.panels.city;
  let lastCtx = null;

  function addOpenButton(city) {
    const panel = app.panels.element;
    const head = panel?.querySelector(".cp-head");
    if (!head || head.querySelector(".cv-open")) return;
    if (isTownEntry(city)) {
      addTownPanel(panel, head, city);
      return;
    }
    const b = document.createElement("button");
    b.type = "button";
    b.className = "cv-open";
    b.innerHTML = `<span class="cv-open-ic" aria-hidden="true">${icon("layers", "▦", { size: 15 })}</span><span>${esc(t("cv.open"))}</span><span class="cv-open-go" aria-hidden="true">›</span>`;
    b.title = t("cv.open.tip", { name: powiatLabel(city) });
    b.onclick = () => openCityView(city);
    head.appendChild(b);
    addDistrictsLink(panel, city);
    const finSlot = panel.querySelector("[data-fin-teaser]");
    if (finSlot) {
      const openFin = () => openCityView(city, { section: "finance" });
      finSlot.setAttribute("role", "button");
      finSlot.tabIndex = 0;
      finSlot.onclick = openFin;
      finSlot.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openFin(); } };
      finSlot.classList.add("fin-teaser-link");
    }
  }

  function addTownPanel(panel, head, city) {
    const model = townPanel(city, app.cityById, app.data.counties);
    if (model.city) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "cv-open";
      b.innerHTML = `<span class="cv-open-ic" aria-hidden="true">${icon("layers", "▦", { size: 15 })}</span><span>${esc(townLinkText(model))}</span><span class="cv-open-go" aria-hidden="true">›</span>`;
      b.title = t("cv.town.openTip", { name: model.city.label || model.city.name });
      b.onclick = () => openCityView(app.cityById.get(model.city.id));
      head.appendChild(b);
    }
    Promise.resolve(app.loadCounties?.()).then((counties) => {
      if (panel.dataset.kind !== "city" || panel.querySelector(".cv-town") || !head.isConnected) return;
      const html = townHtml(townPanel(city, app.cityById, counties));
      if (!html) return;
      const sec = document.createElement("section");
      sec.className = "cp-section cv-town";
      sec.innerHTML = html;
      for (const s2 of panel.querySelectorAll(".cp-section")) if (s2.querySelector("h3")?.textContent === t("panel.data")) s2.remove();
      panel.querySelector(".cp-foot")?.before(sec);
    }, () => {});
  }

  function addDistrictsLink(panel, city) {
    if (!app.data.districts?.cities?.[city.id]?.districts?.length) return;
    const sec = [...panel.querySelectorAll(".cp-section")].find((s) => s.querySelector("h3")?.textContent === t("panel.jobsTop"));
    if (!sec || sec.querySelector(".cv-plink")) return;
    const p = document.createElement("p");
    p.className = "cv-plink";
    p.innerHTML = `${esc(t("cv.plink"))} <button type="button">${esc(t("cv.plink.go"))} ›</button>`;
    p.querySelector("button").onclick = () => openCityView(city, { section: "districts" });
    sec.appendChild(p);
  }
  app.panels.city = (city, ctx) => {
    lastCtx = ctx;
    if (app.mode === MODE) {
      app.panels.close();
      const own = cityFor(city, app.cityById);
      if (own && own !== city) app.selectCity(own, { fly: false });
      else if (own) show(own);
      return;
    }
    origCityPanel(city, ctx);
    addOpenButton(city);
  };

  const fallbackCtx = () => ({
    w: app.w, nation: app.data.nation, states: app.data.states, cities: app.data.cities,
    loadData: (name) => app.loadData(name),
    onClose: () => app.clearSelection(),
    onPedia: () => app.pedia?.open?.("Yields"),
    onState: (idx) => app.selectState(idx, { fly: true }),
    onCity: (c) => app.selectCity(c, { fly: true }),
  });

  function openCityView(city, opts = {}) {
    city = cityFor(city, app.cityById);
    if (!city) return;
    cv.section = opts.section || null;
    if (app.mode === MODE) app.selectCity(city, { fly: false });
    else app.setMode(MODE, { id: city.id });
  }

  function dockWidth() {
    const w = innerWidth;
    return w >= 1500 ? 470 : w >= 1100 ? 430 : Math.max(340, Math.round(w * 0.42));
  }

  function show(city, { fit = true } = {}) {
    if (!city) return;
    const same = cv.city === city && cv.dock && !cv.dock.hidden;
    cv.city = city;
    const m = buildModel(app, city);
    m.cityList = app.data.cities;
    m.sources = app.data.sources || [];
    m.landColor = layer.landColor;
    cv.model = m;
    layer.set(m);
    banners.set(m);
    cv.pinned = -1;
    layer.focus(-1);

    cv.dock = app.ui.dock("right", { width: dockWidth(), label: t("cv.dock.label", { name: powiatLabel(city) }) });
    if (!same) {
      render(cv.dock, m, {
        onClose: () => leave(true),
        onCard: () => openCountyCard(app, city),
        onState: (idx) => { leave(false); app.selectState(idx, { fly: true }); },
        onPeer: (id) => openCityView(app.cityById.get(id)),
        onSite: (s) => flyToSite(s),
        sources: app.data.sources,
        onPlace: (place) => app.placeCard?.open(place, { fly: true }),
        onSiteHover: (s) => layer.focus(s ? s.item.cell ?? -1 : cv.pinned),
        onPedia: () => app.pedia?.open?.("Yields"),
        loadCounties: () => app.loadCounties(),
        loadData: (name) => app.loadData(name),
        onDistricts: (list) => {
          if (cv.model !== m) return;
          placeDistricts(m, list);
          app.requestDraw();
        },
      });
      installSwipe(cv.dock);
    }
    if (cv.section) {
      goToSection(cv.dock, cv.section);
      cv.section = null;
    }

    cv.highlight = {
      cells: new Set(m.footprint),
      resources: new Set(m.sites.map((s) => s.index)),
      dimOthers: true,
      color: `rgb(${m.stateRGB.map((v) => v | 0).join(",")})`,
    };
    app.setHighlight(cv.highlight);
    updateLegend(m);
    if (fit) queueMicrotask(() => { if (cv.model === m) fitMetro(m); });
    app.hash.update();
    app.requestDraw();
    if (!cv.timer) startAnim();
    if (!same) {
      requestAnimationFrame(() => cv.dock?.querySelector(".cv-name")?.focus({ preventScroll: true }));
    }
  }

  function fitMetro(m) {
    const b = m.bbox;
    if (!b) return;
    const R = app.w.grid.R;
    const mobile = app.isMobile();
    let { x0, x1 } = b;
    const free = app.visibleArea?.();
    if ((mobile || (free && free.x1 - free.x0 < 760)) && m.city.cell != null) {
      const cx = app.w.grid.cx(m.city.cell), half = Math.max(cx - b.x0, b.x1 - cx);
      x0 = cx - half;
      x1 = cx + half;
    }
    app.fitBounds(x0, b.y0, x1, b.y1, {
      padTop: mobile ? 72 : 84, padBottom: mobile ? 16 : 86, padLeft: mobile ? 16 : 60, padRight: mobile ? 16 : 40,
      maxScale: 50 / R, ms: 850,
    });
  }

  function flyToSite(s) {
    const it = s.item;
    const g = app.w.grid;
    const x = it.cell != null ? g.cx(it.cell) : it.x, y = it.cell != null ? g.cy(it.cell) : it.y;
    app.flyTo(x, y, Math.max(app.cam.scale, 6), 700);
    cv.pinned = it.cell ?? -1;
    layer.focus(cv.pinned);
  }

  const LEGEND_KEY = "cityview.legendOpen";
  let legendOpen = null;
  try {
    const v = localStorage.getItem(LEGEND_KEY);
    if (v === "1" || v === "0") legendOpen = v === "1";
  } catch {  }

  function updateLegend(m) {
    if (!cv.legend) {
      cv.legend = document.createElement("div");
      cv.legend.className = "panel cv-maplegend";
      cv.legend.setAttribute("role", "note");
      cv.legend.addEventListener("click", (e) => {
        if (!e.target.closest(".cv-ml-i")) return;
        legendOpen = !cv.legend.classList.contains("open");
        try { localStorage.setItem(LEGEND_KEY, legendOpen ? "1" : "0"); } catch {  }
        setLegendOpen(legendOpen);
      });
      document.body.appendChild(cv.legend);
    }
    const col = `rgb(${m.stateRGB.map((v) => v | 0).join(",")})`;
    const n = m.footprint.length;
    cv.legend.setAttribute("aria-label", t("cv.legend.label", { name: powiatLabel(m.city) }));
    cv.legend.innerHTML = `
      <div class="cv-ml-t"><i class="cv-ml-sw" style="--sc:${col}"></i><b title="${esc(m.city.full || m.city.name)}">${esc(powiatLabel(m.city))}</b><span class="cv-ml-k">· ${esc(t("cv.legend.hexes", { n, hexes: plural(n, [t("cv.hex.one"), t("cv.hex.few"), t("cv.hex.many")]) }))}</span><button type="button" class="cv-ml-i" aria-controls="cv-ml-body" title="${esc(t("cv.legend.key"))}">i</button></div>
      <div class="cv-ml-sch">${icon("layers", "▦", { size: 11 })}${esc(t("cv.legend.schematic"))}</div>
      <div class="cv-ml-body" id="cv-ml-body">
        <div class="cv-ml-r"><span class="cv-ml-pill">${icon("pop", "👥", { size: 11 })}≈</span>${esc(t("cv.legend.residents"))} <small>${esc(t("cv.legend.residentsHow"))}</small></div>
        <div class="cv-ml-r"><span class="cv-ml-pill">${icon("l-developed", "▦", { size: 11 })}%</span>${esc(t("cv.legend.land"))}</div>
        <div class="cv-ml-r"><span class="cv-ml-hex" aria-hidden="true"></span>${esc(t("cv.legend.districts"))} <small>${esc(t("cv.legend.districtsSrc"))}</small></div>
        <p class="cv-ml-n">${esc(t("cv.legend.note"))}</p>
      </div>`;
    setLegendOpen(legendOpen ?? false);
  }
  function setLegendOpen(open) {
    if (!cv.legend) return;
    cv.legend.classList.toggle("open", open);
    const b = cv.legend.querySelector(".cv-ml-i");
    if (b) {
      b.setAttribute("aria-expanded", open ? "true" : "false");
      b.setAttribute("aria-label", t(open ? "cv.legend.hide" : "cv.legend.show"));
    }
  }

  function installSwipe(el) {
    if (el._cvSwipe) return;
    el._cvSwipe = true;
    let st = null;
    el.addEventListener("pointerdown", (e) => {
      if (e.pointerType === "mouse" || !app.isMobile() || !el.classList.contains("cv-dock")) return;
      const fromHead = e.target.closest(".cv-grip, .cv-head");
      if ((!fromHead && el.scrollTop > 0) || e.target.closest("button, a, input, summary")) return;
      st = { y: e.clientY, id: e.pointerId, dy: 0, head: !!fromHead };
    });
    el.addEventListener("pointermove", (e) => {
      if (!st || e.pointerId !== st.id) return;
      st.dy = Math.max(0, e.clientY - st.y);
      if (st.dy > 6 && (st.head || el.scrollTop <= 0)) {
        el.classList.add("cv-dragging");
        el.style.transform = `translateY(${st.dy}px)`;
      }
    });
    const end = (e) => {
      if (!st || e.pointerId !== st.id) return;
      const dy = st.dy;
      st = null;
      el.classList.remove("cv-dragging");
      el.style.transform = "";
      if (dy > 80 && app.mode === MODE) leave(true);
    };
    el.addEventListener("pointerup", end);
    el.addEventListener("pointercancel", end);
  }

  function startAnim() {
    stopAnim();
    if (!layer.animates()) return;
    cv.timer = setInterval(() => {
      if (!document.hidden) app.requestDraw();
      if (!layer.animates()) stopAnim();
    }, 40);
  }
  function stopAnim() {
    clearInterval(cv.timer);
    cv.timer = 0;
  }

  let hoverCity = null;
  app.on("hover", (h) => { hoverCity = h?.city || null; });
  const tipObserver = new MutationObserver(() => {
    if (app.mode !== MODE || !cv.city) return;
    const tip = document.getElementById("tooltip");
    if (!tip) return;
    for (const s of tip.querySelectorAll("span.muted")) {
      if (s.textContent !== t("tip.openCity")) continue;
      if (hoverCity === cv.city) {
        const br = s.previousSibling;
        if (br && br.nodeName === "BR") br.remove();
        s.remove();
      } else {
        s.textContent = t("cv.tip.switch");
      }
    }
  });

  function leave(restoreCam) {
    if (app.mode !== MODE) return;
    cv.restoreCam = restoreCam;
    app.setMode(null);
  }

  app.registerMode(MODE, {
    enter(p) {
      const city = cityFor((p?.id && app.cityById.get(String(p.id))) || app.state.selectedCity, app.cityById);
      if (!city) {
        queueMicrotask(() => app.mode === MODE && app.setMode(null));
        return;
      }
      cv.prevCam = { x: app.cam.x, y: app.cam.y, scale: app.cam.scale };
      cv.fromPreview = app.state.selectedCity === city && !!app.panels.element && !app.panels.element.hidden;
      cv.restoreCam = true;
      cv.city = null;
      document.body.classList.add("cv-on");
      if (app.w.resources && !app.state.showResources) {
        cv.resForced = true;
        app.setShowResources(true);
      }
      if (app.state.selectedCity !== city) app.selectCity(city, { fly: false });
      else {
        app.panels.close();
        show(city);
      }
      startAnim();
      const tip = document.getElementById("tooltip");
      if (tip) tipObserver.observe(tip, { childList: true, subtree: true, characterData: true });
    },
    exit() {
      cv.exiting = true;
      try {
        stopAnim();
        const city = cv.city;
        cv.city = null;
        cv.model = null;
        layer.set(null);
        banners.set(null);
        tipObserver.disconnect();
        if (cv.dock) {
          cv.dock.classList.remove("cv-dock");
          cv.dock.onscroll = null;
          cv.dock.style.transform = "";
        }
        app.ui.undock("right");
        cv.dock = null;
        cv.legend?.remove();
        cv.legend = null;
        document.body.classList.remove("cv-on");
        if (app.state.highlight === cv.highlight) app.setHighlight(null);
        cv.highlight = null;
        if (cv.resForced) {
          cv.resForced = false;
          if (app.state.showResources) app.setShowResources(false);
        }
        if (cv.restoreCam && cv.prevCam) {
          const p = cv.prevCam;
          app.cam.flyTo(p.x, p.y, p.scale, 700);
          app.requestDraw();
        }
        cv.prevCam = null;
        if (city && app.state.selectedCity === city) {
          if (cv.fromPreview) {
            origCityPanel(city, lastCtx || fallbackCtx());
            addOpenButton(city);
          } else app.clearSelection();
        }
      } finally {
        cv.exiting = false;
      }
    },
  });

  app.on("select", (sel) => {
    if (app.mode !== MODE || cv.exiting) return;
    if (sel?.kind === "city") return;
    cv.restoreCam = false;
    app.setMode(null);
  });

  app.on("mapclick", (e) => {
    if (app.mode && app.mode !== MODE) return false;
    if (app.mode !== MODE) {
      if (e.city && !isTownEntry(e.city)) {
        openCityView(e.city);
        return true;
      }
      return false;
    }
    if (e.city) {
      const own = cityFor(e.city, app.cityById);
      if (own && own !== cv.city) openCityView(own);
      return true;
    }
    if (e.layer && e.item && app.placeCard?.usable && app.placeCard.openForItem(e.layer, e.item, null)) return true;
    const m = cv.model;
    if (e.resource && m && e.resource.cbsa === m.city.id) {
      const s = m.sites.find((x) => x.item === e.resource);
      if (app.placeCard?.usable) app.placeCard.openForResource(e.resource, null);
      if (s) {
        cv.pinned = s.item.cell ?? -1;
        layer.focus(cv.pinned);
        const row = cv.dock?.querySelector(`[data-site="${m.sites.indexOf(s)}"]`);
        row?.scrollIntoView({ block: "center", behavior: "smooth" });
        row?.classList.add("flash");
        setTimeout(() => row?.classList.remove("flash"), 1200);
      }
      return true;
    }
    if (m && m.mask.has(e.cell)) return true;
    cv.restoreCam = false;
    app.setMode(null);
    return true;
  });

  app.hash.register("view", {
    get: () => (app.mode === MODE && cv.city ? "city" : null),
    set(v) {
      if (v === "city") {
        const city = cityFor(app.state.selectedCity, app.cityById);
        if (!city) return;
        if (app.mode !== MODE) app.setMode(MODE, { id: city.id });
        else if (cv.city !== city) show(city);
      } else if (app.mode === MODE) {
        cv.restoreCam = false;
        app.setMode(null);
      }
    },
  });

  let rz = 0;
  addEventListener("resize", () => {
    clearTimeout(rz);
    rz = setTimeout(() => {
      if (app.mode === MODE && cv.dock && !app.isMobile()) app.ui.dock("right", { width: dockWidth(), label: t("cv.dock.label", { name: powiatLabel(cv.city) }) });
    }, 150);
  });

  if (app.state.selectedCity && app.panels.element && !app.panels.element.hidden && app.panels.element.dataset.kind === "city") {
    addOpenButton(app.state.selectedCity);
  }

  const BADGE_RPX = 24;
  function setBadges(dd) {
    if (!dd?.cities) return;
    const map = new Map();
    for (const c of app.data.cities) {
      const b = badgeOf(dd, c.id);
      if (b?.district) map.set(c.id, { label: b.label, color: b.color });
    }
    app.state.cityBadges = map;
    app.requestDraw();
  }
  const wantBadges = (Rpx) => {
    if (Rpx > BADGE_RPX && app.data.districts === undefined) app.loadData("districts").catch(() => {});
  };
  app.on("data", (e) => { if (e?.name === "districts") setBadges(e.data); });
  app.on("camera", (e) => wantBadges(e?.Rpx ?? 0));
  if (app.data.districts) setBadges(app.data.districts);
  else wantBadges(app.w.grid.R * app.cam.scale);

  app.cityView = { open: openCityView, close: () => leave(true), get city() { return cv.city; }, get model() { return cv.model; } };
}
