// Composants d'interface réutilisables.
import { countUp, h, initials, mount, s } from "./dom.js";
import { icon } from "./icons.js";

// ---------------------------------------------------------------- Avatars
const AVATAR_GRADIENTS = [
  ["#6d6dff", "#4338ca"], ["#14b8a6", "#0f766e"], ["#f472b6", "#be185d"], ["#f59e0b", "#b45309"],
  ["#38bdf8", "#1d4ed8"], ["#a78bfa", "#6d28d9"], ["#34d399", "#047857"], ["#fb7185", "#be123c"],
];
export function avatar(name, size = "") {
  let hash = 0;
  for (const ch of name || "?") hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  const [a, b] = AVATAR_GRADIENTS[hash % AVATAR_GRADIENTS.length];
  return h("span", { class: `avatar ${size}`, style: { background: `linear-gradient(140deg, ${a}, ${b})` }, "aria-hidden": "true" },
    initials(name));
}

export const pill = (label, tone = "", extra = "") => h("span", { class: `pill ${tone} ${extra}` }, label);
export const tile = (name, tone = "brand", size = 18) => h("span", { class: `tile-icon tone-${tone}` }, icon(name, { size }));

// ---------------------------------------------------------------- Champs
export function field(label, control, hint) {
  return h("label", { class: "field" }, h("span", { class: "label" }, label), control,
    hint ? h("span", { class: "xs faint" }, hint) : null);
}
export function input(attrs = {}, iconName) {
  const el = h("input", { class: "input", ...attrs });
  return iconName ? h("div", { class: "input-wrap" }, icon(iconName, { size: 17 }), el) : el;
}
export function select(options, value, attrs = {}) {
  return h("select", { class: "select", ...attrs },
    options.map(([v, label]) => h("option", { value: v, selected: v === value }, label)));
}
export function toggle(label, attrs = {}) {
  const box = h("input", { type: "checkbox", ...attrs });
  return { el: h("label", { class: "switch" }, box, h("span", { class: "track" }), h("span", {}, label)), box };
}

// Contrôle segmenté : options = [[valeur, libellé, icône?, compteur?]]
export function segmented(options, value, onChange, { block = false } = {}) {
  const root = h("div", { class: `segmented ${block ? "block" : ""}`, role: "tablist" });
  const render = () => mount(root, options.map(([v, label, ic, count]) => h("button", {
    type: "button", role: "tab", "aria-selected": String(v === value), class: v === value ? "active" : "",
    onclick: () => { value = v; render(); onChange(v); },
  }, ic ? icon(ic, { size: 15 }) : null, label, count !== undefined ? h("span", { class: "count" }, count) : null)));
  render();
  root.setValue = (v) => { value = v; render(); };
  root.setOptions = (opts) => { options = opts; render(); };
  return root;
}

// ---------------------------------------------------------------- États
export const emptyState = (iconName, title, text) =>
  h("div", { class: "empty" }, tile(iconName, "brand", 24), h("h3", {}, title), text ? h("p", { class: "small" }, text) : null);
export const skeleton = (lines = 4) => h("div", { class: "card card-pad" },
  h("div", { class: "skeleton sk-line", style: { width: "40%" } }),
  Array.from({ length: lines }, (_, i) => h("div", { class: "skeleton sk-line", style: { width: `${90 - i * 9}%` } })));

// ---------------------------------------------------------------- Notifications
let toastRoot;
export function toast(message, tone = "good") {
  toastRoot ||= document.body.appendChild(h("div", { class: "toasts", "aria-live": "polite" }));
  const ic = { good: "check", crit: "alert", warn: "alert", info: "info" }[tone] || "info";
  const el = h("div", { class: "toast", role: "status" }, tile(ic, tone, 15), h("span", {}, message));
  toastRoot.append(el);
  setTimeout(() => { el.classList.add("leave"); setTimeout(() => el.remove(), 260); }, 3600);
}

// ---------------------------------------------------------------- Modale et panneau
// Calque (fond assombri + contenu) : fermeture par Échap, clic extérieur ou bouton.
function layer(build, onClose) {
  const overlay = h("div", { class: "overlay" });
  const previous = document.activeElement;
  let host, closed = false;
  const close = () => {
    if (closed) return;
    closed = true;
    overlay.remove(); host.remove();
    document.removeEventListener("keydown", onKey);
    onClose?.();
    previous?.focus?.();
  };
  const onKey = (e) => { if (e.key === "Escape") close(); };
  host = build(close);
  overlay.addEventListener("click", close);
  host.addEventListener("click", (e) => { if (e.target === host) close(); });
  document.addEventListener("keydown", onKey);
  document.body.append(overlay, host);
  host.querySelector("textarea, input, select, button:not(.icon-btn)")?.focus();
  return close;
}

export function confirmDialog({ title, message, confirmLabel = "Confirmer", tone = "brand", iconName = "info", body }) {
  return new Promise((resolve) => {
    let result = false;
    layer((close) => {
      const finish = (v) => { result = v; close(); };
      return h("div", { class: "modal", role: "dialog", "aria-modal": "true" },
        h("div", { class: "modal-box" },
          h("div", { class: "modal-head" }, tile(iconName, tone === "danger" ? "crit" : tone === "success" ? "good" : "brand", 20),
            h("div", {}, h("h3", {}, title), message ? h("p", { class: "muted", style: { marginTop: "4px" } }, message) : null)),
          body ? h("div", { class: "modal-body" }, body) : null,
          h("div", { class: "modal-foot" },
            h("button", { class: "btn", type: "button", onclick: () => finish(false) }, "Annuler"),
            h("button", { class: `btn ${tone === "danger" ? "btn-danger" : tone === "success" ? "btn-success" : "btn-primary"}`,
                          type: "button", onclick: () => finish(true) }, confirmLabel))));
    }, () => resolve(result));
  });
}

