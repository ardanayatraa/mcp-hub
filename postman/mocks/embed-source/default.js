// Synthetic API contract for local Embed verification; never deploy this fixture.
const http = require("http");
http.createServer(async (req, res) => {
  const body = req.body || {};
  const state = await pm.state.get("embed_source") || { role: "owner", writes: 0, publicTokenLeaks: 0, methods: [] };
  const send = (status, data) => { res.writeHead(status, { "Content-Type": "application/json" }); res.end(JSON.stringify(data)); };
  const path = new URL(req.url, "http://fixture").pathname;
  const token = (req.headers.authorization || "").replace(/^Bearer /, "");
  if (path === "/control") {
    if (req.method === "POST") Object.assign(state, body);
    await pm.state.set("embed_source", state);
    return send(200, state);
  }
  if (path === "/api/me" && req.method === "GET") {
    if (!["fixture_admin_token_12345678", "fixture_member_token_12345678"].includes(token)) return send(401, {});
    return send(200, { name: "Fixture user", role: token.includes("member") ? "member" : state.role });
  }
  if (path === "/products" && req.method === "GET") {
    if (token) state.publicTokenLeaks++;
    await pm.state.set("embed_source", state);
    return send(200, [{ id: 1, title: "Coffee" }]);
  }
  if (/^\/records(?:\/\d+)?$/.test(path)) {
    if (token !== "fixture_admin_token_12345678" || state.role !== "owner") return send(403, {});
    if (req.method === "GET") return send(200, [{ id: 1, status: "active" }]);
    if (!["POST", "PUT", "PATCH", "DELETE"].includes(req.method)) return send(501, {});
    state.writes++; state.methods.push(req.method);
    await pm.state.set("embed_source", state);
    if (req.method === "DELETE") { res.writeHead(204); return res.end(); }
    return send(200, { id: 1, status: body.status || "active" });
  }
  send(501, { error: "This path is outside the local fixture contract" });
}).listen(process.env.PORT || 4500);
