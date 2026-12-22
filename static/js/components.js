import { h, mount, pct, s } from "./dom.js";
import { icon } from "./icons.js";
import { REASON, SOURCE } from "./labels.js";

const ORDER = ["RULE", "MODEL", "GRAPH"];
export const pointsBySource = (reasons = []) =>
  Object.fromEntries(ORDER.map((k) => [k, reasons.filter((r) => r.source === k).reduce((a, r) => a + r.points, 0)]));

// ------------------------------------------------------------------------------------
// Composition du score : part des règles, du modèle IA et du graphe (barre empilée).
// ------------------------------------------------------------------------------------
export function scoreComposition(reasons) {
  const pts = pointsBySource(reasons);
  const total = Object.values(pts).reduce((a, b) => a + b, 0);
  if (!total) return null;
  return h("div", {},
    h("div", { class: "composition", role: "img", "aria-label": "Répartition des points par source" },
      ORDER.filter((k) => pts[k]).map((k) => h("i", { style: { flexGrow: pts[k], background: SOURCE[k].color },
                                                       title: `${SOURCE[k].label} : ${pts[k]} pts` }))),
    h("div", { class: "legend", style: { marginTop: "8px" } }, ORDER.map((k) =>
      h("span", {}, h("i", { style: { background: SOURCE[k].color } }), `${SOURCE[k].short} · ${pts[k]} pts`))));
}

// ------------------------------------------------------------------------------------
// Motifs explicables, regroupés par moteur.
// ------------------------------------------------------------------------------------
export function reasonsGrouped(reasons) {
  if (!reasons || reasons.length === 0) {
    return h("div", { class: "row", style: { padding: "6px 0", color: "var(--good-text)" } }, icon("check-circle"),
      h("span", {}, "Aucun signal de risque : opération conforme aux habitudes du client."));
  }
  let delay = 0;
  return h("div", {}, ORDER.map((src) => {
    const group = reasons.filter((r) => r.source === src);
    if (!group.length) return null;
    return h("div", { class: "reason-group" },
      h("div", { class: "reason-group-head" }, h("span", { class: `chip src-${src}` }, icon(SOURCE[src].icon, { size: 13 }), SOURCE[src].label),
        h("span", { class: "tot" }, `+${group.reduce((a, r) => a + r.points, 0)} pts`)),
      group.map((r) => h("div", { class: "reason", style: { animationDelay: `${(delay += 60)}ms` } },
        h("span", { class: "name" }, REASON[r.code] || r.code),
        h("span", { class: "why" }, r.label),
        h("span", { class: "pts" }, `+${r.points}`))));
  }));
}

// ------------------------------------------------------------------------------------
// Graphe des liens (Neo4j) sur canevas sombre. Disposition par forces (Fruchterman-Reingold)
// à départ radial : déterministe. Survol = voisinage mis en évidence ; molette = zoom ;
// glisser = déplacement.
// ------------------------------------------------------------------------------------
const NODE = {
  User: { label: "Client", color: "#338ced", r: 9, shape: "circle" },
  Wallet: { label: "Portefeuille", color: "#00a888", r: 7, shape: "square" },
  Device: { label: "Appareil", color: "#d28e05", r: 7, shape: "diamond" },
  PaymentMethod: { label: "Carte", color: "#9887ef", r: 5, shape: "circle" },
  Merchant: { label: "Commerçant", color: "#e24d8b", r: 6, shape: "circle" },
};
const FLAGGED = "#ef4444";
const STATUS_FR = { ACTIVE: "actif", SUSPENDED: "suspendu", LOCKED: "verrouillé", FROZEN: "gelé", CLOSED: "fermé" };

