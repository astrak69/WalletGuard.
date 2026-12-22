import { api, session } from "../api.js";
import { h, mount } from "../dom.js";
import { icon } from "../icons.js";
import { ROLE } from "../labels.js";
import { avatar, field, input } from "../ui.js";

export async function loginView(root, onLogged) {
  const emailWrap = input({ type: "email", autocomplete: "username", required: true, placeholder: "nom@exemple.ma" }, "mail");
  const email = emailWrap.querySelector("input");
  const pwdWrap = input({ type: "password", autocomplete: "current-password", required: true, placeholder: "••••••••" }, "lock");
  const password = pwdWrap.querySelector("input");
  const eye = h("button", { class: "icon-btn trail", type: "button", "aria-label": "Afficher le mot de passe", onclick: () => {
    const show = password.type === "password";
    password.type = show ? "text" : "password";
    mount(eye, icon(show ? "eye-off" : "eye", { size: 17 }));
  } }, icon("eye", { size: 17 }));
  pwdWrap.append(eye);
  const error = h("div");
  const submit = h("button", { class: "btn btn-primary btn-lg btn-block", type: "submit", style: { marginTop: "22px" } },
    "Se connecter", icon("arrow-right", { size: 17 }));

  async function login(ev) {
    ev.preventDefault();
    submit.disabled = true;
    mount(submit, h("span", { class: "spinner" }), "Vérification…");
    mount(error);
    try {
      const res = await api("/api/auth/login", { method: "POST", body: { email: email.value, password: password.value } });
      session.set({ token: res.access_token, user: res.user });
      onLogged();
    } catch (e) {
      mount(error, h("div", { class: "form-error" }, icon("alert", { size: 17 }), h("span", {}, e.message)));
      submit.disabled = false;
      mount(submit, "Se connecter", icon("arrow-right", { size: 17 }));
    }
  }

  let demo = [];
  try { demo = await (await fetch("/static/demo_accounts.json")).json(); } catch { /* facultatif */ }

  const step = (ic, title, text) => h("div", { class: "pipeline-step" }, h("span", { class: "tile-icon" }, icon(ic, { size: 17 })),
    h("div", {}, h("b", {}, title), h("span", {}, text)));

  mount(root, h("div", { class: "login" },
    h("section", { class: "login-hero" },
      h("div", { class: "blob b1" }), h("div", { class: "blob b2" }), h("div", { class: "blob b3" }), h("div", { class: "gridlines" }),
      h("div", { class: "brand", style: { padding: 0 } }, h("span", { class: "brand-mark" }, icon("shield-check", { size: 20 })),
        h("div", {}, h("div", { class: "brand-name" }, "WalletGuard"), h("div", { class: "brand-sub" }, "Fraud intelligence"))),
      h("div", { class: "hero-content" },
        h("h1", {}, "Chaque transaction analysée ", h("span", { class: "grad" }, "avant"), " que l'argent ne parte."),
        h("p", {}, "Portefeuille mobile avec détection de fraude en temps réel : montant, heure, appareil, lieu et liens entre comptes " +
                   "sont évalués en quelques millisecondes, avec une décision expliquée motif par motif."),
        h("div", { class: "pipeline" },
          step("rules", "Règles métier explicables", "Montant, vélocité, voyage impossible, nouvel appareil"),
          step("sparkles", "Détection d'anomalies", "Isolation Forest entraîné sur le comportement normal"),
          step("graph", "Graphe des relations", "Neo4j : appareils partagés, comptes mules, boucles de blanchiment"))),
      h("div", { class: "hero-foot" },
        h("span", {}, icon("database", { size: 14 }), "MongoDB 8"), h("span", {}, icon("graph", { size: 14 }), "Neo4j 5"),
        h("span", {}, icon("lock", { size: 14 }), "AES-256-GCM · bcrypt · JWT"))),
    h("section", { class: "login-side" },
      h("form", { class: "login-box", onsubmit: login },
        h("h2", {}, "Connexion"),
        h("p", { class: "sub" }, "Accès sécurisé : chaque tentative est journalisée."),
        field("Adresse e-mail", emailWrap),
        field("Mot de passe", pwdWrap),
        error, submit,
        demo.length ? [
          h("div", { class: "or" }, "Comptes de démonstration"),
          h("div", { class: "demo-grid" }, demo.map((d) =>
            h("button", { type: "button", class: "demo-btn", title: `${d.code} — ${d.description}`, onclick: () => {
              email.value = d.email; password.value = "Wallet@2026"; submit.focus();
            } }, avatar(d.name, "sm"),
              h("div", { style: { minWidth: 0 } }, h("div", { class: "t" }, d.name),
                h("div", { class: "s" }, d.description.includes("—") ? `${ROLE[d.role]} · ${d.description.split("—")[1].trim()}` : ROLE[d.role]))))),
          h("p", { class: "xs faint", style: { marginTop: "12px", textAlign: "center" } }, "Mot de passe commun des comptes de démonstration : Wallet@2026"),
        ] : null))));
  email.focus();
}
