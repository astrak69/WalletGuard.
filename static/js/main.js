import { api, session } from "./api.js";
import { h, mount } from "./dom.js";
import { icon } from "./icons.js";
import { ROLE } from "./labels.js";
import { avatar, skeleton } from "./ui.js";
import { auditView, usersView } from "./views/admin.js";
import { casesView } from "./views/cases.js";
import { clientView } from "./views/client.js";
import { dashboardView } from "./views/dashboard.js";
import { loginView } from "./views/login.js";

// Menus par rôle. L'interface ne fait qu'afficher : les droits sont vérifiés par l'API.
const MENUS = {
  CLIENT: { label: "Mon espace", items: [["wallet", "Portefeuille", "wallet", clientView]] },
  ANALYST: { label: "Lutte anti-fraude", items: [["cases", "Dossiers", "inbox", casesView], ["dashboard", "Vue d'ensemble", "grid", dashboardView]] },
  ADMIN: { label: "Supervision", items: [["dashboard", "Vue d'ensemble", "grid", dashboardView], ["cases", "Dossiers", "inbox", casesView],
                                         ["users", "Utilisateurs", "users", usersView], ["audit", "Journal d'audit", "file", auditView]] },
};

const app = document.getElementById("app");

async function start() {
  window.onhashchange = null;   // pas de navigation tant que la session n'est pas rétablie
  if (!session.get()) return loginView(app, start);
  let user;
  try {
    user = await api("/api/auth/me");
  } catch {
    session.clear();
    return loginView(app, start);
  }
  const menu = MENUS[user.role] || { label: "", items: [] };
  const page = h("main", { class: "page" });
  const nav = h("nav", { "aria-label": "Navigation principale" });

  async function show(key) {
    const entry = menu.items.find(([k]) => k === key) || menu.items[0];
    if (location.hash !== `#${entry[0]}`) history.replaceState(null, "", `#${entry[0]}`);
    for (const b of nav.querySelectorAll(".nav-item")) b.classList.toggle("active", b.dataset.key === entry[0]);
    mount(page, h("div", { class: "reveal" }, skeleton(3), skeleton(5)));
    window.scrollTo({ top: 0 });
    try {
      await entry[3](page, user);
    } catch (e) {
      mount(page, h("div", { class: "card card-pad form-error" }, icon("alert"), h("span", {}, e.message)));
    }
  }

  mount(nav, h("div", { class: "nav-label" }, menu.label),
    menu.items.map(([key, label, ic]) => h("button", { class: "nav-item", "data-key": key, type: "button", title: label,
                                                       onclick: () => show(key) }, icon(ic), h("span", {}, label))));
  const logout = () => { session.clear(); history.replaceState(null, "", location.pathname); start(); };

  mount(app, h("div", { class: "shell" },
    h("aside", { class: "sidebar" },
      h("div", { class: "brand" }, h("span", { class: "brand-mark" }, icon("shield-check", { size: 20 })),
        h("div", {}, h("div", { class: "brand-name" }, "WalletGuard"), h("div", { class: "brand-sub" }, "Fraud intelligence"))),
      nav,
      h("div", { class: "sidebar-foot" },
        h("div", { class: "env-card" }, h("div", { class: "row" }, h("span", { class: "live-dot" }), "Environnement de démonstration"),
          h("div", { style: { color: "var(--ink-muted)", marginTop: "4px" } }, "MongoDB · Neo4j · FastAPI")),
        h("div", { class: "user-card" }, avatar(user.full_name),
          h("div", { class: "who grow" }, h("div", { class: "name" }, user.full_name), h("div", { class: "role" }, ROLE[user.role])),
          h("button", { class: "icon-btn", type: "button", title: "Se déconnecter", "aria-label": "Se déconnecter", onclick: logout }, icon("logout"))))),
    h("div", { class: "main" }, page)));

  window.onhashchange = () => show(location.hash.slice(1));
  await show(location.hash.slice(1));
}

start();
