import { api } from "../api.js";
import { dailyChart, sparkline } from "../components.js";
import { countUp, h, int, mount, pct } from "../dom.js";
import { icon } from "../icons.js";
import { caseStatus, REASON, SOURCE } from "../labels.js";
import { tile } from "../ui.js";

const mad = (v) => Number(v).toLocaleString("fr-FR", { maximumFractionDigits: 0 });

function kpi({ label, ic, tone, value, format, unit, sub, spark }) {
  const num = h("span", {}, "0");
  const card = h("div", { class: "card kpi" },
    h("div", { class: "top" }, h("span", { class: "label" }, label), tile(ic, tone, 17)),
    h("div", { class: "value" }, num, unit ? h("small", {}, unit) : null),
    h("div", { class: "sub" }, sub),
    spark || null);
  if (value === null || value === undefined) num.textContent = "—";
  else countUp(num, Number(value), format);
  return card;
}

export async function dashboardView(root) {
  const d = await api("/api/dashboard");
  const k = d.kpis;
  const totalCases = Object.values(d.cases).reduce((a, b) => a + b, 0);
  const maxReason = Math.max(...d.top_reasons.map((r) => r.count), 1);
  const STATUS_COLOR = { OPEN: "var(--warn)", IN_REVIEW: "var(--s1)", CONFIRMED_FRAUD: "var(--crit)", FALSE_POSITIVE: "var(--good)" };

  const reasonBars = d.top_reasons.map((r) => {
    const bar = h("i", { style: { width: "0%", background: SOURCE[r.source]?.color || "var(--s1)" } });
    requestAnimationFrame(() => requestAnimationFrame(() => { bar.style.width = `${(100 * r.count) / maxReason}%`; }));
    return h("div", { class: "hbar" },
      h("span", { class: "name" }, REASON[r.code] || r.code, h("span", { class: `chip src-${r.source}` }, SOURCE[r.source]?.short || r.source)),
      h("span", { class: "n" }, r.count),
      h("div", { class: "track" }, bar));
  });

  mount(root, h("div", { class: "reveal" },
    h("div", { class: "page-head" },
      h("div", {}, h("div", { class: "eyebrow" }, "Supervision"), h("h1", {}, "Vue d'ensemble"),
        h("p", { class: "sub" }, `Activité des ${d.period_days} derniers jours, calculée par agrégation MongoDB.`))),
    h("div", { class: "kpis" },
      kpi({ label: "Opérations", ic: "activity", tone: "brand", value: k.operations, sub: `sur ${d.period_days} jours`,
            spark: sparkline(d.daily.map((x) => x.operations), "#5b5bf6") }),
      kpi({ label: "Volume traité", ic: "wallet", tone: "info", value: Number(k.volume), format: mad, unit: "MAD", sub: "toutes opérations confondues" }),
      kpi({ label: "Alertes", ic: "alert", tone: "warn", value: k.alerts, sub: `${pct(k.alert_rate)} des opérations`,
            spark: sparkline(d.daily.map((x) => x.alerts), "#f47230") }),
      kpi({ label: "Montant protégé", ic: "shield-check", tone: "good", value: Number(k.protected), format: mad, unit: "MAD", sub: "opérations bloquées ou rejetées" }),
      kpi({ label: "Précision des alertes", ic: "check-circle", tone: "brand", value: k.precision, format: (v) => v.toLocaleString("fr-FR", { maximumFractionDigits: 1 }),
            unit: k.precision === null ? "" : "%", sub: "dossiers clôturés confirmés en fraude" })),
    h("div", { class: "dash-grid" },
      h("div", { class: "stack" },
        h("div", { class: "card" },
          h("div", { class: "card-head" }, h("h2", {}, icon("trend", { size: 17 }), "Opérations et alertes par jour"), h("span", { class: "hint" }, "Survolez une barre pour le détail")),
          h("div", { class: "card-body" }, dailyChart(d.daily))),
        h("div", { class: "card" },
          h("div", { class: "card-head" }, h("h2", {}, icon("rules", { size: 17 }), "Motifs d'alerte les plus fréquents")),
          h("div", { class: "card-body" }, reasonBars,
            h("div", { class: "legend", style: { marginTop: "12px" } }, Object.values(SOURCE).map((src) =>
              h("span", {}, h("i", { style: { background: src.color } }), src.label)))))),
      h("div", { class: "stack" },
        h("div", { class: "card" },
          h("div", { class: "card-head" }, h("h2", {}, icon("inbox", { size: 17 }), "Dossiers de fraude"), h("span", { class: "hint" }, `${int(totalCases)} au total`)),
          h("div", { class: "card-body" },
            h("div", { class: "pipeline-bar", role: "img", "aria-label": "Répartition des dossiers par statut" },
              Object.entries(d.cases).filter(([, n]) => n).map(([st, n]) => h("i", { style: { flexGrow: n, background: STATUS_COLOR[st] }, title: `${n}` }))),
            Object.entries(d.cases).map(([st, n]) => h("div", { class: "list-row" }, caseStatus(st), h("span", { class: "grow" }),
              h("b", { class: "num" }, n), h("span", { class: "small faint", style: { width: "48px", textAlign: "right" } },
                totalCases ? pct((100 * n) / totalCases) : "—"))))),
        h("div", { class: "card" },
          h("div", { class: "card-head" }, h("h2", {}, icon("zap", { size: 17 }), "Règle de décision")),
          h("div", { class: "card-body" },
            h("p", { class: "small muted", style: { marginBottom: "12px" } },
              "Score = règles métier + modèle d'anomalies (≤ 20 pts) + signaux du graphe, plafonné à 100."),
            h("div", { class: "thresholds" },
              h("i", { style: { flexGrow: 40, background: "var(--good)" } }), h("i", { style: { flexGrow: 30, background: "var(--warn)" } }),
              h("i", { style: { flexGrow: 30, background: "var(--crit)" } })),
            h("div", { class: "threshold-labels" },
              h("div", {}, h("b", { style: { color: "var(--good-text)" } }, "0 – 39"), h("span", { class: "faint" }, "Acceptée")),
              h("div", {}, h("b", { style: { color: "var(--warn-text)" } }, "40 – 69"), h("span", { class: "faint" }, "Vérification")),
              h("div", {}, h("b", { style: { color: "var(--crit-text)" } }, "70 – 100"), h("span", { class: "faint" }, "Blocage")))))))));
}
