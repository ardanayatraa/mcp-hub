import type { Model } from "./customApiSpec";

export type AssistantAudience = "customer" | "admin";
type Spec = Record<string, unknown>;
const object = (value: unknown): Spec => value && typeof value === "object" && !Array.isArray(value) ? value as Spec : {};
const stable = (value: unknown): string => JSON.stringify(value, (_key, item) =>
  item && typeof item === "object" && !Array.isArray(item)
    ? Object.fromEntries(Object.entries(item).sort(([a], [b]) => a.localeCompare(b))) : item);

/** Endpoints each settings page manages: the customer page also has the ones open to everyone ("public"). */
export function ownedBy(resourceAudience: string | undefined, audience: AssistantAudience): boolean {
  return resourceAudience === audience || (audience === "customer" && resourceAudience === "public");
}

/** Patch only this assistant into the latest saved spec. Other assistants and legacy shared endpoints stay intact. */
export function mergeAssistantSpec(baseline: unknown, draft: unknown, latest: unknown, audience: AssistantAudience): Spec {
  const before = object(baseline), edited = object(draft), current = object(latest);
  const oldResources = object(before.resources), newResources = object(edited.resources);
  const resources = { ...object(current.resources) };
  const owned = Object.keys(oldResources).filter(key => ownedBy(object(oldResources[key]).audience as string | undefined, audience));
  for (const key of owned) {
    if (stable(resources[key]) !== stable(oldResources[key])) throw new Error("This assistant's endpoints changed elsewhere. Reload before saving.");
    delete resources[key];
  }
  for (const [key, resource] of Object.entries(newResources)) {
    if (resources[key] !== undefined) throw new Error(`The endpoint name '${key}' is already used. Choose another name.`);
    // Customer endpoints may be opened to visitors; everything else belongs to this assistant.
    const open = audience === "customer" && object(resource).audience === "public";
    resources[key] = { ...object(resource), audience: open ? "public" : audience };
  }
  const result: Spec = { ...current, resources };
  for (const key of audience === "admin" ? ["admin_auth"] : ["user_auth", "public_chat"]) {
    if (stable(current[key]) !== stable(before[key])) throw new Error("This assistant's access settings changed. Reload before saving.");
    if (edited[key] === undefined) delete result[key]; else result[key] = edited[key];
  }
  const sources = { ...object(current.sources) };
  for (const [key, source] of Object.entries(object(edited.sources))) {
    if (stable(source) === stable(object(before.sources)[key])) continue;
    if (stable(sources[key]) !== stable(object(before.sources)[key])) throw new Error("The API address changed elsewhere. Reload before saving.");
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
      issues.push("Fill in the admin identity endpoint, the role location and the allowed roles.");
    }
  } else {
    // Customers reach the chat by signing in, or visitors read endpoints open to everyone.
    const anyPublic = model.resources.some(resource => resource.audience === "public");
    if (!model.publicChat && !model.userAuth.enabled && !anyPublic) issues.push("Choose how customers reach the chat.");
    if (model.resources.some(resource => resource.endpoints.some(endpoint => (endpoint.method || "GET") !== "GET"))) {
      issues.push("Customer Service endpoints are read-only (GET). Manage actions in the Admin Assistant.");
    }
  }
  const auth = audience === "admin" ? model.adminAuth : model.userAuth;
  if (auth.enabled && auth.mode === "form" && (!auth.login_path.trim() || !auth.fields.trim() || !auth.token_path.trim())) {
    issues.push("Complete the login address, the login fields and the token location in the API response.");
  }
  return issues;
}
