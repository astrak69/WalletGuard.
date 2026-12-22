import { api } from "../api.js";
import { ago, dateTime, h, money, mount } from "../dom.js";
import { icon } from "../icons.js";
import { accountStatus, AUDIT, ROLE } from "../labels.js";
import { avatar, confirmDialog, emptyState, input, kycDots, pill, segmented, select, tile, toast } from "../ui.js";

// ------------------------------------------------------------------------------------
// Utilisateurs
// ------------------------------------------------------------------------------------
export async function usersView(root, me) {
  let users = [];
  let role = "";
  let status = "";
  let query = "";
  const body = h("div", { class: "table-wrap" });
  const sub = h("p", { class: "sub" });

  const roleOptions = () => [["", "Tous", null, users.length], ["CLIENT", "Clients", null, users.filter((u) => u.role === "CLIENT").length],
                             ["ANALYST", "Analystes", null, users.filter((u) => u.role === "ANALYST").length],
                             ["ADMIN", "Admins", null, users.filter((u) => u.role === "ADMIN").length]];
  const seg = segmented([], role, (v) => { role = v; render(); });
  const statusSel = select([["", "Tous les statuts"], ["ACTIVE", "Actifs"], ["LOCKED", "Verrouillés"], ["SUSPENDED", "Suspendus"]], "",
    { style: { width: "170px" }, onchange: (e) => { status = e.target.value; render(); } });
  const search = input({ type: "search", placeholder: "Nom, e-mail, code…", "aria-label": "Rechercher un utilisateur",
                         oninput: (e) => { query = e.target.value.toLowerCase(); render(); } }, "search");

  async function act(u, action) {
    const unlock = action === "unlock";
    const ok = await confirmDialog({
      title: unlock ? `Déverrouiller ${u.full_name} ?` : `Suspendre ${u.full_name} ?`,
      message: unlock ? "Le compte redevient actif et le compteur d'échecs est remis à zéro."
                      : "Le compte est suspendu et son portefeuille gelé : aucune opération ne sera possible.",
      confirmLabel: unlock ? "Déverrouiller" : "Suspendre", tone: unlock ? "brand" : "danger", iconName: unlock ? "unlock" : "ban",
    });
    if (!ok) return;
    try {
      await api(`/api/admin/users/${u.user_code}/${action}`, { method: "POST" });
      toast(unlock ? `${u.user_code} déverrouillé` : `${u.user_code} suspendu, portefeuille gelé`, unlock ? "good" : "warn");
      await load();
    } catch (e) {
      toast(e.message, "crit");
    }
  }

  function render() {
    const rows = users.filter((u) => (!role || u.role === role) && (!status || u.status === status))
      .filter((u) => !query || [u.full_name, u.email, u.user_code, u.wallet?.wallet_number].some((v) => (v || "").toLowerCase().includes(query)));
    if (!rows.length) { mount(body, emptyState("users", "Aucun compte", "Aucun utilisateur ne correspond aux filtres.")); return; }
    mount(body, h("table", { class: "table" },
      h("thead", {}, h("tr", {}, ["Utilisateur", "Rôle", "Statut", "KYC", "Échecs", "Portefeuille", "Connexion", ""].map((c, i) =>
        h("th", { class: i === 4 ? "num" : "" }, c)))),
      h("tbody", {}, rows.map((u) => h("tr", {},
        h("td", {}, h("div", { class: "cell-user" }, avatar(u.full_name), h("div", {}, h("div", { class: "t" }, u.full_name, h("span", { class: "mono faint xs", style: { marginLeft: "7px", fontWeight: 500 } }, u.user_code)),
          h("div", { class: "s" }, u.email)))),
        h("td", {}, pill(ROLE[u.role], u.role === "ADMIN" ? "brand" : u.role === "ANALYST" ? "info" : "", "no-dot")),
        h("td", {}, accountStatus(u.status)),
        h("td", {}, u.kyc_level !== undefined && u.kyc_level !== null ? kycDots(u.kyc_level) : h("span", { class: "faint" }, "—")),
        h("td", { class: "num" }, u.failed_login_attempts ? h("b", { style: { color: "var(--crit-text)" } }, u.failed_login_attempts) : h("span", { class: "faint" }, "0")),
        h("td", {}, u.wallet ? h("div", {}, h("div", { class: "row" }, h("span", { class: "mono" }, u.wallet.wallet_number), u.wallet.status !== "ACTIVE" ? accountStatus(u.wallet.status) : null),
          h("div", { class: "small faint" }, money(u.wallet.balance))) : h("span", { class: "faint" }, "—")),
        h("td", { class: "small nowrap", title: dateTime(u.last_login_at) }, u.last_login_at ? ago(u.last_login_at) : h("span", { class: "faint" }, "Jamais")),
        h("td", { class: "nowrap" }, u.user_code === me.user_code ? h("span", { class: "small faint" }, "Vous") : h("div", { class: "row", style: { justifyContent: "flex-end" } },
          u.status === "LOCKED" ? h("button", { class: "icon-btn", type: "button", title: "Déverrouiller le compte", "aria-label": `Déverrouiller ${u.full_name}`,
                                            onclick: () => act(u, "unlock") }, icon("unlock", { size: 16 })) : null,
          ["ACTIVE", "LOCKED"].includes(u.status) ? h("button", { class: "icon-btn danger", type: "button", title: "Suspendre le compte et geler le portefeuille",
                                                                  "aria-label": `Suspendre ${u.full_name}`, onclick: () => act(u, "suspend") }, icon("ban", { size: 16 })) : null)))))));
  }

  async function load() {
    users = await api("/api/admin/users");
    seg.setOptions(roleOptions());
    const locked = users.filter((u) => u.status === "LOCKED").length, suspended = users.filter((u) => u.status === "SUSPENDED").length;
    sub.textContent = `${users.length} comptes · ${locked} verrouillé(s) · ${suspended} suspendu(s)`;
    render();
  }

  mount(root, h("div", { class: "reveal" },
    h("div", { class: "page-head" }, h("div", {}, h("div", { class: "eyebrow" }, "Administration"), h("h1", {}, "Utilisateurs"), sub)),
    h("div", { class: "card" }, h("div", { class: "toolbar" }, search, seg, statusSel), body)));
  await load();
}