function layout(ids, edges, centerId, W, H) {
  const adj = new Map(ids.map((id) => [id, []]));
  for (const e of edges) { adj.get(e.source).push(e.target); adj.get(e.target).push(e.source); }
  const depth = new Map([[centerId, 0]]);
  const queue = [centerId];
  while (queue.length) {
    const id = queue.shift();
    for (const nb of adj.get(id)) if (!depth.has(nb)) { depth.set(nb, depth.get(id) + 1); queue.push(nb); }
  }
  const pos = new Map();
  const byDepth = {};
  for (const id of ids) (byDepth[depth.get(id) ?? 4] ||= []).push(id);
  for (const [d, level] of Object.entries(byDepth)) {
    level.forEach((id, i) => {
      const a = (2 * Math.PI * i) / level.length + Number(d);
      pos.set(id, [Math.cos(a) * 60 * d, Math.sin(a) * 60 * d]);
    });
  }
  const k = Math.sqrt((W * H) / ids.length) * 0.55;
  const steps = 300;
  for (let it = 0; it < steps; it++) {
    const disp = new Map(ids.map((id) => [id, [0, 0]]));
    for (let i = 0; i < ids.length; i++) {
      for (let j = i + 1; j < ids.length; j++) {
        const a = pos.get(ids[i]), b = pos.get(ids[j]);
        const dx = a[0] - b[0], dy = a[1] - b[1], dist = Math.max(Math.hypot(dx, dy), 0.5);
        const f = (k * k) / dist;
        disp.get(ids[i])[0] += (dx / dist) * f; disp.get(ids[i])[1] += (dy / dist) * f;
        disp.get(ids[j])[0] -= (dx / dist) * f; disp.get(ids[j])[1] -= (dy / dist) * f;
      }
    }
    for (const e of edges) {
      const a = pos.get(e.source), b = pos.get(e.target);
      const dx = a[0] - b[0], dy = a[1] - b[1], dist = Math.max(Math.hypot(dx, dy), 0.5);
      const f = (dist * dist) / k;
      disp.get(e.source)[0] -= (dx / dist) * f; disp.get(e.source)[1] -= (dy / dist) * f;
      disp.get(e.target)[0] += (dx / dist) * f; disp.get(e.target)[1] += (dy / dist) * f;
    }
    const temp = (W / 8) * (1 - it / steps) + 1;
    for (const id of ids) {
      if (id === centerId) continue;
      const p = pos.get(id), d = disp.get(id);
      d[0] -= p[0] * 0.004 * k; d[1] -= p[1] * 0.004 * k;
      const len = Math.max(Math.hypot(d[0], d[1]), 0.01);
      p[0] += (d[0] / len) * Math.min(len, temp);
      p[1] += (d[1] / len) * Math.min(len, temp);
    }
  }
  const xs = [...pos.values()].map((p) => p[0]), ys = [...pos.values()].map((p) => p[1]);
  const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  // Mise à l'échelle sur toute la surface (étirement borné pour ne pas aplatir le réseau).
  const m = 46;
  const sx = (W - 2 * m) / Math.max(maxX - minX, 1), sy = (H - 2 * m) / Math.max(maxY - minY, 1);
  const kx = Math.min(sx, sy * 1.8), ky = Math.min(sy, sx * 1.8);
  const ox = (W - (maxX - minX) * kx) / 2, oy = (H - (maxY - minY) * ky) / 2;
  for (const p of pos.values()) { p[0] = ox + (p[0] - minX) * kx; p[1] = oy + (p[1] - minY) * ky; }
  return pos;
}

function nodeShape(style, x, y, fill, ring) {
  const common = { fill, stroke: ring ? "#ffffff" : "rgba(10,15,31,.9)", "stroke-width": ring ? 2.2 : 1.5 };
  const r = style.r;
  if (style.shape === "square") return s("rect", { x: x - r, y: y - r, width: 2 * r, height: 2 * r, rx: 3, ...common });
  if (style.shape === "diamond") return s("path", { d: `M${x} ${y - r - 1}L${x + r + 1} ${y}L${x} ${y + r + 1}L${x - r - 1} ${y}Z`, ...common });
  return s("circle", { cx: x, cy: y, r, ...common });
}

const legendGlyph = (style, color) =>
  s("svg", { width: 14, height: 14, viewBox: "0 0 14 14" }, nodeShape({ ...style, r: 5 }, 7, 7, color, false));

