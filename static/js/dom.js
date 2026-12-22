// Construction du DOM sans innerHTML : tout texte venant de l'API est inséré comme TEXTE,
// jamais interprété comme HTML (protection contre l'injection XSS).

export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  setAttrs(el, attrs);
  append(el, children);
  return el;
}

const SVG_NS = "http://www.w3.org/2000/svg";
export function s(tag, attrs = {}, ...children) {
  const el = document.createElementNS(SVG_NS, tag);
  setAttrs(el, attrs);
  append(el, children);
  return el;
}

function setAttrs(el, attrs) {
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.setAttribute("class", v);
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);   // CSSOM : autorisé par la CSP
    else el.setAttribute(k, v === true ? "" : v);
  }
}

function append(el, children) {
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
}

export function mount(root, ...children) {
  root.replaceChildren(...children.flat(Infinity).filter(Boolean));
}

// ---------------------------------------------------------------- Formats
const NUM = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const amount = (v) => NUM.format(Number(v));
export const money = (v) => `${amount(v)} MAD`;
export const int = (v) => Number(v).toLocaleString("fr-FR");
export const pct = (v) => `${Number(v).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} %`;

const TZ = "Africa/Casablanca";
export const dateTime = (iso) => iso ? new Date(iso).toLocaleString("fr-FR", {
  timeZone: TZ, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—";
export const dateLong = (iso) => iso ? new Date(iso).toLocaleDateString("fr-FR", {
  timeZone: TZ, day: "numeric", month: "long", year: "numeric" }) : "—";
export const time = (iso) => new Date(iso).toLocaleTimeString("fr-FR", { timeZone: TZ, hour: "2-digit", minute: "2-digit" });

export function dayLabel(iso) {
  const key = (d) => d.toLocaleDateString("fr-CA", { timeZone: TZ });
  const d = new Date(iso), today = new Date(), yesterday = new Date(Date.now() - 864e5);
  if (key(d) === key(today)) return "Aujourd'hui";
  if (key(d) === key(yesterday)) return "Hier";
  return d.toLocaleDateString("fr-FR", { timeZone: TZ, weekday: "long", day: "numeric", month: "long" });
}

export function ago(iso) {
  if (!iso) return "—";
  const sec = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  if (sec < 60) return "à l'instant";
  const units = [[86400 * 30, "mois"], [86400, "j"], [3600, "h"], [60, "min"]];
  for (const [n, u] of units) if (sec >= n) return `il y a ${Math.floor(sec / n)} ${u}`;
  return "à l'instant";
}

export function initials(name = "") {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join("");
}

// Animation d'un nombre (compteur) ; respecte « réduire les animations ».
export function countUp(el, to, format = (v) => int(Math.round(v)), duration = 900) {
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduce || !Number.isFinite(to)) { el.textContent = format(to); return; }
  const start = performance.now();
  const step = (now) => {
    const t = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - t, 3);
    el.textContent = format(to * eased);
    if (t < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

export const debounce = (fn, ms = 150) => {
  let t;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
};
