import { api } from "../api.js";
import { networkGraph, reasonsGrouped, scoreComposition } from "../components.js";
import { ago, dateLong, dateTime, h, money, mount } from "../dom.js";
import { icon } from "../icons.js";
import { accountStatus, caseStatus, decision, priority, REASON, TYPE, TYPE_ICON, txStatus } from "../labels.js";
import { avatar, emptyState, field, formDialog, input, kycDots, pill, radialGauge, riskTone, scoreRing,
         segmented, tile, toast, toggle } from "../ui.js";

const CLOSED = new Set(["CONFIRMED_FRAUD", "FALSE_POSITIVE"]);
const NOTE_ACTION = {
  OPENED: ["Ouverture automatique", "zap", "brand"], ASSIGNED: ["Prise en charge", "user-check", "info"],
  NOTE: ["Note d'enquête", "note", "neutral"], CONFIRMED_FRAUD: ["Clôture : fraude confirmée", "shield-alert", "crit"],
  FALSE_POSITIVE: ["Clôture : faux positif", "check-circle", "good"],
};

export async function casesView(root, user) {
  let all = [];
  let filter = "ACTIVE";
  let query = "";
  let selected = null;

  const list = h("div", { class: "queue-list" });
  const detail = h("div", { class: "detail-pane" });
  const counts = () => ({
    ACTIVE: all.filter((c) => !CLOSED.has(c.status)).length,
    IN_REVIEW: all.filter((c) => c.status === "IN_REVIEW").length,
    CLOSED: all.filter((c) => CLOSED.has(c.status)).length,
  });
  const filterOptions = () => { const n = counts(); return [["ACTIVE", "À traiter", null, n.ACTIVE],
                                                            ["IN_REVIEW", "En cours", null, n.IN_REVIEW], ["CLOSED", "Clôturés", null, n.CLOSED]]; };
  const seg = segmented(filterOptions(), filter, (v) => { filter = v; renderList(); }, { block: true });
  const search = input({ type: "search", placeholder: "Client, dossier, référence…", "aria-label": "Rechercher un dossier",
                         oninput: (e) => { query = e.target.value.toLowerCase(); renderList(); } }, "search");

  function visible() {
    return all.filter((c) => (filter === "ACTIVE" ? !CLOSED.has(c.status) : filter === "CLOSED" ? CLOSED.has(c.status) : c.status === filter))
      .filter((c) => !query || [c.case_number, c.client?.full_name, c.client?.user_code, c.tx?.reference]
        .some((v) => (v || "").toLowerCase().includes(query)));
  }

  function renderList() {
    const items = visible();
    if (!items.length) {
      mount(list, emptyState("check-circle", "Rien à afficher", filter === "ACTIVE" ? "Aucun dossier en attente : bon travail." : "Aucun dossier ne correspond."));
      return;
    }
    mount(list, items.map((c) => {
      const codes = c.reason_codes || [];
      return h("button", { type: "button", class: `case-item p-${c.priority} ${c.case_number === selected ? "active" : ""}`,
                           onclick: () => select(c.case_number) },
        h("div", { class: "l1" }, h("span", { class: "mono" }, c.case_number), "·", h("span", {}, ago(c.opened_at))),
        h("div", { class: "l2" }, c.client?.full_name || "—"),
        h("div", { class: "l3" }, `${TYPE[c.tx?.type] || ""} · ${c.tx ? money(c.tx.amount) : ""}`),
        h("div", { class: "side" }, scoreRing(c.score), caseStatus(c.status)),
        h("div", { class: "l4" }, codes.slice(0, 2).map((r) => h("span", { class: "chip" }, REASON[r] || r)),
          codes.length > 2 ? h("span", { class: "chip" }, `+${codes.length - 2}`) : null));
    }));
  }

  async function loadList() {
    all = await api("/api/cases");
    seg.setOptions(filterOptions());
    renderList();
  }

  async function select(caseNumber) {
    selected = caseNumber;
    renderList();
    mount(detail, h("div", { class: "card card-pad" }, h("div", { class: "skeleton sk-line", style: { width: "30%" } }),
      h("div", { class: "skeleton sk-block", style: { marginTop: "14px" } })));
    await loadDetail();
  }

  async function act(path, body, message) {
    try {
      await api(`/api/cases/${selected}/${path}`, { method: "POST", body });
    } catch (e) {
      toast(e.message, "crit");
      return false;
    }
    toast(message, "good");
    loadList().then(loadDetail).catch((e) => toast(e.message, "crit"));   // rafraîchissement sans bloquer la modale
    return true;
  }

  function resolveDialog() {
    let resolution = "CONFIRMED_FRAUD";
    const comment = h("textarea", { class: "textarea", maxlength: 1000, required: true, placeholder: "Ex. : le client confirme ne pas être à l'origine de l'opération." });
    const freeze = toggle("Geler le portefeuille et suspendre le compte du client");
    const cards = h("div", { class: "option-cards" });
    const renderCards = () => {
      mount(cards, [["CONFIRMED_FRAUD", "crit", "shield-alert", "Fraude confirmée", "L'opération est rejetée définitivement et étiquetée comme fraude."],
                    ["FALSE_POSITIVE", "good", "check-circle", "Faux positif", "L'opération légitime est exécutée maintenant (débit et crédit)."]]
        .map(([v, tone, ic, t, d]) => h("button", { type: "button", class: `option-card ${tone} ${resolution === v ? "active" : ""}`,
                                                   onclick: () => { resolution = v; renderCards(); } },
          tile(ic, tone, 18), h("div", {}, h("b", {}, t), h("span", {}, d)))));
      freeze.el.classList.toggle("hidden", resolution !== "CONFIRMED_FRAUD");
    };
    renderCards();
    formDialog({
      title: `Clôturer le dossier ${selected}`, message: "La décision est définitive et tracée dans le journal d'audit.",
      iconName: "shield-check", tone: "brand", confirmLabel: "Enregistrer la décision",
      body: h("div", { class: "stack", style: { gap: "14px" } }, cards, field("Justification", comment), freeze.el),
      onSubmit: async () => {
        if (!comment.value.trim()) { comment.focus(); return false; }
        return act("resolve", { resolution, comment: comment.value.trim(),
                                freeze_wallet: resolution === "CONFIRMED_FRAUD" && freeze.box.checked }, "Décision enregistrée");
      },
    });
  }

  function headActions(d) {
    const c = d.case;
    if (c.status === "OPEN" && user.role === "ANALYST") {
      return h("button", { class: "btn btn-primary", type: "button", onclick: () => act("assign", undefined, "Dossier pris en charge") },
        icon("user-check", { size: 16 }), "Prendre en charge");
    }
    if (c.status === "IN_REVIEW" && d.can_act) {
      return h("button", { class: "btn btn-primary", type: "button", onclick: resolveDialog }, icon("shield-check", { size: 16 }), "Clôturer le dossier");
    }
    return null;
  }

  async function loadDetail() {
    if (!selected) return;
    const d = await api(`/api/cases/${selected}`);
    const { case: c, transaction: t, client, wallet } = d;
    const graphBox = h("div", { class: "graph-stage", style: { display: "grid", placeItems: "center", color: "var(--ink-muted)" } },
      h("div", { class: "row" }, h("span", { class: "spinner" }), "Interrogation du graphe Neo4j…"));
    const [txIcon, txTone] = TYPE_ICON[t.type];
    const target = d.counterparty ? `→ ${d.counterparty.full_name}` : d.merchant ? `chez ${d.merchant.name}` : "";
    const analyst = c.notes.find((n) => n.action === "ASSIGNED")?.author;

    const kv = (ic, k, v) => [icon(ic, { size: 16 }), h("span", { class: "k" }, k), h("span", { class: "v" }, v)];
    const noteBox = h("textarea", { class: "textarea", maxlength: 1000, placeholder: "Ajouter une note d'enquête…", style: { minHeight: "70px" } });

    mount(detail, h("div", { class: "reveal" },
      // ---------- En-tête
      h("div", { class: "card" }, h("div", { class: "detail-head" },
        h("div", { class: "row", style: { gap: "14px", alignItems: "flex-start" } }, tile(txIcon, txTone, 20),
          h("div", {},
            h("div", { class: "row small faint" }, h("span", { class: "mono" }, c.case_number), h("span", {}, "·"), h("span", {}, `ouvert ${ago(c.opened_at)}`)),
            h("h2", {}, `${TYPE[t.type]} de ${money(t.amount)} ${target}`),
            h("div", { class: "row wrap", style: { marginTop: "10px" } }, caseStatus(c.status), priority(c.priority), decision(t.fraud.decision),
              analyst ? h("span", { class: "row small muted" }, avatar(analyst, "sm"), analyst) : h("span", { class: "small faint" }, "Non attribué")))),
        headActions(d))),

      h("div", { class: "detail-grid" },
        // ---------- Évaluation du risque
        h("div", { class: "card" },
          h("div", { class: "card-head" }, h("h2", {}, icon("shield", { size: 17 }), "Évaluation du risque"), h("span", { class: "hint" }, t.fraud.engine_version)),
          h("div", { class: "card-body" },
            h("div", { style: { display: "grid", placeItems: "center", marginBottom: "10px" } }, radialGauge(t.fraud.score, { size: 176, label: "score de risque" })),
            scoreComposition(t.fraud.reasons),
            h("div", { class: "divider" }),
            reasonsGrouped(t.fraud.reasons),
            t.fraud.graph_available === false ? h("p", { class: "small faint", style: { marginTop: "10px" } }, "Score calculé sans le graphe (Neo4j indisponible).") : null)),
        // ---------- Opération + client
        h("div", { class: "stack" },
          h("div", { class: "card" }, h("div", { class: "card-head" }, h("h2", {}, icon("file", { size: 17 }), "Opération"), txStatus(t.status)),
            h("div", { class: "card-body kv" },
              kv("hash", "Référence", h("span", { class: "mono" }, t.reference)),
              kv("calendar", "Date", dateTime(t.created_at)),
              kv("pin", "Lieu", h("span", {}, t.context.city, h("span", { class: "faint" }, ` · domicile : ${client.address?.city || "—"}`))),
              kv("phone", "Appareil", h("span", { class: "mono" }, t.context.device_id)),
              kv("globe", "Adresse IP", h("span", { class: "mono" }, t.context.ip || "—")),
              d.counterparty ? kv("user", "Bénéficiaire", h("span", { class: "row wrap" }, d.counterparty.full_name,
                h("span", { class: "mono faint" }, d.counterparty.wallet_number), accountStatus(d.counterparty.status))) : null,
              d.merchant ? kv("store", "Commerçant", `${d.merchant.name} · ${d.merchant.city}`) : null)),
          h("div", { class: "card" }, h("div", { class: "card-head" }, h("h2", {}, icon("user", { size: 17 }), "Client")),
            h("div", { class: "card-body" },
              h("div", { class: "row", style: { gap: "12px", marginBottom: "14px" } }, avatar(client.full_name, "lg"),
                h("div", { class: "grow" }, h("div", { class: "strong", style: { fontSize: "15px" } }, client.full_name),
                  h("div", { class: "small faint" }, `${client.user_code} · client depuis le ${dateLong(client.created_at)}`)),
                accountStatus(client.status)),
              h("div", { class: "kv" },
                kv("shield-check", "Niveau KYC", h("span", { class: "row" }, kycDots(client.kyc_level), h("span", { class: "small faint" }, `${client.kyc_level}/3`))),
                kv("wallet", "Portefeuille", h("span", { class: "row wrap" }, h("span", { class: "mono" }, wallet.wallet_number), money(wallet.balance), accountStatus(wallet.status))),
                kv("phone", "Appareils", h("span", { class: "row wrap" }, (client.devices || []).map((x) =>
                  pill(x.model, x.trusted ? "good" : "warn"))))))))),

      // ---------- Graphe
      h("div", { class: "card graph-card", style: { marginTop: "20px" } },
        h("div", { class: "card-head", style: { paddingBottom: "12px" } }, h("h2", {}, icon("graph", { size: 17 }), "Réseau relationnel du client"),
          h("span", { class: "hint" }, "Neo4j · jusqu'à 3 relations · survol pour isoler un voisinage")),
        graphBox),

      // ---------- Activité + journal
      h("div", { class: "detail-grid" },
        h("div", { class: "card" }, h("div", { class: "card-head" }, h("h2", {}, icon("activity", { size: 17 }), "Activité du portefeuille")),
          h("div", { class: "card-body", style: { paddingTop: "8px" } }, d.recent_transactions.map((r) => {
            const [ic, tone] = TYPE_ICON[r.type];
            const score = r.fraud?.score ?? 0;
            return h("div", { class: "list-row" }, tile(ic, tone, 15),
              h("div", { class: "grow" }, h("div", { class: "strong" }, `${TYPE[r.type]} · ${money(r.amount)}`),
                h("div", { class: "small faint" }, `${dateTime(r.created_at)} · ${r.context?.city || ""} · ${r.context?.device_id || ""}`)),
              score >= 40 ? pill(`Risque ${score}`, riskTone(score)) : h("span", { class: "small faint" }, `Score ${score}`));
          }))),
        h("div", { class: "card" }, h("div", { class: "card-head" }, h("h2", {}, icon("clock", { size: 17 }), "Journal du dossier")),
          h("div", { class: "card-body" },
            h("ul", { class: "timeline" }, c.notes.map((n) => {
              const [label, ic, tone] = NOTE_ACTION[n.action] || [n.action, "note", "neutral"];
              return h("li", {}, tile(ic, tone, 15),
                h("div", {}, h("div", { class: "strong" }, label), h("div", { class: "meta-line" }, `${n.author} · ${dateTime(n.created_at)}`),
                  h("div", { class: "txt" }, n.text)));
            })),
            c.status === "IN_REVIEW" && d.can_act ? h("form", { onsubmit: async (e) => {
              e.preventDefault();
              if (noteBox.value.trim()) await act("notes", { text: noteBox.value.trim() }, "Note ajoutée");
            } }, noteBox, h("div", { class: "row", style: { justifyContent: "flex-end", marginTop: "8px" } },
              h("button", { class: "btn btn-sm", type: "submit" }, icon("send", { size: 14 }), "Ajouter la note"))) : null)))));

    try {
      const net = await api(`/api/cases/${selected}/network`);
      graphBox.replaceWith(networkGraph(net, { highlight: [d.counterparty?.wallet_number, t.context.device_id].filter(Boolean),
                                                 width: graphBox.clientWidth }));
    } catch (e) {
      mount(graphBox, h("div", { class: "row" }, icon("alert"), `Graphe indisponible : ${e.message}`));
    }
  }

  mount(root, h("div", { class: "reveal" },
    h("div", { class: "page-head" },
      h("div", {}, h("div", { class: "eyebrow" }, "Lutte anti-fraude"), h("h1", {}, "Dossiers de fraude"),
        h("p", { class: "sub" }, user.role === "ADMIN" ? "Supervision de tous les dossiers." : "Dossiers non attribués et dossiers qui vous sont attribués.")),
      h("button", { class: "btn", type: "button", onclick: async () => { await loadList(); if (selected) await loadDetail(); toast("File actualisée", "info"); } },
        icon("refresh", { size: 16 }), "Actualiser")),
    h("div", { class: "cases-layout" },
      h("div", { class: "card queue" }, h("div", { class: "queue-tools" }, search, seg), list),
      detail)));

  await loadList();
  const first = visible()[0];
  if (first) await select(first.case_number);
  else mount(detail, h("div", { class: "card" }, emptyState("inbox", "Aucun dossier sélectionné", "Choisissez un dossier dans la file.")));
}