export function networkGraph(data, { highlight = [], width = 900 } = {}) {
  const W = Math.max(480, Math.round(width)), H = 470;   // viewBox = taille réelle : texte net, aucune bande vide
  const nodes = new Map(data.nodes.map((n) => [n.id, n]));
  const seen = new Set();
  const edges = data.edges.filter((e) => {
    const key = [e.source, e.target].sort().join("|") + e.type;
    if (seen.has(key) || !nodes.has(e.source) || !nodes.has(e.target)) return false;
    seen.add(key);
    return true;
  });
  const center = data.nodes.find((n) => n.center) || data.nodes[0];
  if (!center) return h("div", { class: "empty" }, "Aucun lien dans le graphe.");
  const pos = layout([...nodes.keys()], edges, center.id, W, H);
  const neighbours = new Map([...nodes.keys()].map((id) => [id, new Set([id])]));
  for (const e of edges) { neighbours.get(e.source).add(e.target); neighbours.get(e.target).add(e.source); }

  const view = { x: 0, y: 0, w: W, h: H };
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Réseau relationnel du client (Neo4j)" });
  svg.append(s("defs", {}, s("radialGradient", { id: "halo" },
    s("stop", { offset: "0%", "stop-color": "#818cf8", "stop-opacity": ".55" }),
    s("stop", { offset: "100%", "stop-color": "#818cf8", "stop-opacity": "0" }))));
  const [cx, cy] = pos.get(center.id);
  svg.append(s("circle", { cx, cy, r: 70, fill: "url(#halo)" }));

  const edgeEls = edges.map((e) => {
    const [a, b] = [pos.get(e.source), pos.get(e.target)];
    const el = s("line", { x1: a[0], y1: a[1], x2: b[0], y2: b[1], class: `edge ${e.type === "TRANSFERRED" ? "money" : ""}` });
    el.dataset.s = e.source; el.dataset.t = e.target;
    svg.append(el);
    return el;
  });

  const stage = h("div", { class: "graph-stage" });
  const tip = h("div", { class: "graph-tip" });
  const nodeEls = new Map();
  for (const [id, n] of nodes) {
    const [x, y] = pos.get(id);
    const style = NODE[n.type] || { label: n.type, color: "#999", r: 6, shape: "circle" };
    const key = n.center || highlight.includes(n.label);
    const g = s("g", { class: `node ${key ? "key" : ""}`, tabindex: "0" },
      nodeShape(n.center ? { ...style, r: style.r + 4 } : style, x, y, n.flagged ? FLAGGED : style.color, key));
    if (n.flagged) g.append(s("circle", { cx: x, cy: y, r: style.r + 6, fill: "none", stroke: FLAGGED, "stroke-opacity": ".5", "stroke-width": 1.5 }));
    if (n.type === "User" || key) {
      g.append(s("text", { x, y: y + style.r + (n.center ? 18 : 14), "text-anchor": "middle" }, n.flagged ? `${n.label} ⚠` : n.label));
    }
    const enter = () => {
      stage.classList.add("focus");
      const lit = neighbours.get(id);
      for (const [nid, el] of nodeEls) el.classList.toggle("lit", lit.has(nid));
      for (const el of edgeEls) el.classList.toggle("lit", el.dataset.s === id || el.dataset.t === id);
      mount(tip, h("div", {}, h("b", {}, n.label)),
        h("div", { class: "k" }, `${style.label}${n.status ? ` · ${STATUS_FR[n.status] || n.status}` : ""} · ${lit.size - 1} lien(s)`),
        n.flagged ? h("div", { style: { color: "#fca5a5", marginTop: "2px" } }, "Fraudeur confirmé") : null);
      const box = stage.getBoundingClientRect(), nb = g.getBoundingClientRect();
      const x = nb.left - box.left + nb.width / 2;
      const right = x + 12 + tip.offsetWidth < box.width - 8;   // sinon on bascule l'infobulle à gauche du nœud
      tip.style.left = `${right ? x + 12 : x - 12 - tip.offsetWidth}px`;
      tip.style.top = `${Math.max(8, nb.top - box.top - 8)}px`;
      tip.classList.add("on");
    };
    const leave = () => { stage.classList.remove("focus"); tip.classList.remove("on"); };
    g.addEventListener("mouseenter", enter); g.addEventListener("focus", enter);
    g.addEventListener("mouseleave", leave); g.addEventListener("blur", leave);
    nodeEls.set(id, g);
    svg.append(g);
  }

  // Zoom (molette) et déplacement (glisser)
  const apply = () => svg.setAttribute("viewBox", `${view.x} ${view.y} ${view.w} ${view.h}`);
  const zoom = (factor, px = 0.5, py = 0.5) => {
    const nw = Math.min(W * 2, Math.max(W / 4, view.w * factor)), nh = nw * H / W;
    view.x += (view.w - nw) * px; view.y += (view.h - nh) * py; view.w = nw; view.h = nh; apply();
  };
  svg.addEventListener("wheel", (e) => {
    e.preventDefault();
    const r = svg.getBoundingClientRect();
    zoom(e.deltaY > 0 ? 1.12 : 1 / 1.12, (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height);
  }, { passive: false });
  let drag = null;
  svg.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y }; stage.classList.add("dragging"); });
  window.addEventListener("pointerup", () => { drag = null; stage.classList.remove("dragging"); });
  svg.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const r = svg.getBoundingClientRect();
    view.x = drag.vx - (e.clientX - drag.x) * view.w / r.width;
    view.y = drag.vy - (e.clientY - drag.y) * view.h / r.height;
    apply();
  });
  const tool = (ic, label, fn) => h("button", { class: "icon-btn", type: "button", title: label, "aria-label": label, onclick: fn }, icon(ic, { size: 16 }));
  stage.append(svg, h("div", { class: "graph-tools" },
    tool("zoom-in", "Zoom avant", () => zoom(1 / 1.25)),
    tool("zoom-out", "Zoom arrière", () => zoom(1.25)),
    tool("expand", "Recentrer", () => { Object.assign(view, { x: 0, y: 0, w: W, h: H }); apply(); })), tip);

  const present = Object.entries(NODE).filter(([type]) => data.nodes.some((n) => n.type === type));
  return h("div", {}, stage, h("div", { class: "graph-legend" },
    present.map(([, st]) => h("span", {}, legendGlyph(st, st.color), st.label)),
    h("span", {}, legendGlyph(NODE.User, FLAGGED), "Fraudeur confirmé ⚠"),
    h("span", {}, s("svg", { width: 22, height: 8 }, s("line", { x1: 0, y1: 4, x2: 22, y2: 4, stroke: "rgba(207,213,234,.6)", "stroke-width": 1.6 })), "Transfert d'argent"),
    h("span", {}, "Contour blanc : client du dossier, bénéficiaire, appareil utilisé")));
}

