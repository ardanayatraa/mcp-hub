import { numberLocale, t } from "@/i18n";
import { ApiError } from "@/services/api";

// Label tables keep their English text; each label (and help) is translated when it is read, so a
// language switch shows at once wherever the table is rendered.
function translated<T extends { label: string; help?: string }>(table: Record<string, T>): Record<string, T> {
  return Object.fromEntries(Object.entries(table).map(([key, entry]) => {
    const { label, help } = entry;
    const out = { ...entry };
    Object.defineProperty(out, "label", { get: () => t(label), enumerable: true });
    if (help !== undefined) Object.defineProperty(out, "help", { get: () => t(help), enumerable: true });
    return [key, out];
  }));
}

export function errorMessage(exc: unknown, fallback?: string): string {
  if (exc instanceof ApiError) return exc.message;
  if (exc instanceof Error) return exc.message;
  return fallback ?? t("Something went wrong");
}

export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return t("never");
  const seconds = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  if (seconds < 45) return t("just now");
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return t("{n} min ago", { n: minutes });
  const hours = Math.round(minutes / 60);
  if (hours < 24) return t("{n} h ago", { n: hours });
  const days = Math.round(hours / 24);
  if (days < 30) return t("{n} d ago", { n: days });
  return new Date(iso).toLocaleDateString(numberLocale());
}

export function dateTime(iso: string | null | undefined): string {
  return iso ? new Date(iso).toLocaleString(numberLocale()) : "—";
}

export function untilLabel(iso: string | null | undefined): string {
  if (!iso) return t("no expiry");
  const days = Math.round((new Date(iso).getTime() - Date.now()) / 86_400_000);
  if (days < 0) return t("expired");
  if (days === 0) return t("expires today");
  return t("expires in {n} d", { n: days });
}

type Tone = "ok" | "warn" | "bad" | "brand" | "neutral";

export function badgeClass(tone: Tone): string {
  return `badge-${tone}`;
}

export const appStatus: Record<string, { label: string; tone: Tone }> = translated({
  draft: { label: "Setup", tone: "warn" },
  active: { label: "Active", tone: "ok" },
  paused: { label: "Paused", tone: "neutral" },
  archived: { label: "Archived", tone: "neutral" },
});

export function toolStatus(tool: { status: string; stale: boolean }): { label: string; tone: Tone } {
  if (tool.status === "published" && tool.stale) return { label: t("Needs re-test"), tone: "warn" };
  const known = ({ published: { label: "Live", tone: "ok" as Tone }, draft: { label: "Draft", tone: "neutral" as Tone },
    disabled: { label: "Disabled", tone: "neutral" as Tone }, archived: { label: "Archived", tone: "neutral" as Tone } } as Record<string, { label: string; tone: Tone }>)[tool.status];
  return known ? { label: t(known.label), tone: known.tone } : { label: tool.status, tone: "neutral" };
}

export const templateInfo: Record<string, { label: string; icon: string; tone: Tone }> = translated({
  read: { label: "Read records", icon: "table", tone: "brand" },
  report: { label: "Report", icon: "chart", tone: "brand" },
  create: { label: "Create", icon: "plus", tone: "warn" },
  update: { label: "Update", icon: "pencil", tone: "warn" },
  delete: { label: "Delete", icon: "trash", tone: "bad" },
});

export const classification: Record<string, { label: string; tone: Tone; help: string }> = translated({
  allowed_for_ai: { label: "Visible to AI", tone: "ok", help: "Can be returned, filtered and grouped." },
  allowed: { label: "Visible to AI", tone: "ok", help: "Can be returned, filtered and grouped." },
  aggregate_only: { label: "Totals only", tone: "warn", help: "Only sums and averages over 3+ records." },
  blocked: { label: "Hidden", tone: "neutral", help: "Never leaves the Hub." },
  secure_form_only: { label: "Hidden (secure form)", tone: "neutral", help: "Entered only in the app's own forms." },
});

