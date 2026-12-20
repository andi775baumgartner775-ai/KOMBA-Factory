// Dünne Hülle um die lokalen HTTP-Routen. Fehler kommen immer als {code, path, message, hint}.
export interface ApiError { code: string; path: string; message: string; hint?: string; ids?: string[] }
export interface Envelope<T> { ok: boolean; revision: string | null; data: T; warnings: string[]; errors: ApiError[] }

export class ApiFailure extends Error {
  errors: ApiError[];
  constructor(errors: ApiError[]) { super(errors.map((e) => e.message).join("; ")); this.errors = errors; }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<Envelope<T>> {
  const r = await fetch(path, {
    method,
    headers: method === "GET" ? {} : { "Content-Type": "application/json", "X-CAD-UI": "1" },
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: "same-origin",
  });
  let env: Envelope<T>;
  try { env = await r.json(); } catch { throw new ApiFailure([{ code: "SERVICE_UNAVAILABLE", path: "", message: `Dienst antwortet nicht (HTTP ${r.status})` }]); }
  if (!env.ok) throw new ApiFailure(env.errors);
  return env;
}

export const api = {
  get: <T = any>(p: string) => call<T>("GET", p).then((e) => e.data),
  getEnv: <T = any>(p: string) => call<T>("GET", p),
  post: <T = any>(p: string, b: unknown = {}) => call<T>("POST", p, b).then((e) => e.data),
  postEnv: <T = any>(p: string, b: unknown = {}) => call<T>("POST", p, b),
};
