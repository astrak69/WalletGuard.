// Client HTTP de l'API. Le jeton JWT est gardé en sessionStorage : il disparaît à la
// fermeture de l'onglet, et la politique CSP stricte limite le risque de vol par XSS.

const KEY = "walletguard.session";

export const session = {
  get() { try { return JSON.parse(sessionStorage.getItem(KEY)); } catch { return null; } },
  set(value) { sessionStorage.setItem(KEY, JSON.stringify(value)); },
  clear() { sessionStorage.removeItem(KEY); },
};

export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

function detail(data) {
  if (!data || !data.detail) return "Erreur inattendue";
  if (typeof data.detail === "string") return data.detail;
  // Erreurs de validation (422) : liste de champs refusés
  return data.detail.map((d) => `${(d.loc || []).slice(1).join(".") || "requête"} : ${d.msg}`).join(" · ");
}

export async function api(path, { method = "GET", body } = {}) {
  const current = session.get();
  const res = await fetch(path, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(current?.token ? { Authorization: `Bearer ${current.token}` } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => null);
  if (res.status === 401 && path !== "/api/auth/login") {
    session.clear();
    location.reload();
  }
  if (!res.ok) throw new ApiError(res.status, detail(data));
  return data;
}
