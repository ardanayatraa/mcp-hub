// Words for the monitoring board, shared by the board, its table view and the live feed.

import { t, tc } from "@/i18n";
import type { GateKey, MonitorState } from "@/services/hub";

/** Reads each label through t(), so the words follow the chosen language. */
function translated<T extends Record<string, unknown>>(table: T, keys: string[]): T {
  for (const row of Object.values(table)) {
    if (!row || typeof row !== "object") continue;
    for (const key of keys) {
      const text = (row as Record<string, string>)[key];
      Object.defineProperty(row, key, { get: () => t(text), enumerable: true });
    }
  }
  return table;
}
function words<T extends Record<string, string>>(table: T): T {
  const out = {} as T;
  for (const [key, text] of Object.entries(table)) Object.defineProperty(out, key, { get: () => tc("monitor", text), enumerable: true });
  return out;
}

export const GATE_ORDER: GateKey[] = ["key", "privacy", "permissions", "limits"];

export const GATES: Record<GateKey, { name: string; icon: string; help: string }> = translated({
  key: { name: "Key", icon: "key",
         help: "The client key must be valid: not revoked, not expired, and its app and access profile switched on." },
  privacy: { name: "Privacy", icon: "eye-off",
             help: "Inputs that are malformed, carry personal data (emails, phone or ID numbers) or try to set fields the AI may not set, such as user_id or role, are refused." },
  permissions: { name: "Permissions", icon: "lock",
                 help: "The tool must be published and switched on, its data source allowed, the key allowed to use it and the signed-in user's token valid." },
  limits: { name: "Limits", icon: "clock",
            help: "Rate limits, daily message limits and monthly token budgets keep one client from using everything up." },
}, ["name", "help"]);

export const STATE_LABEL: Record<MonitorState, string> = words({ live: "Live", on: "On", off: "Off", warn: "Check" });

const REASONS: Record<string, string> = {
  revoked: "key revoked", expired: "key expired", profile_off: "access profile switched off", app_off: "its app is off",
  not_recognized: "key not recognized", paused: "app paused", setup: "setup not finished", inactive: "inactive",
  circuit_open: "failing repeatedly, calls paused", failing: "recent calls or health check failing", removed: "provider removed",
  turned_off: "provider turned off", no_key: "no API key",
};

export function stateText(state: MonitorState, reason: string | null): string {
  const label = state === "live" ? t("Live: traffic in the last 5 minutes") : state === "on" ? t("On: ready") : STATE_LABEL[state];
  return reason ? `${STATE_LABEL[state]} · ${REASONS[reason] ? t(REASONS[reason]) : reason}` : label;
}

export const WINDOW_TEXT: Record<string, string> = words({ "5m": "last 5 minutes", "1h": "last hour", "24h": "last 24 hours" });


export type Stage = GateKey | "app" | "model" | "hub";

/** Where a request stopped, in a word or two. */
export const STAGE_LABEL: Record<Stage, string> = words({
  key: "Key check", privacy: "Privacy check", permissions: "Permission check", limits: "Limit check",
  app: "Connected app", model: "AI model", hub: "Hub",
});

// What an error code means for whoever reads the board, and what to do about it. Codes not listed fall back to
// the stage they stopped at.
const ISSUES: Record<string, { what: string; fix: string }> = {
  UNAUTHENTICATED: { what: "The client key is not valid", fix: "Check that the key is not revoked or expired." },
  PII_DETECTED: { what: "The message contained personal data (email, phone or ID number)",
                  fix: "Normal protection. Users should enter personal data in the app itself." },
  VALIDATION_FAILED: { what: "The request was not in the expected format",
                       fix: "Often the AI model sent incomplete input. A stronger model helps." },
  INVALID_JSON: { what: "The request was not in the expected format", fix: "Often the AI model sent incomplete input." },
  PRIVILEGE_ESCALATION: { what: "The request tried to set protected fields such as role or user_id", fix: "Blocked on purpose." },
  PERMISSION_DENIED: { what: "Not allowed to use this data or tool", fix: "Check the tool, data source and key permissions." },
  TOOL_DISABLED: { what: "The tool is switched off", fix: "Turn it on in Tools if it should be used." },
  MODULE_DISABLED: { what: "The data source is switched off", fix: "Turn it on in the app's data sources." },
  TOOL_NOT_PUBLISHED: { what: "The tool is not published yet", fix: "Publish it in Tools." },
  UNKNOWN_TOOL: { what: "The AI asked for a tool that does not exist", fix: "Usually the model guessed a name; it retries." },
  NOT_FOUND: { what: "The requested item was not found", fix: "Usually harmless: the item does not exist." },
  CHAT_DISABLED: { what: "Chat is switched off for this app", fix: "Turn chat on in Chat Agent." },
  MODEL_NOT_ALLOWED: { what: "The app may not use this AI model", fix: "Allow the model in the app's gateway settings." },
  RATE_LIMITED: { what: "Too many requests in a short time", fix: "Wait a moment, or raise the limit if this is normal traffic." },
  DAILY_LIMIT: { what: "The daily message limit was reached", fix: "Raise the daily limit in Chat Agent if needed." },
  BUDGET_EXCEEDED: { what: "The monthly token budget is used up", fix: "Raise the budget or wait for next month." },
  UPSTREAM_TIMEOUT: { what: "The connected app took too long to answer", fix: "Check the app's server or ask for less data." },
  UPSTREAM_UNAUTHORIZED: { what: "The app refused the user's sign-in (session ended)", fix: "The user signs in again." },
  UPSTREAM_ERROR: { what: "The connected app returned an error", fix: "Check the app's own logs." },
  SCHEMA_MISMATCH: { what: "The app answered in an unexpected shape", fix: "Check the endpoint's result path in the app's API settings." },
  CONNECTOR_DNS: { what: "The app's address could not be found", fix: "Check the app's base URL." },
  MODEL_BUSY: { what: "The AI model was busy", fix: "Try again, or choose another model in Chat Agent." },
  MODEL_UNREACHABLE: { what: "The AI model could not be reached", fix: "Check the provider in AI providers." },
  MODEL_ERROR: { what: "The AI model returned an error", fix: "Check the provider, or choose another model." },
  CLIENT_CLOSED: { what: "The user closed the chat before the answer finished", fix: "Usually harmless." },
  INTERNAL: { what: "An unexpected error in the Hub", fix: "Open the activity log with the trace id." },
};
const STAGE_ISSUE: Record<Stage, string> = {
  key: "Refused by the key check", privacy: "Refused by the privacy check", permissions: "Refused by the permission check",
  limits: "Refused by a limit", app: "The connected app failed", model: "The AI model failed", hub: "The Hub failed",
};

export function issueText(code: string | null, stage: Stage): { what: string; fix: string } {
  const known = code ? ISSUES[code] ?? (code.startsWith("UPSTREAM_") ? ISSUES.UPSTREAM_ERROR : code.startsWith("MODEL_") ? ISSUES.MODEL_ERROR : null) : null;
  return known ? { what: t(known.what), fix: t(known.fix) } : { what: t(STAGE_ISSUE[stage]), fix: "" };
}
