import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

const source = readFileSync(new URL("../src/utils/assistantApi.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } });
const { mergeAssistantSpec, assistantProblems } = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`);

const base = () => ({
  public_chat: true,
  admin_auth: { me_path: "/admin/me", role_path: "role", admin_roles: ["owner"] },
  sources: { public_api: { base_url: "https://public.test", auth: "none" }, admin_api: { base_url: "https://admin.test", auth: "user_token" } },
  resources: {
    customer_products: { audience: "customer", source: "public_api", fields: { id: "integer" }, endpoints: [{ name: "list", path: "/products" }] },
    admin_orders: { audience: "admin", source: "admin_api", fields: { id: "integer" }, endpoints: [{ name: "list", path: "/orders" }] },
    shared_info: { fields: { id: "integer" }, endpoints: [{ name: "list", path: "/info" }] },
  },
});

test("customer save preserves the latest admin auth, endpoints, shared data and sources", () => {
  const before = base(), latest = base();
  latest.admin_auth.role_path = "data.role";
  latest.resources.admin_orders.endpoints[0].path = "/v2/orders";
  latest.sources.admin_api.base_url = "https://new-admin.test";
  latest.future_setting = { preserved: true };
  const draft = { public_chat: true, sources: before.sources, resources: { customer_products: { ...before.resources.customer_products, name: "Updated" } } };
  const result = mergeAssistantSpec(before, draft, latest, "customer");
  assert.deepEqual(result.admin_auth, latest.admin_auth);
  assert.deepEqual(result.resources.admin_orders, latest.resources.admin_orders);
  assert.deepEqual(result.resources.shared_info, latest.resources.shared_info);
  assert.deepEqual(result.sources.admin_api, latest.sources.admin_api);
  assert.deepEqual(result.future_setting, { preserved: true });
  assert.equal(result.resources.customer_products.name, "Updated");
  assert.equal(latest.resources.customer_products.name, undefined);
});

test("admin save preserves member login and public/customer settings", () => {
  const before = base(), latest = base();
  delete before.public_chat; delete latest.public_chat;
  before.user_auth = { login_path: "/login", token_path: "token" };
  latest.user_auth = { login_path: "/member/login", token_path: "data.token" };
  const result = mergeAssistantSpec(before, { admin_auth: { ...before.admin_auth, me_path: "/api/me" }, resources: { admin_orders: before.resources.admin_orders } }, latest, "admin");
  assert.deepEqual(result.user_auth, latest.user_auth);
  assert.deepEqual(result.resources.customer_products, latest.resources.customer_products);
  assert.equal(result.admin_auth.me_path, "/api/me");
});

test("deleting own endpoints never deletes shared or other assistant endpoints", () => {
  const before = base();
  const result = mergeAssistantSpec(before, { public_chat: true, resources: {} }, before, "customer");
  assert.deepEqual(Object.keys(result.resources).sort(), ["admin_orders", "shared_info"]);
});

test("new endpoints are assigned to the selected assistant", () => {
  const result = mergeAssistantSpec(base(), { public_chat: true, resources: { customer_support: { fields: { id: "integer" }, audience: "both" } } }, base(), "customer");
  assert.equal(result.resources.customer_support.audience, "customer");
});

test("renaming an endpoint cannot overwrite an admin or legacy shared endpoint", () => {
  for (const key of ["admin_orders", "shared_info"]) {
    assert.throws(() => mergeAssistantSpec(base(), { public_chat: true, resources: { [key]: {} } }, base(), "customer"), /is already used/);
  }
});

test("editing an endpoint that changed elsewhere produces a conflict", () => {
  const latest = base(); latest.resources.customer_products.endpoints[0].path = "/new-products";
  assert.throws(() => mergeAssistantSpec(base(), { public_chat: true, resources: {} }, latest, "customer"), /endpoints changed elsewhere/);
});

test("concurrent access and source changes are not silently overwritten", () => {
  const latest = base(); latest.public_chat = false;
  assert.throws(() => mergeAssistantSpec(base(), { public_chat: true, resources: {} }, latest, "customer"), /access settings changed/);
  const changed = base(); changed.sources.public_api.base_url = "https://other.test";
  const draft = { public_chat: true, resources: {}, sources: { public_api: { base_url: "https://mine.test", auth: "none" } } };
  assert.throws(() => mergeAssistantSpec(base(), draft, changed, "customer"), /API address changed/);
});

test("customer actions and incomplete admin identity are rejected by guided setup", () => {
  const model = { publicChat: true, userAuth: { enabled: false }, adminAuth: { enabled: true, me_path: "", role_path: "", admin_roles: "" }, resources: [{ endpoints: [{ method: "DELETE" }] }] };
  assert.match(assistantProblems(model, "customer").join(" "), /read-only \(GET\)/);
  assert.match(assistantProblems(model, "admin").join(" "), /admin identity endpoint/);
});

test("customer endpoints open to visitors stay public, and the admin page leaves them alone", () => {
  const before = base(), latest = base();
  before.resources.customer_products.audience = "public";
  latest.resources.customer_products.audience = "public";
  const draft = { public_chat: true, sources: before.sources,
                  resources: { customer_products: before.resources.customer_products,
                               customer_orders: { fields: { id: "integer" }, endpoints: [{ name: "list", path: "/my-orders" }] } } };
  const result = mergeAssistantSpec(before, draft, latest, "customer");
  assert.equal(result.resources.customer_products.audience, "public");
  assert.equal(result.resources.customer_orders.audience, "customer");
  const admin = mergeAssistantSpec(before, { admin_auth: before.admin_auth, resources: {} }, latest, "admin");
  assert.equal(admin.resources.customer_products.audience, "public");
  assert.equal(admin.resources.admin_orders, undefined);
  // Visitors reading open endpoints is a way in too, without public chat or a sign-in.
  const model = { publicChat: false, userAuth: { enabled: false }, adminAuth: { enabled: true }, resources: [{ audience: "public", endpoints: [{ method: "GET" }] }] };
  assert.deepEqual(assistantProblems(model, "customer"), []);
});
