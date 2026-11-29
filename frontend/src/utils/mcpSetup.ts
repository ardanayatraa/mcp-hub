export const MCP_CLIENTS = [
  { id: "claude", name: "Claude", detail: "Desktop / web", docs: "https://claude.com/docs/connectors/custom/add-unlisted" },
  { id: "claude-code", name: "Claude Code", detail: "Terminal", docs: "https://code.claude.com/docs/en/mcp" },
  { id: "cursor", name: "Cursor", detail: "Editor", docs: "https://cursor.com/docs/mcp" },
  { id: "vscode", name: "VS Code", detail: "GitHub Copilot", docs: "https://code.visualstudio.com/docs/agents/reference/mcp-configuration" },
] as const;

export type McpClient = typeof MCP_CLIENTS[number]["id"];

export function mcpSetupNames(appKey?: string, environment?: string) {
  const suffix = [appKey, environment].filter(Boolean).join("-").replace(/[^a-zA-Z0-9_-]/g, "-");
  return {
    server: suffix ? `mcp-hub-${suffix}` : "mcp-hub",
    variable: suffix ? `MCP_HUB_${suffix.replace(/-/g, "_").toUpperCase()}_KEY` : "MCP_HUB_CLIENT_KEY",
  };
}

/** Templates contain environment references, never a client key or an upstream API secret. */
export function mcpClientConfig(client: Exclude<McpClient, "claude">, url: string, appKey?: string, environment?: string) {
  const { server, variable } = mcpSetupNames(appKey, environment);
  const reference = client === "cursor" ? `\${env:${variable}}` : `\${${variable}}`;
  return JSON.stringify({
    mcpServers: {
      [server]: {
        ...(client === "cursor" ? {} : { type: "http" }),
        url,
        headers: { Authorization: `Bearer ${reference}` },
        ...(client === "vscode" ? { tools: ["*"] } : {}),
      },
    },
  }, null, 2);
}