const ACTIONS: Record<string, string> = {
  "tool.execute": "Tool call",
  "tool.create": "Tool created",
  "tool.update": "Tool edited",
  "tool.test": "Tool tested",
  "tool.publish": "Tool published",
  "tool.disable": "Tool disabled",
  "tool.delete": "Tool deleted",
  "tool.approve": "Tool approved",
  "connector.create": "App added",
  "connector.update": "App settings changed",
  "connector.test": "Connection tested",
  "connector.discover": "Contract synced",
  "connector.activate": "App activated",
  "connector.pause": "App paused",
  "connector.rotate": "Credential rotated",
  "connector.archive": "App archived",
  "connector.delete": "App deleted",
  "connector.custom_spec": "API endpoints saved",
  "connector.probe": "Endpoint test sent",
  "secret.rotate": "Credential rotated",
  "secret.revoke": "Credential revoked",
  "module.update": "Data source changed",
  "key.create": "Client key created",
  "key.update": "Client key changed",
  "key.revoke": "Client key revoked",
  "identity.create": "Client key created",
  "identity.revoke": "Client key revoked",
  "admin.create": "Admin added",
  "admin.update": "Admin changed",
  "admin.scope_update": "Admin access changed",
  "assistant.turn": "Assistant question",
  "auth.login": "Sign-in",
  "auth.logout": "Sign-out",
  "auth.mfa": "MFA check",
  "auth.password_change": "Password changed",
  "auth.password_reset": "Password reset with a link",
  "admin.password_reset": "Password reset link created",
  "auth.mfa_challenge": "MFA challenge",
  "backup.export": "Backup exported",
  "backup.import": "Backup restored",
  "backup.purge": "Old records purged",
  "settings.update": "Hub settings changed",
  "settings.email_test": "Test email sent",
  "tool.generate": "Tools generated",
  "skill.create": "Skill created",
  "skill.update": "Skill changed",
  "skill.delete": "Skill deleted",
  "skill.use": "Skill used",
  "memory.settings": "Memory settings changed",
  "memory.purge": "Memories deleted",
  "tool.switch_on": "Tool switched on",
  "tool.switch_off": "Tool switched off",
  "chat.turn": "Chat answer",
  "chat.file_create": "PDF report created",
  "model.chat": "Model call (gateway)",
  "chat.settings": "Chat settings changed",
  "provider.create": "AI provider added",
  "provider.update": "AI provider changed",
  "provider.delete": "AI provider removed",
  "provider.test": "AI provider tested",
  "connector.source_sync": "Permissions refreshed",
  "embed.sign_in": "Embedded chat sign-in",
  "embed.sign_in_host": "Embedded chat sign-in (page token)",
  "embed.admin_sign_in": "Admin assistant sign-in",
  "embed.sign_out": "Embedded chat sign-out",
  "embed.preview_as_user": "Chat previewed as a user",
  "embed.revoke": "Embedded chat user signed out",
  "embed.rotate": "Embed widget id changed",
  "embed.settings": "Embed settings changed",
  "embed.action.prepare": "Action prepared for review",
  "embed.action.confirm": "Action confirmed",
  "embed.action.cancel": "Action cancelled",
  "admin.activate": "Admin account activated",
  "admin.activation_email": "Activation email sent",
  "admin.invite_resend": "Invitation resent",
  "admin.mfa_reset": "Admin MFA reset",
  "enrollment.create": "Pairing code created",
  "enrollment.claim": "Pairing code used",
  "enrollment.complete": "App paired",
  "enrollment.renew": "Pairing renewed",
  "enrollment.revoke": "Pairing revoked",
  "enrollment.disconnect": "Paired app disconnected",
  "openapi.preview": "OpenAPI previewed",
  "openapi.import": "OpenAPI imported",
  "profile.create": "Access profile created",
  "profile.update": "Access profile changed",
  "secrets.rotate": "Credentials rotated",
};

export function actionLabel(action: string): string {
  return ACTIONS[action] ? t(ACTIONS[action]) : action;
}

export function resultTone(result: string): Tone {
  return result === "success" ? "ok" : result === "denied" ? "warn" : "bad";
}

/** Active apps first, so pickers default to one that can actually serve AI clients. */
export function byReadiness<T extends { status: string; name: string }>(apps: T[]): T[] {
  const rank: Record<string, number> = { active: 0, paused: 1, draft: 2, archived: 3 };
  return [...apps].sort((a, b) => (rank[a.status] ?? 9) - (rank[b.status] ?? 9) || a.name.localeCompare(b.name));
}

export function slugify(text: string): string {
  return text.toLowerCase().trim().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").replace(/^(\d)/, "app_$1").slice(0, 40);
}

export function prettyJson(value: unknown): string {
  return JSON.stringify(value, null, 2);
}