// Formulaire dans une modale : `onSubmit` renvoie true pour fermer (false = rester ouvert).
export function formDialog({ title, message, iconName = "info", tone = "brand", body, confirmLabel, confirmTone = "primary", onSubmit }) {
  layer((close) => {
    const btn = h("button", { class: `btn btn-${confirmTone}`, type: "submit" }, confirmLabel);
    return h("div", { class: "modal", role: "dialog", "aria-modal": "true" },
      h("form", { class: "modal-box", onsubmit: async (e) => {
        e.preventDefault();
        btn.disabled = true;
        try { if (await onSubmit()) close(); } finally { btn.disabled = false; }
      } },
        h("div", { class: "modal-head" }, tile(iconName, tone, 20),
          h("div", {}, h("h3", {}, title), message ? h("p", { class: "muted", style: { marginTop: "4px" } }, message) : null)),
        h("div", { class: "modal-body" }, body),
        h("div", { class: "modal-foot" }, h("button", { class: "btn", type: "button", onclick: close }, "Annuler"), btn)));
  });
}

export function openDrawer(title, build, onClose) {
  let closeRef;
  const head = h("div", { class: "drawer-head" }, h("h2", {}, title),
    h("button", { class: "icon-btn", type: "button", "aria-label": "Fermer", onclick: () => closeRef() }, icon("x")));
  const body = h("div", { class: "drawer-body" });
  const foot = h("div", { class: "drawer-foot" });
  closeRef = layer(() => h("aside", { class: "drawer", role: "dialog", "aria-modal": "true", "aria-label": title }, head, body, foot), onClose);
  const api = {
    close: () => closeRef(),
    setTitle: (t) => { head.firstChild.textContent = t; },
    body, foot,
  };
  build(api);
  return api;
}

// ---------------------------------------------------------------- Score de risque
export const RISK_COLOR = (score) => score >= 70 ? "var(--crit)" : score >= 40 ? "var(--warn)" : "var(--good)";
export const riskTone = (score) => score >= 70 ? "crit" : score >= 40 ? "warn" : "good";

// Jauge en arc de cercle (270°), animée depuis 0.
export function radialGauge(score, { size = 190, stroke = 14, label } = {}) {
  const r = (size - stroke) / 2, c = 2 * Math.PI * r, sweep = 0.75;
  const arcLen = c * sweep;
  const common = { cx: size / 2, cy: size / 2, r, fill: "none", "stroke-width": stroke, "stroke-linecap": "round",
                   transform: `rotate(135 ${size / 2} ${size / 2})` };
  const value = s("circle", { ...common, class: "arc", stroke: RISK_COLOR(score),
                              "stroke-dasharray": `${arcLen} ${c}`, "stroke-dashoffset": arcLen });
  const svg = s("svg", { width: size, height: size, viewBox: `0 0 ${size} ${size}`, role: "img", "aria-label": `Score de risque ${score} sur 100` },
    s("circle", { ...common, stroke: "var(--surface-3)", "stroke-dasharray": `${arcLen} ${c}` }),
    // repères des seuils de décision (40 et 70)
    [40, 70].map((t) => {
      const a = (135 + 270 * t / 100) * Math.PI / 180;
      const x1 = size / 2 + Math.cos(a) * (r - stroke / 2 - 2), y1 = size / 2 + Math.sin(a) * (r - stroke / 2 - 2);
      const x2 = size / 2 + Math.cos(a) * (r + stroke / 2 + 2), y2 = size / 2 + Math.sin(a) * (r + stroke / 2 + 2);
      return s("line", { x1, y1, x2, y2, stroke: "var(--surface)", "stroke-width": 3 });
    }),
    value);
  const num = h("span", { class: "value", style: { color: `var(--${riskTone(score)}-text)` } }, "0");
  const el = h("div", { class: "gauge", style: { width: `${size}px`, height: `${size}px` } }, svg,
    h("div", { class: "center" }, num, h("span", { class: "of" }, label || "sur 100")),
    h("div", { class: "scale" }, h("span", {}, "0"), h("span", {}, "100")));
  requestAnimationFrame(() => requestAnimationFrame(() => {
    value.setAttribute("stroke-dashoffset", String(arcLen * (1 - score / 100)));
    countUp(num, score, (v) => String(Math.round(v)), 1000);
  }));
  return el;
}

// Petit anneau de score pour les listes.
export function scoreRing(score, size = 42) {
  const stroke = 4, r = (size - stroke) / 2, c = 2 * Math.PI * r;
  return h("div", { class: "score-ring", style: { width: `${size}px`, height: `${size}px` }, title: `Score ${score}/100` },
    s("svg", { width: size, height: size, viewBox: `0 0 ${size} ${size}` },
      s("circle", { cx: size / 2, cy: size / 2, r, fill: "none", stroke: "var(--surface-3)", "stroke-width": stroke }),
      s("circle", { cx: size / 2, cy: size / 2, r, fill: "none", stroke: RISK_COLOR(score), "stroke-width": stroke,
                    "stroke-linecap": "round", "stroke-dasharray": `${c * score / 100} ${c}`, transform: `rotate(-90 ${size / 2} ${size / 2})` })),
    h("b", {}, score));
}

export function kycDots(level = 0) {
  return h("span", { class: "kyc", title: `KYC niveau ${level}/3` }, [1, 2, 3].map((i) => h("i", { class: i <= level ? "on" : "" })));
}
