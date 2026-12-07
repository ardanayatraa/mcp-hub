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

