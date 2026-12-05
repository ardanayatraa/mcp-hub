import type { Model } from "./customApiSpec";

export type AssistantAudience = "customer" | "admin";
type Spec = Record<string, unknown>;
const object = (value: unknown): Spec => value && typeof value === "object" && !Array.isArray(value) ? value as Spec : {};
const stable = (value: unknown): string => JSON.stringify(value, (_key, item) =>
  item && typeof item === "object" && !Array.isArray(item)
    ? Object.fromEntries(Object.entries(item).sort(([a], [b]) => a.localeCompare(b))) : item);

/** Patch only this assistant into the latest saved spec. Other assistants and legacy shared endpoints stay intact. */
export function mergeAssistantSpec(baseline: unknown, draft: unknown, latest: unknown, audience: AssistantAudience): Spec {
  const before = object(baseline), edited = object(draft), current = object(latest);
  const oldResources = object(before.resources), newResources = object(edited.resources);
  const resources = { ...object(current.resources) };
  const owned = Object.keys(oldResources).filter(key => object(oldResources[key]).audience === audience);
  for (const key of owned) {
    if (stable(resources[key]) !== stable(oldResources[key])) throw new Error("Endpoint asisten ini berubah di tempat lain. Muat ulang sebelum menyimpan.");
    delete resources[key];
  }
  for (const [key, resource] of Object.entries(newResources)) {
    if (resources[key] !== undefined) throw new Error(`Nama endpoint '${key}' sudah digunakan. Pilih nama lain.`);
    resources[key] = { ...object(resource), audience };
  }
  const result: Spec = { ...current, resources };
  for (const key of audience === "admin" ? ["admin_auth"] : ["user_auth", "public_chat"]) {
    if (stable(current[key]) !== stable(before[key])) throw new Error("Pengaturan akses asisten ini berubah. Muat ulang sebelum menyimpan.");
    if (edited[key] === undefined) delete result[key]; else result[key] = edited[key];
  }
  const sources = { ...object(current.sources) };
  for (const [key, source] of Object.entries(object(edited.sources))) {
    if (stable(source) === stable(object(before.sources)[key])) continue;
    if (stable(sources[key]) !== stable(object(before.sources)[key])) throw new Error("Alamat API berubah di tempat lain. Muat ulang sebelum menyimpan.");
    sources[key] = source;
  }
  if (Object.keys(sources).length) result.sources = sources;
  return result;
}

export function assistantProblems(model: Model, audience: AssistantAudience): string[] {
  const issues: string[] = [];
  if (audience === "admin") {
    const auth = model.adminAuth;
    if (!auth.enabled || !auth.me_path.trim() || !auth.role_path.trim() || !auth.admin_roles.trim()) {
      issues.push("Isi endpoint identitas admin, lokasi role, dan role yang diizinkan.");
    }
  } else {
    if (!model.publicChat && !model.userAuth.enabled) issues.push("Pilih cara customer mengakses chat.");
    if (model.resources.some(resource => resource.endpoints.some(endpoint => (endpoint.method || "GET") !== "GET"))) {
      issues.push("Endpoint Customer Service hanya untuk membaca (GET). Kelola action di Admin Assistant.");
    }
  }
  const auth = audience === "admin" ? model.adminAuth : model.userAuth;
  if (auth.enabled && auth.mode === "form" && (!auth.login_path.trim() || !auth.fields.trim() || !auth.token_path.trim())) {
    issues.push("Lengkapi alamat login, field login, dan lokasi token pada respons API.");
  }
  return issues;
}