// ------------------------------------------------------------------------------------
// Journal d'audit
// ------------------------------------------------------------------------------------
export async function auditView(root) {
  let rows = [];
  let action = "";
  let result = "";
  let query = "";
  const body = h("div", { class: "table-wrap" });

  const actionSel = select([["", "Toutes les actions"], ...Object.entries(AUDIT).map(([k, [label]]) => [k, label])], "",
    { style: { width: "220px" }, onchange: async (e) => { action = e.target.value; await load(); } });
  const seg = segmented([["", "Tous"], ["ok", "Succès"], ["ko", "Échecs"]], "", (v) => { result = v; render(); });
  const search = input({ type: "search", placeholder: "E-mail, IP, référence…", "aria-label": "Rechercher dans le journal",
                         oninput: (e) => { query = e.target.value.toLowerCase(); render(); } }, "search");

  function render() {
    const list = rows.filter((r) => !result || (result === "ok" ? r.success : !r.success))
      .filter((r) => !query || [r.email, r.ip, r.action, JSON.stringify(r.details || {})].some((v) => (v || "").toLowerCase().includes(query)));
    if (!list.length) { mount(body, emptyState("file", "Aucun événement", "Aucune entrée ne correspond aux filtres.")); return; }
    mount(body, h("table", { class: "table" },
      h("thead", {}, h("tr", {}, ["Événement", "Acteur", "Adresse IP", "Détails", "Résultat", "Date"].map((c) => h("th", {}, c)))),
      h("tbody", {}, list.map((r) => {
        const [label, ic, tone] = AUDIT[r.action] || [r.action, "info", "neutral"];
        const details = Object.entries(r.details || {});
        return h("tr", {},
          h("td", {}, h("div", { class: "audit-action" }, tile(ic, tone, 15), h("div", {}, h("div", { class: "strong" }, label), h("div", { class: "mono faint xs" }, r.action)))),
          h("td", {}, r.email ? h("div", {}, h("div", {}, r.email), h("div", { class: "small faint" }, ROLE[r.role] || "Inconnu")) : h("span", { class: "faint" }, "—")),
          h("td", { class: "mono" }, r.ip || "—"),
          h("td", {}, details.length ? h("div", { class: "kvs" }, details.map(([k, v]) => h("span", {}, `${k}: `, h("b", {}, String(v))))) : h("span", { class: "faint" }, "—")),
          h("td", {}, pill(r.success ? "Succès" : "Échec", r.success ? "good" : "crit")),
          h("td", { class: "small nowrap", title: dateTime(r.timestamp) }, h("div", {}, ago(r.timestamp)), h("div", { class: "faint xs" }, dateTime(r.timestamp))));
      }))));
  }

  async function load() {
    rows = await api(`/api/admin/audit?limit=200${action ? `&action=${action}` : ""}`);
    render();
  }

  mount(root, h("div", { class: "reveal" },
    h("div", { class: "page-head" }, h("div", {}, h("div", { class: "eyebrow" }, "Administration"), h("h1", {}, "Journal d'audit"),
      h("p", { class: "sub" }, "Collection audit_logs : connexions, opérations, décisions des analystes et actions d'administration."))),
    h("div", { class: "card" }, h("div", { class: "toolbar" }, search, actionSel, seg), body)));
  await load();
}