// ------------------------------------------------------------------------------------
// Histogramme empilé (opérations acceptées + alertes) avec infobulle au survol.
// ------------------------------------------------------------------------------------
function roundedTop(x, y, w, hgt, r) {
  r = Math.min(r, w / 2, hgt);
  return `M${x} ${y + hgt}V${y + r}Q${x} ${y} ${x + r} ${y}H${x + w - r}Q${x + w} ${y} ${x + w} ${y + r}V${y + hgt}Z`;
}

export function dailyChart(daily) {
  const W = 760, H = 260, m = { l: 34, r: 8, t: 14, b: 28 };
  const iw = W - m.l - m.r, ih = H - m.t - m.b;
  const max = Math.max(...daily.map((d) => d.operations), 1);
  const yMax = Math.ceil(max / 5) * 5;
  const bw = iw / Math.max(daily.length, 1);
  const y = (v) => m.t + ih - (v / yMax) * ih;
  const base = m.t + ih;
  const wrap = h("div", { class: "chart" });
  const tip = h("div", { class: "chart-tip" });
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Opérations et alertes par jour" });
  for (let v = 0; v <= yMax; v += yMax / 5) {
    svg.append(s("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), class: "grid-line" }),
               s("text", { x: m.l - 8, y: y(v) + 4, "text-anchor": "end", class: "axis" }, Math.round(v)));
  }
  const fmtDay = (d) => d.split("-").reverse().slice(0, 2).join("/");
  daily.forEach((d, i) => {
    const x = m.l + i * bw + bw * 0.2, w = bw * 0.6;
    const ok = d.operations - d.alerts;
    const hl = s("rect", { x: m.l + i * bw, y: m.t, width: bw, height: ih, class: "col-hl", rx: 6 });
    svg.append(hl);
    if (ok > 0) svg.append(s("path", { d: roundedTop(x, y(ok), w, base - y(ok), d.alerts ? 0 : 4), fill: "var(--s1)" }));
    if (d.alerts > 0) {
      const top = y(d.operations), bottom = ok > 0 ? y(ok) - 2 : base;   // 2 px de fond entre les segments
      svg.append(s("path", { d: roundedTop(x, top, w, Math.max(bottom - top, 2), 4), fill: "var(--s2)" }));
    }
    if (i % Math.ceil(daily.length / 10) === 0 || i === daily.length - 1) {
      svg.append(s("text", { x: x + w / 2, y: H - 8, "text-anchor": "middle", class: "axis" }, fmtDay(d.day)));
    }
    const hit = s("rect", { x: m.l + i * bw, y: m.t, width: bw, height: ih + m.b, class: "hit" });
    hit.addEventListener("mouseenter", () => {
      hl.classList.add("on");
      mount(tip, h("div", { class: "d" }, new Date(`${d.day}T12:00:00`).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" })),
        h("div", { class: "r" }, h("span", {}, h("i", { style: { background: "var(--s1)" } }), "Acceptées"), h("b", {}, ok)),
        h("div", { class: "r" }, h("span", {}, h("i", { style: { background: "var(--s2)" } }), "Alertes"), h("b", {}, d.alerts)),
        h("div", { class: "r", style: { marginTop: "4px", color: "var(--ink-muted)" } }, h("span", {}, "Taux d'alerte"),
          h("span", {}, d.operations ? pct((100 * d.alerts) / d.operations) : "—")));
      const r = svg.getBoundingClientRect();
      const tw = tip.offsetWidth, th = tip.offsetHeight;   // l'infobulle reste dans la zone du graphique
      const cx = ((m.l + (i + 0.5) * bw) / W) * r.width;
      tip.style.left = `${Math.min(Math.max(cx, tw / 2), r.width - tw / 2)}px`;
      tip.style.top = `${Math.max((y(d.operations) / H) * r.height, th + 6)}px`;
      tip.classList.add("on");
    });
    hit.addEventListener("mouseleave", () => { hl.classList.remove("on"); tip.classList.remove("on"); });
    svg.append(hit);
  });
  wrap.append(svg, tip);
  return h("div", {}, wrap,
    h("div", { class: "legend", style: { marginTop: "10px" } },
      h("span", {}, h("i", { style: { background: "var(--s1)" } }), "Opérations acceptées"),
      h("span", {}, h("i", { style: { background: "var(--s2)" } }), "Alertes (vérification ou blocage)")),
    h("details", { class: "table-view" }, h("summary", {}, "Voir les données"),
      h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Jour"), h("th", {}, "Opérations"), h("th", {}, "Alertes"))),
        h("tbody", {}, daily.map((d) => h("tr", {}, h("td", {}, d.day), h("td", {}, d.operations), h("td", {}, d.alerts)))))));
}

// Courbe miniature (une seule série, sans axe : tendance uniquement).
let sparkId = 0;
export function sparkline(values, color = "var(--brand)") {
  const W = 120, H = 40;
  const max = Math.max(...values, 1), n = values.length;
  const pts = values.map((v, i) => [(i / Math.max(n - 1, 1)) * W, H - 4 - (v / max) * (H - 8)]);
  const line = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join("");
  const id = `spark${++sparkId}`;
  return s("svg", { class: "spark", viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", "aria-hidden": "true" },
    s("defs", {}, s("linearGradient", { id, x1: 0, y1: 0, x2: 0, y2: 1 },
      s("stop", { offset: "0%", "stop-color": color, "stop-opacity": ".22" }), s("stop", { offset: "100%", "stop-color": color, "stop-opacity": "0" }))),
    s("path", { d: `${line}L${W} ${H}L0 ${H}Z`, fill: `url(#${id})` }),
    s("path", { d: line, fill: "none", stroke: color, "stroke-width": 2, "vector-effect": "non-scaling-stroke", "stroke-linejoin": "round" }));
}
