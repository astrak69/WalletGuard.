import { api } from "../api.js";
import { pointsBySource, reasonsGrouped, scoreComposition } from "../components.js";
import { amount, countUp, dateLong, dayLabel, h, money, mount, time } from "../dom.js";
import { icon } from "../icons.js";
import { SOURCE, TYPE, TYPE_ICON, txStatus } from "../labels.js";
import { emptyState, field, input, openDrawer, pill, radialGauge, riskTone, segmented, select, tile } from "../ui.js";

const NEW_DEVICE = "__new__";
const TYPE_OPTIONS = [["TRANSFER", "Transfert", "arrow-up-right"], ["PAYMENT", "Paiement", "bag"],
                      ["TOPUP", "Recharge", "plus"], ["WITHDRAWAL", "Retrait", "banknote"]];
const SUBMIT_LABEL = { TRANSFER: "Envoyer", PAYMENT: "Payer", TOPUP: "Recharger", WITHDRAWAL: "Retirer" };
const OUTGOING = new Set(["TRANSFER", "PAYMENT", "WITHDRAWAL"]);
const ENGINE_HINT = { RULE: "Montant, heure, vélocité, distance, appareil", MODEL: "Écart au comportement normal du client",
                      GRAPH: "Appareils partagés, mules, proximité d'un fraudeur, cycles" };

