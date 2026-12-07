import type { App } from "vue";
import { ref } from "vue";

import id from "./id.json";

// The console speaks English or Indonesian. English text is the key: a string with no Indonesian entry
// shows in English, so a missing translation never breaks a page. {name} placeholders are filled from params.
export type Locale = "en" | "id";

export const LOCALES: { value: Locale; label: string; short: string }[] = [
  { value: "en", label: "English", short: "EN" },
  { value: "id", label: "Bahasa Indonesia", short: "ID" },
];

const KEY = "hub-locale";
const dictionary: Record<string, string> = id;

function stored(): Locale {
  try {
    const value = localStorage.getItem(KEY);
    if (value === "en" || value === "id") return value;
  } catch { /* storage blocked */ }
  return typeof navigator !== "undefined" && navigator.language?.toLowerCase().startsWith("id") ? "id" : "en";
}

export const locale = ref<Locale>(stored());
if (typeof document !== "undefined") document.documentElement.lang = locale.value;

export function setLocale(value: Locale) {
  locale.value = value;
  document.documentElement.lang = value;
  try { localStorage.setItem(KEY, value); } catch { /* the choice lasts until the page reloads */ }
}

export type Params = Record<string, string | number | null | undefined>;

export function t(text: string, params?: Params): string {
  const out = locale.value === "id" ? dictionary[text] ?? text : text;
  if (!params) return out;
  return out.replace(/\{(\w+)\}/g, (match, name: string) => (params[name] ?? match).toString());
}

/** A word whose Indonesian depends on where it is used: looks up "<context>|<text>" first, then the plain text. */
export function tc(context: string, text: string, params?: Params): string {
  const hit = locale.value === "id" ? dictionary[`${context}|${text}`] : undefined;
  return hit ? t(hit, params) : t(text, params);
}

/** A check message, whole or as "<name>: <message>" where only the message part is translated. */
export function tProblem(text: string): string {
  if (locale.value === "en" || dictionary[text]) return t(text);
  const cut = text.indexOf(": ");
  if (cut < 0) return text;
  const rest = text.slice(cut + 2);
  return dictionary[rest] ? `${text.slice(0, cut)}: ${dictionary[rest]}` : text;
}

/** "1 tool" / "3 tools" in English; Indonesian does not inflect, so the singular form is used with the count. */
export function plural(count: number, one: string, many: string, params?: Params): string {
  return t(count === 1 ? one : many, { count: count.toLocaleString(numberLocale()), ...params });
}

/** The BCP 47 tag for dates and numbers in the chosen language. */
export function numberLocale(): string {
  return locale.value === "id" ? "id-ID" : "en-US";
}

export function useI18n() {
  return { t, tProblem, plural, locale, setLocale };
}

export default {
  install(app: App) {
    app.config.globalProperties.$t = t;
    app.config.globalProperties.$plural = plural;
    app.config.globalProperties.$tProblem = tProblem;
  },
};

declare module "vue" {
  interface ComponentCustomProperties {
    $t: typeof t;
    $plural: typeof plural;
    $tProblem: typeof tProblem;
  }
}