export async function clientView(root, user) {
  const [ref, initialWallet] = await Promise.all([api("/api/wallet/reference-data"), api("/api/wallet")]);
  let wallet = initialWallet;
  let txs = await api("/api/wallet/transactions?limit=40");

  const col1 = h("div", { class: "stack" });
  const feedCard = h("div", { class: "card" });
  const col3 = h("div", { class: "stack col-3" });

  // ---------------------------------------------------------------- Colonne 1 : carte, actions, plafond
  function renderWallet() {
    const balance = h("span", {}, "0,00");
    const day = (d) => new Date(d).toLocaleDateString("fr-CA", { timeZone: "Africa/Casablanca" });
    const today = day(Date.now());
    const spent = txs.filter((t) => !t.incoming && OUTGOING.has(t.type) && t.status === "COMPLETED" && day(t.created_at) === today)
      .reduce((a, t) => a + Number(t.amount), 0);
    const daily = Number(wallet.limits.daily);
    const bar = h("i", { style: { width: "0%" } });
    mount(col1,
      h("div", { class: "wallet-card" },
        h("div", { class: "top" }, h("div", { class: "logo" }, icon("shield-check", { size: 18 }), "WalletGuard"),
          h("span", { class: "pill glass" }, wallet.status === "ACTIVE" ? "Actif" : "Gelé")),
        h("div", { class: "chip-gold" }),
        h("div", { class: "bal-label" }, "Solde disponible"),
        h("div", { class: "balance" }, balance, h("small", {}, "MAD")),
        h("div", { class: "bottom" },
          h("div", {}, h("div", { class: "holder" }, wallet.owner), h("div", { class: "mono", style: { marginTop: "3px" } }, wallet.wallet_number)),
          h("div", { class: "right" }, h("div", {}, "Par opération"),
            h("div", { style: { color: "#fff", fontWeight: 600 } }, money(wallet.limits.per_transaction))))),
      h("div", { class: "quick" }, TYPE_OPTIONS.map(([type, label, ic]) =>
        h("button", { type: "button", onclick: () => openOperation(type) }, tile(ic, TYPE_ICON[type][1], 18), label))),
      h("div", { class: "card card-pad" },
        h("div", { class: "spread" }, h("span", { class: "label" }, "Dépenses du jour"), h("span", { class: "small faint" }, `Plafond ${money(daily)}`)),
        h("div", { class: "row", style: { margin: "8px 0 10px", alignItems: "baseline" } },
          h("span", { style: { fontSize: "22px", fontWeight: 700 } }, amount(spent)), h("span", { class: "faint" }, "MAD")),
        h("div", { class: "progress" }, bar)));
    countUp(balance, Number(wallet.balance), amount);
    requestAnimationFrame(() => requestAnimationFrame(() => { bar.style.width = `${Math.min(100, (100 * spent) / daily)}%`; }));
  }

  // ---------------------------------------------------------------- Colonne 2 : activité
  function describe(t) {
    if (t.incoming) return [`Reçu de ${t.from_name || t.from_wallet}`, TYPE_ICON.INCOMING];
    const title = { TRANSFER: `À ${t.to_name || t.to_wallet}`, PAYMENT: t.merchant || "Paiement",
                    TOPUP: "Recharge par carte", WITHDRAWAL: "Retrait d'espèces" }[t.type];
    return [title, TYPE_ICON[t.type]];
  }
  function renderFeed() {
    if (!txs.length) {
      mount(feedCard, h("div", { class: "card-head" }, h("h2", {}, "Activité")),
        emptyState("activity", "Aucune opération", "Vos opérations apparaîtront ici."));
      return;
    }
    const groups = [];
    for (const t of txs) {
      const label = dayLabel(t.created_at);
      if (!groups.length || groups.at(-1).label !== label) groups.push({ label, items: [] });
      groups.at(-1).items.push(t);
    }
    mount(feedCard,
      h("div", { class: "card-head" }, h("h2", {}, icon("activity", { size: 17 }), "Activité récente"),
        h("span", { class: "hint" }, `${txs.length} dernières opérations`)),
      h("div", { style: { padding: "4px 0 10px" } }, groups.map((g) => [
        h("div", { class: "feed-day" }, g.label),
        g.items.map((t) => {
          const [title, [ic, tone]] = describe(t);
          const done = t.status === "COMPLETED";
          const plus = t.incoming || t.type === "TOPUP";
          return h("div", { class: "feed-item" }, tile(ic, tone, 18),
            h("div", { class: "grow" }, h("div", { class: "t" }, title),
              h("div", { class: "s" }, [time(t.created_at), t.city, TYPE[t.type], t.reference].filter(Boolean).join(" · "))),
            h("div", { style: { display: "flex", flexDirection: "column", alignItems: "flex-end", gap: "4px" } },
              h("div", { class: `amt ${!done ? "void" : plus ? "in" : ""}` }, `${done ? (plus ? "+ " : "− ") : ""}${money(t.amount)}`),
              !done ? txStatus(t.status) : (!t.incoming && t.score >= 40 ? pill(`Risque ${t.score}`, riskTone(t.score)) : null)));
        })])));
  }

  // ---------------------------------------------------------------- Colonne 3 : sécurité
  function renderSecurity() {
    mount(col3,
      h("div", { class: "card" }, h("div", { class: "card-head" }, h("h2", {}, icon("phone", { size: 17 }), "Appareils")),
        h("div", { class: "card-body" }, (wallet.devices || []).map((d) => h("div", { class: "list-row" },
          tile("phone", d.trusted ? "good" : "warn", 16),
          h("div", { class: "grow" }, h("div", { class: "strong" }, d.model), h("div", { class: "mono faint" }, d.device_id)),
          pill(d.trusted ? "Confirmé" : "À confirmer", d.trusted ? "good" : "warn"))))),
      h("div", { class: "card" }, h("div", { class: "card-head" }, h("h2", {}, icon("card", { size: 17 }), "Moyens de paiement")),
        h("div", { class: "card-body" }, (wallet.payment_methods || []).map((pm) => h("div", { class: "list-row" },
          tile("card", "brand", 16), h("div", { class: "grow" }, h("div", { class: "strong" }, pm.label)),
          h("span", { class: "mono" }, `•••• ${pm.last4}`))),
          h("div", { class: "row small faint", style: { marginTop: "10px", alignItems: "flex-start" } }, icon("lock", { size: 14 }),
            h("span", {}, "Numéros chiffrés (AES-256-GCM) : seuls les 4 derniers chiffres sont visibles.")))),
      h("div", { class: "card card-pad" },
        h("div", { class: "row", style: { marginBottom: "14px" } }, tile("shield-check", "good", 18),
          h("div", {}, h("div", { class: "strong" }, "Protection active"), h("div", { class: "small faint" }, "Chaque opération est analysée avant exécution"))),
        h("div", { class: "protect" }, Object.values(SOURCE).map((src) =>
          h("div", {}, h("span", { style: { color: src.color } }, icon(src.icon, { size: 16 })), src.label)))));
  }

  async function refresh() {
    [wallet, txs] = await Promise.all([api("/api/wallet"), api("/api/wallet/transactions?limit=40")]);
    renderWallet(); renderFeed(); renderSecurity();
  }

  // ---------------------------------------------------------------- Panneau « Nouvelle opération »
  function openOperation(initialType = "TRANSFER") {
    const state = { type: initialType, amount: "", to: "", merchant: ref.merchants[0]?.merchant_code,
                    device: wallet.devices[0]?.device_id || NEW_DEVICE, city: wallet.home_city || "Casablanca", error: null };
    let dirty = false;
    openDrawer("Nouvelle opération", (d) => renderForm(d), () => { if (dirty) refresh(); });

    function renderForm(d) {
      d.setTitle("Nouvelle opération");
      const amountInput = h("input", { class: "amount-input", type: "number", min: "0.01", step: "0.01", inputmode: "decimal",
                                       placeholder: "0,00", value: state.amount, "aria-label": "Montant en dirhams" });
      const submit = h("button", { class: "btn btn-primary btn-lg", type: "submit", form: "op-form" });
      const syncSubmit = () => {
        const v = Number(state.amount);
        mount(submit, icon("send", { size: 17 }), v > 0 ? `${SUBMIT_LABEL[state.type]} ${money(v)}` : SUBMIT_LABEL[state.type]);
        submit.disabled = !(v > 0);
      };
      amountInput.addEventListener("input", () => { state.amount = amountInput.value; syncSubmit(); });

      const target = h("div", { style: { marginTop: "18px" } });
      const renderTarget = () => {
        if (state.type === "TRANSFER") {
          const wrap = input({ value: state.to, placeholder: "MW-000009", pattern: "MW-\\d{6}", required: true, autocomplete: "off",
                               oninput: (e) => { state.to = e.target.value.toUpperCase(); } }, "user");
          mount(target, field("Portefeuille du bénéficiaire", wrap, "Numéro au format MW-000000"));
        } else if (state.type === "PAYMENT") {
          mount(target, field("Commerçant", select(ref.merchants.map((m) => [m.merchant_code, `${m.name} · ${m.city}`]), state.merchant,
            { onchange: (e) => { state.merchant = e.target.value; } })));
        } else {
          const card = wallet.payment_methods?.find((p) => p.type === "CARD");
          mount(target, h("div", { class: "row small muted", style: { padding: "12px 14px", borderRadius: "12px", background: "var(--surface-2)", border: "1px solid var(--border)", alignItems: "flex-start" } },
            icon(state.type === "TOPUP" ? "card" : "banknote", { size: 16 }),
            h("span", {}, state.type === "TOPUP"
              ? `Depuis votre carte •••• ${card?.last4 || "—"} : le numéro n'est déchiffré que le temps de l'autorisation.`
              : "Retrait en espèces auprès d'un agent partenaire.")));
        }
      };
      renderTarget();

      const deviceSel = select([...wallet.devices.map((x) => [x.device_id, `${x.model}${x.trusted ? "" : " (non confirmé)"}`]),
                                [NEW_DEVICE, "Nouveau téléphone"]], state.device, { onchange: (e) => { state.device = e.target.value; } });
      const citySel = select(ref.cities.map((c) => [c, c]), state.city, { onchange: (e) => { state.city = e.target.value; } });

      mount(d.body, h("form", { id: "op-form", onsubmit: (e) => { e.preventDefault(); analyse(d); } },
        segmented(TYPE_OPTIONS, state.type, (v) => { state.type = v; renderTarget(); syncSubmit(); }, { block: true }),
        h("div", { class: "amount-box", style: { marginTop: "18px" } },
          h("div", { class: "cur" }, "Montant en dirhams (MAD)"), amountInput,
          h("div", { class: "quick-amounts" }, [100, 500, 1000, 2500].map((v) =>
            h("button", { type: "button", onclick: () => { state.amount = String(v); amountInput.value = v; syncSubmit(); } }, v.toLocaleString("fr-FR")))),
          h("div", { class: "xs faint", style: { marginTop: "10px" } }, `Solde disponible : ${money(wallet.balance)}`)),
        target,
        h("div", { class: "sim" },
          h("div", { class: "sim-title" }, icon("cpu", { size: 15 }), "Contexte de l'appareil — simulation de démonstration"),
          h("div", { class: "grid-2" }, field("Appareil", deviceSel), field("Position", citySel)),
          h("p", { class: "xs faint", style: { marginTop: "10px" } },
            "Sur un vrai téléphone, l'identifiant de l'appareil et la position GPS sont fournis par l'application.")),
        state.error ? h("div", { class: "form-error" }, icon("alert", { size: 17 }), h("span", {}, state.error)) : null));
      mount(d.foot, submit);
      syncSubmit();
      setTimeout(() => amountInput.focus(), 60);
    }

    async function analyse(d) {
      const newDevice = state.device === NEW_DEVICE;
      const body = {
        type: state.type, amount: state.amount, city: state.city,
        device_id: newDevice ? `DEV-WEB-${Math.random().toString(36).slice(2, 8).toUpperCase()}` : state.device,
        device_model: newDevice ? "Téléphone inconnu" : "Appareil connu",
      };
      if (state.type === "TRANSFER") body.to_wallet = state.to.trim();
      if (state.type === "PAYMENT") body.merchant_code = state.merchant;

      d.setTitle("Analyse de risque");
      const engines = Object.entries(SOURCE).map(([key, src]) => {
        const st = h("span", { class: "state" }, h("span", { class: "spinner" }), "Analyse…");
        const el = h("div", { class: "engine" },
          h("span", { class: "tile-icon", style: { background: "var(--surface-3)", color: src.color } }, icon(src.icon, { size: 17 })),
          h("div", {}, h("div", { class: "strong" }, src.label), h("div", { class: "xs faint" }, ENGINE_HINT[key])), st);
        return { key, el, st };
      });
      const result = h("div");
      mount(d.body, h("div", { class: "eyebrow" }, `${TYPE[state.type]} · ${money(state.amount)}`),
        h("p", { class: "muted", style: { marginBottom: "14px" } }, "Trois moteurs évaluent l'opération avant toute exécution."),
        engines.map((e) => e.el), result);
      mount(d.foot, h("button", { class: "btn btn-lg", type: "button", disabled: true }, h("span", { class: "spinner" }), "Analyse en cours…"));

      const t0 = performance.now();
      let r;
      try {
        r = await api("/api/wallet/operations", { method: "POST", body });
      } catch (e) {
        state.error = e.message;
        renderForm(d);
        return;
      }
      const ms = Math.round(performance.now() - t0);
      state.error = null;
      dirty = true;

      // Révélation progressive des résultats RÉELS de chaque moteur (le temps mesuré est affiché plus bas).
      const pts = pointsBySource(r.reasons);
      for (const [i, e] of engines.entries()) {
        await new Promise((res) => setTimeout(res, i ? 260 : 120));
        e.el.classList.add("done");
        const off = e.key === "GRAPH" && !r.graph_available;
        mount(e.st, icon(off ? "alert" : "check", { size: 15 }), off ? "Indisponible" : pts[e.key] ? `+${pts[e.key]} pts` : "Aucun signal");
      }
      await new Promise((res) => setTimeout(res, 200));

      const [tone, ic, title, text] = {
        APPROVE: ["good", "check-circle", "Opération acceptée", `Exécutée immédiatement. Nouveau solde : ${money(r.balance)}.`],
        REVIEW: ["warn", "clock", "Vérification en cours", `Aucun montant n'a été débité : un analyste examine l'opération (dossier ${r.case_number}).`],
        BLOCK: ["crit", "shield-alert", "Opération bloquée", `Par sécurité, l'opération n'a pas été exécutée (dossier ${r.case_number}).`],
      }[r.decision];
      mount(result,
        h("div", { style: { display: "grid", placeItems: "center", marginTop: "22px" } }, radialGauge(r.score, { label: "score de risque" })),
        h("div", { class: `verdict ${tone}` }, icon(ic, { size: 22 }), h("div", {}, h("b", {}, title), h("p", {}, text))),
        scoreComposition(r.reasons),
        h("div", { style: { marginTop: "16px" } }, reasonsGrouped(r.reasons)),
        h("div", { class: "meta-grid" },
          h("div", { class: "meta" }, h("div", { class: "k" }, "Référence"), h("div", { class: "v mono" }, r.reference)),
          h("div", { class: "meta" }, h("div", { class: "k" }, "Temps de réponse mesuré"), h("div", { class: "v" }, `${ms} ms`)),
          h("div", { class: "meta" }, h("div", { class: "k" }, "Anomalie (Isolation Forest)"), h("div", { class: "v" }, Number(r.anomaly_score).toFixed(2))),
          h("div", { class: "meta" }, h("div", { class: "k" }, "Graphe Neo4j"), h("div", { class: "v" }, r.graph_available ? "Consulté" : "Indisponible (mode dégradé)"))));
      mount(d.foot,
        h("button", { class: "btn btn-lg", type: "button", onclick: () => { state.amount = ""; renderForm(d); } }, icon("plus", { size: 17 }), "Nouvelle opération"),
        h("button", { class: "btn btn-primary btn-lg", type: "button", onclick: () => d.close() }, "Terminé"));
    }
  }

  // ---------------------------------------------------------------- Page
  const firstName = (wallet.owner || user.full_name).split(" ")[0];
  mount(root, h("div", { class: "reveal" },
    h("div", { class: "page-head" },
      h("div", {}, h("div", { class: "eyebrow" }, dateLong(new Date().toISOString())),
        h("h1", {}, `Bonjour, ${firstName}`),
        h("p", { class: "sub" }, "Votre portefeuille est protégé par une analyse de risque en temps réel.")),
      h("button", { class: "btn btn-primary btn-lg", type: "button", onclick: () => openOperation("TRANSFER") }, icon("send", { size: 17 }), "Nouvelle opération")),
    h("div", { class: "client-grid" }, col1, feedCard, col3)));
  renderWallet(); renderFeed(); renderSecurity();
}
