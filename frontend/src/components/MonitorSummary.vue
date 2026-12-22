<script setup lang="ts">
// The monitoring summary: what needs attention, the headline numbers, requests over time, where traffic came from
// and went, the most common problems in plain words, and the latest requests.
import { computed, ref, watch } from "vue";

import MonitorHero from "@/components/MonitorHero.vue";
import MonitorSparkline from "@/components/MonitorSparkline.vue";
import MonitorTimeline from "@/components/MonitorTimeline.vue";
import { numberLocale, t } from "@/i18n";
import type { MonitorClient, MonitorEvent, MonitorState, MonitoringBoard } from "@/services/hub";
import { badgeClass, timeAgo } from "@/utils/format";
import { GATE_ORDER, GATES, STAGE_LABEL, STATE_LABEL, WINDOW_TEXT, issueText, stateText, type Stage } from "@/utils/monitoring";

const props = defineProps<{ board: MonitoringBoard }>();

const SLOW_MS = 10_000;
const PREVIEW_LIMIT = 4;
const expanded = ref({ attention: false, issues: false, events: false, sources: false, destinations: false });
const windowText = computed(() => WINDOW_TEXT[props.board.window] ?? t("this window"));
const totals = computed(() => props.board.totals);
const number = (value: number) => value.toLocaleString(numberLocale());
const percent = (part: number, whole: number) => number(whole ? Math.round((part / whole) * 1000) / 10 : 0);

function duration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "—";
  return ms < 1000 ? t("{n} ms", { n: Math.round(ms) })
    : t("{n} s", { n: (ms / 1000).toLocaleString(numberLocale(), { maximumFractionDigits: ms < 10_000 ? 1 : 0 }) });
}

// Requests per bar of the timeline (the hero's trend), and the same bars folded into 12 points for the tiles.
const perBar = computed(() => props.board.timeline.map((bucket) => bucket.passed + bucket.blocked + bucket.failed));
function folded(pick: (bucket: { passed: number; blocked: number; failed: number }) => number) {
  const buckets = props.board.timeline;
  const size = Math.max(1, Math.ceil(buckets.length / 12));
  const out: number[] = [];
  for (let start = 0; start < buckets.length; start += size) out.push(buckets.slice(start, start + size).reduce((sum, bucket) => sum + pick(bucket), 0));
  return out;
}

// The headline numbers; the request count itself leads the page in the hero.
const tiles = computed(() => {
  const all = totals.value;
  const response = props.board.response;
  const lowSuccess = all.requests > 0 && all.passed / all.requests < 0.8;
  const share = (count: number) => all.requests ? t("{pct}% of requests", { pct: percent(count, all.requests) }) : t("No requests yet");
  const passed = folded((bucket) => bucket.passed);
  const seen = folded((bucket) => bucket.passed + bucket.blocked + bucket.failed);
  const rate = seen.map((count, index) => (count ? (passed[index] / count) * 100 : 100));
  return [
    { key: "success", icon: "check", label: t("Success rate"), value: all.requests ? `${percent(all.passed, all.requests)}%` : "—",
      hint: all.requests ? t("{n} of {total} requests", { n: number(all.passed), total: number(all.requests) }) : t("No requests yet"),
      iconTone: lowSuccess ? "bg-bad-soft text-bad" : "bg-ok-soft text-ok", tone: lowSuccess ? "text-bad" : "",
      spark: rate, accent: lowSuccess ? "rgb(var(--bad))" : "rgb(var(--ok))" },
    { key: "blocked", icon: "shield", label: t("Refused by a check"), value: number(all.blocked),
      hint: share(all.blocked), iconTone: "bg-warn-soft text-warn", tone: all.blocked ? "text-warn" : "",
      spark: folded((bucket) => bucket.blocked), accent: "rgb(var(--warn))" },
    { key: "failed", icon: "alert", label: t("Failed"), value: number(all.failed),
      hint: share(all.failed), iconTone: "bg-bad-soft text-bad", tone: all.failed ? "text-bad" : "",
      spark: folded((bucket) => bucket.failed), accent: "rgb(var(--bad))" },
    { key: "response", icon: "clock", label: t("Response time"), value: duration(response.average_ms),
      hint: response.p95_ms != null ? t("average · 95% under {time}", { time: duration(response.p95_ms) }) : t("average"),
      iconTone: "bg-chart-1/10 text-chart-1", tone: "", spark: null, accent: "" },
  ];
});
const sparkLabel = (label: string, values: number[]) => t("{name} over the {window}, in {n} steps: {values}",
  { name: label, window: windowText.value, n: values.length, values: values.map((value) => number(Math.round(value))).join(", ") });

// What needs attention, worst first. Each item links to where it is fixed.
interface Attention { id: string; tone: "bad" | "warn" | "info"; text: string; to: string }
const attention = computed<Attention[]>(() => {
  const items: Attention[] = [];
  const all = totals.value;
  if (all.requests >= 5 && all.failed / all.requests >= 0.2) {
    items.push({ id: "failures", tone: "bad", to: "#monitor-problems", text: t("{pct}% of requests failed in the {window}. See the problems below.",
                                                       { pct: percent(all.failed, all.requests), window: windowText.value }) });
  }
  for (const app of props.board.apps) {
    if (app.state === "warn") items.push({ id: `app:${app.id}`, tone: "bad", to: `/apps/${app.id}`, text: `${app.name}: ${stateText(app.state, app.reason)}` });
    else if (app.state === "off" && app.reason === "setup") items.push({ id: `app:${app.id}`, tone: "info", to: `/apps/${app.id}`, text: `${app.name}: ${stateText(app.state, app.reason)}` });
  }
  for (const model of props.board.models) {
    if (model.state === "off") items.push({ id: `model:${model.key}`, tone: "warn", to: "/providers", text: `${model.name}: ${stateText(model.state, model.reason)}` });
  }
  for (const client of props.board.clients) {
    if (client.kind === "key" && client.state === "off" && client.reason && client.reason !== "revoked") {
      items.push({ id: `client:${client.id}`, tone: "warn", to: client.app ? `/apps/${client.app}?tab=keys` : "/access",
                   text: `${client.name} (${client.app_name}): ${stateText(client.state, client.reason)}` });
    }
  }
  const order = { bad: 0, warn: 1, info: 2 };
  return items.sort((a, b) => order[a.tone] - order[b.tone]);
});
const tone = computed(() => attention.value[0]?.tone ?? "ok");

// Where requests came from: app server keys, each app's chat widget and public chat, the admin preview.
const SOURCE: Record<MonitorClient["kind"], { icon: string; sub: string }> = {
  key: { icon: "key", sub: "App server key" }, embed: { icon: "chat", sub: "Signed-in users of the app" },
  guest: { icon: "globe", sub: "Visitors who did not sign in" }, preview: { icon: "users", sub: "An admin trying the chat" },
  unknown: { icon: "alert", sub: "Requests without a valid key" },
};
const sources = computed(() => [...props.board.clients]
  .sort((a, b) => b.requests - a.requests || Number(a.state === "off") - Number(b.state === "off"))
  .map((client) => ({
    ...client, icon: SOURCE[client.kind].icon,
    title: client.kind === "embed" || client.kind === "guest" ? `${t(client.name)} · ${client.app_name}` : t(client.name),
    sub: client.kind === "key" ? `${client.app_name} · ${t(client.can_write ? "read + write" : "read only")}` : t(SOURCE[client.kind].sub),
    share: totals.value.requests ? (client.requests / totals.value.requests) * 100 : 0,
  })));

// Where they went: the connected apps, the AI models, and what the Hub answered itself.
const destinations = computed(() => {
  const most = Math.max(1, ...props.board.apps.map((app) => app.requests), ...props.board.models.map((model) => model.requests), props.board.hub.answered);
  const apps = props.board.apps.map((app) => ({
    id: `app:${app.id}`, icon: "apps", title: app.name, to: `/apps/${app.id}`, state: app.state as MonitorState, reason: app.reason,
    sub: [t("Connected app"), app.health?.latency_ms ? t("health {ms} ms", { ms: app.health.latency_ms }) : "", app.chat ? t("chat on") : ""].filter(Boolean).join(" · "),
    requests: app.requests, failed: app.failed, share: (app.requests / most) * 100,
  }));
  const models = props.board.models.map((model) => ({
    id: `model:${model.key}`, icon: "sparkles", title: model.name, to: "/providers", state: model.state, reason: model.reason,
    sub: t("AI model for chat answers"), requests: model.requests, failed: model.failed, share: (model.requests / most) * 100,
  }));
  const hub = props.board.hub.answered ? [{
    id: "hub", icon: "layers", title: t("Answered by the Hub"), to: "", state: "on" as MonitorState, reason: null,
    sub: t("lists of data sources and saved memory"), requests: props.board.hub.answered, failed: 0, share: (props.board.hub.answered / most) * 100,
  }] : [];
  return [...apps, ...models, ...hub].sort((a, b) => b.requests - a.requests);
});

const STATE_DOT: Record<MonitorState, string> = { live: "bg-ok", on: "bg-subtle", off: "bg-line", warn: "bg-bad" };

// The most common problems, in plain words.
const issues = computed(() => props.board.issues.map((issue) => ({
  ...issue, ...issueText(issue.code, issue.stage), stageLabel: STAGE_LABEL[issue.stage],
  refused: (GATE_ORDER as string[]).includes(issue.stage),
})));
const gates = computed(() => GATE_ORDER.map((key) => ({
  key, ...GATES[key], stopped: props.board.gates.find((gate) => gate.key === key)?.stopped ?? 0,
})));

// The latest requests.
const filter = ref<"all" | "problems" | "slow">("all");
const clientsById = computed(() => new Map(props.board.clients.map((client) => [client.id, client])));
const appsById = computed(() => new Map(props.board.apps.map((app) => [app.id, app.name])));
const modelsByKey = computed(() => new Map(props.board.models.map((model) => [model.key, model.name])));
const KIND_LABEL: Record<MonitorEvent["kind"], string> = { tool: "Read data", chat: "Chat answer", model: "Model call", skill: "Skill" };

function from(event: MonitorEvent) {
  const client = clientsById.value.get(event.client);
  if (!client) return "—";
  return client.kind === "embed" || client.kind === "guest" ? `${t(client.name)} · ${client.app_name}` : t(client.name);
}
function to(event: MonitorEvent) {
  if (event.destination === "app") return (event.app && appsById.value.get(event.app)) || t("Connected app");
  if (event.destination === "model") return (event.model && modelsByKey.value.get(event.model)) || t("AI model");
  return "Hub";
}
function outcome(event: MonitorEvent) {
  if (!event.stopped_at) return { tone: "ok" as const, label: t("Succeeded"), detail: "" };
  const refused = (GATE_ORDER as string[]).includes(event.stopped_at);
  return { tone: refused ? "warn" as const : "bad" as const, label: t(refused ? "Refused" : "Failed"),
           detail: issueText(event.error_code, event.stopped_at as Stage).what };
}
const events = computed(() => props.board.events.filter((event) =>
  filter.value === "all" || (filter.value === "problems" ? !!event.stopped_at : (event.duration_ms ?? 0) >= SLOW_MS))
  .map((event) => ({
    id: event.id, at: event.at, kind: event.kind, title: event.kind === "chat" ? t(event.label) : event.label,
    source: from(event), destination: to(event), result: outcome(event), duration: duration(event.duration_ms),
    slow: (event.duration_ms ?? 0) >= SLOW_MS, trace: { path: "/activity", query: { trace_id: event.trace_id } },
  })));
const visibleEvents = computed(() => expanded.value.events ? events.value : events.value.slice(0, PREVIEW_LIMIT));
const counts = computed(() => ({
  problems: props.board.events.filter((event) => event.stopped_at).length,
  slow: props.board.events.filter((event) => (event.duration_ms ?? 0) >= SLOW_MS).length,
}));
const showTable = ref(false);

// Requests that arrived since the previous update flash once, so new traffic is visible as it comes in.
const seenEvents = new Set(props.board.events.map((event) => event.id));
const fresh = ref(new Set<string>());
watch(() => props.board.events, (list) => {
  fresh.value = new Set(list.filter((event) => !seenEvents.has(event.id)).map((event) => event.id));
  for (const event of list) seenEvents.add(event.id);
});
</script>

<template>
  <div class="monitor-summary space-y-5">
    <MonitorHero :board="board" :tone="tone" :points="perBar" />

    <section v-if="attention.length" :aria-label="$t('Needs attention')">
      <div class="overflow-hidden rounded-xl border"
           :class="attention[0].tone === 'bad' ? 'border-bad/30 bg-bad-soft' : attention[0].tone === 'warn' ? 'border-warn/30 bg-warn-soft' : 'border-line bg-muted'">
        <div class="flex flex-wrap items-center justify-between gap-2 px-4 pt-3">
          <h2 class="flex items-center gap-2 text-sm font-semibold text-ink">
            <AppIcon :name="attention[0].tone === 'info' ? 'info' : 'alert'" :size="17"
                     :class="attention[0].tone === 'bad' ? 'text-bad' : attention[0].tone === 'warn' ? 'text-warn' : 'text-subtle'" />
            {{ $t("Needs attention") }}
          </h2>
          <button v-if="attention.length > 1" type="button" class="disclosure" aria-controls="monitor-attention"
                  :aria-expanded="expanded.attention" @click="expanded.attention = !expanded.attention">
            {{ expanded.attention ? $t("Show less") : $t("Show all ({n})", { n: number(attention.length) }) }}
            <AppIcon :name="expanded.attention ? 'chevron-up' : 'chevron-down'" :size="14" />
          </button>
        </div>
        <ul id="monitor-attention" class="divide-y divide-ink/10 px-4 pb-1.5">
          <li v-for="item in (expanded.attention ? attention : attention.slice(0, 1))" :key="item.id">
            <component :is="item.to.startsWith('#') ? 'a' : 'RouterLink'" v-bind="item.to.startsWith('#') ? { href: item.to } : { to: item.to }"
                       class="flex items-center justify-between gap-3 rounded-sm py-2 text-sm text-ink hover:underline">
              <span class="min-w-0 break-words">{{ item.text }}</span><AppIcon name="chevron-right" :size="14" />
            </component>
          </li>
        </ul>
      </div>
    </section>

    <section class="metric-grid" :aria-label="$t('Headline numbers')">
      <div v-for="tile in tiles" :key="tile.key" class="card metric">
        <div class="metric-label flex items-center gap-2">
          <span class="metric-icon grid h-7 w-7 shrink-0 place-items-center rounded-lg" :class="tile.iconTone"><AppIcon :name="tile.icon" :size="15" /></span>
          <p class="min-w-0 text-sm font-medium leading-tight [overflow-wrap:anywhere]">{{ tile.label }}</p>
        </div>
        <p class="metric-value text-[1.75rem] font-semibold leading-tight tracking-tight" :class="tile.tone">{{ tile.value }}</p>
        <p class="metric-hint text-xs leading-relaxed text-subtle">{{ tile.hint }}</p>
        <MonitorSparkline v-if="tile.spark && board.totals.requests" class="mt-3" :values="tile.spark" :accent="tile.accent"
                          :label="sparkLabel(tile.label, tile.spark)" :height="28" />
      </div>
    </section>

    <div class="analysis-grid grid items-start gap-5">
      <section class="card min-w-0">
        <div class="summary-header">
          <h2 class="panel-title">{{ $t("Requests over time") }}</h2>
          <div class="segmented" role="group" :aria-label="$t('Requests over time')">
            <button type="button" class="segmented-item" :aria-pressed="!showTable" @click="showTable = false">{{ $t("Chart") }}</button>
            <button type="button" class="segmented-item" :aria-pressed="showTable" @click="showTable = true">{{ $t("Table") }}</button>
          </div>
        </div>
        <div class="px-4 pb-4 sm:px-5 sm:pb-5">
          <MonitorTimeline :buckets="board.timeline" :bucket-seconds="board.bucket_seconds" :table="showTable" />
        </div>
      </section>

      <section id="monitor-problems" class="card min-w-0 scroll-mt-5">
        <div class="summary-header">
          <h2 class="panel-title">{{ $t("Most common problems") }}</h2>
          <button v-if="issues.length > PREVIEW_LIMIT" type="button" class="disclosure" aria-controls="monitor-issues"
                  :aria-expanded="expanded.issues" @click="expanded.issues = !expanded.issues">
            {{ expanded.issues ? $t("Show less") : $t("Show all ({n})", { n: number(issues.length) }) }}
            <AppIcon :name="expanded.issues ? 'chevron-up' : 'chevron-down'" :size="14" />
          </button>
        </div>
        <p v-if="!issues.length" class="mx-4 mb-4 flex items-center gap-2 rounded-lg bg-muted/50 p-3 text-sm text-subtle sm:mx-5">
          <AppIcon name="check" :size="16" class="text-ok" />{{ $t("No refused or failed requests.") }}
        </p>
        <ul v-else id="monitor-issues" class="divide-y divide-line border-t border-line px-4 sm:px-5">
          <li v-for="issue in (expanded.issues ? issues : issues.slice(0, PREVIEW_LIMIT))" :key="issue.code">
            <details class="group">
              <summary class="flex cursor-pointer list-none items-start gap-2 py-3">
                <span :class="badgeClass(issue.refused ? 'warn' : 'bad')" class="shrink-0 tabular-nums">{{ number(issue.count) }}×</span>
                <span class="min-w-0 flex-1 text-sm font-medium">{{ issue.what }}</span>
                <AppIcon name="chevron-down" :size="14" class="mt-1 text-subtle group-open:rotate-180" />
              </summary>
              <p class="pb-3 text-sm text-subtle">{{ issue.stageLabel }} · <span class="break-all font-mono text-xs">{{ issue.code }}</span>
                <span v-if="issue.fix" class="mt-1 block">{{ issue.fix }}</span></p>
            </details>
          </li>
        </ul>
        <details class="border-t border-line px-4 sm:px-5">
          <summary class="flex cursor-pointer list-none items-center gap-2 py-3 text-sm font-medium">
            <AppIcon name="shield" :size="15" class="text-subtle" /><span class="min-w-0 flex-1">{{ $t("Checks every request passes") }}</span>
            <AppIcon name="chevron-down" :size="14" class="disclosure-icon text-subtle" />
          </summary>
          <ol class="divide-y divide-line pb-2">
            <li v-for="gate in gates" :key="gate.key" class="py-3">
              <p class="flex flex-wrap items-center gap-2 text-sm font-medium">
                <AppIcon :name="gate.icon" :size="15" class="text-subtle" />{{ gate.name }}
                <span class="ml-auto text-xs tabular-nums" :class="gate.stopped ? 'text-warn' : 'text-subtle'">
                  {{ gate.stopped ? $t("{n} refused", { n: number(gate.stopped) }) : $t("none refused") }}</span>
              </p>
              <p class="mt-1 text-sm text-subtle">{{ gate.help }}</p>
            </li>
          </ol>
        </details>
      </section>
    </div>

    <section id="activity" class="card overflow-hidden">
      <div class="summary-header">
        <div class="min-w-0">
          <h2 class="panel-title">{{ $t("Latest requests") }}</h2>
          <p class="mt-1 text-sm text-subtle">{{ $t("The newest {n} requests. Open one to see its full trace in the activity log.", { n: number(board.events.length) }) }}</p>
        </div>
        <div class="segmented" role="group" :aria-label="$t('Show')">
          <button type="button" class="segmented-item" :aria-pressed="filter === 'all'" @click="filter = 'all'">{{ $t("All") }}</button>
          <button type="button" class="segmented-item" :aria-pressed="filter === 'problems'" @click="filter = 'problems'">
            {{ $t("Problems") }} <span class="tabular-nums">{{ number(counts.problems) }}</span></button>
          <button type="button" class="segmented-item" :aria-pressed="filter === 'slow'" @click="filter = 'slow'">
            {{ $t("Slow") }} <span class="tabular-nums">{{ number(counts.slow) }}</span></button>
        </div>
      </div>
      <div id="monitor-events">
        <template v-if="events.length">
          <table class="tbl event-table table-fixed border-t border-line">
            <thead class="bg-muted/50">
              <tr><th class="w-[12%]">{{ $t("When") }}</th><th class="w-[23%]">{{ $t("Request") }}</th><th class="w-[17%]">{{ $t("From") }}</th>
                <th class="w-[17%]">{{ $t("To") }}</th><th class="w-[19%]">{{ $t("Result") }}</th><th class="w-[12%] text-right">{{ $t("Time taken") }}</th></tr>
            </thead>
            <tbody>
              <tr v-for="event in visibleEvents" :key="event.id" :class="{ 'row-new': fresh.has(event.id) }">
                <td class="text-xs text-subtle"><time :datetime="event.at" :title="new Date(event.at).toLocaleString(numberLocale())">{{ timeAgo(event.at) }}</time></td>
                <td><RouterLink :to="event.trace" class="link">{{ event.title }}</RouterLink>
                  <span v-if="event.kind !== 'chat'" class="mt-1 block text-xs text-subtle">{{ $t(KIND_LABEL[event.kind]) }}</span></td>
                <td>{{ event.source }}</td><td>{{ event.destination }}</td>
                <td><span :class="badgeClass(event.result.tone)">{{ event.result.label }}</span>
                  <p v-if="event.result.detail" class="mt-1 text-xs text-subtle">{{ event.result.detail }}</p></td>
                <td class="text-right tabular-nums" :class="{ 'text-warn': event.slow }">{{ event.duration }}</td>
              </tr>
            </tbody>
          </table>
          <ul class="event-list divide-y divide-line border-t border-line">
            <li v-for="event in visibleEvents" :key="event.id" class="px-4 py-3 sm:px-5" :class="{ 'row-new': fresh.has(event.id) }">
              <div class="flex items-start justify-between gap-2">
                <RouterLink :to="event.trace" class="link min-w-0 [overflow-wrap:anywhere]">{{ event.title }}</RouterLink>
                <span :class="badgeClass(event.result.tone)" class="shrink-0">{{ event.result.label }}</span>
              </div>
              <p class="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-subtle">
                <time :datetime="event.at" :title="new Date(event.at).toLocaleString(numberLocale())">{{ timeAgo(event.at) }}</time>
                <span v-if="event.kind !== 'chat'">{{ $t(KIND_LABEL[event.kind]) }}</span>
                <span class="inline-flex items-center gap-1 tabular-nums" :class="{ 'text-warn': event.slow }">
                  <AppIcon name="clock" :size="12" /><span class="sr-only">{{ $t("Time taken") }}</span>{{ event.duration }}</span>
              </p>
              <dl class="mt-2 grid grid-cols-[auto_minmax(0,1fr)] gap-x-2 gap-y-0.5 text-sm [overflow-wrap:anywhere]">
                <dt class="text-subtle">{{ $t("From") }}</dt><dd>{{ event.source }}</dd>
                <dt class="text-subtle">{{ $t("To") }}</dt><dd>{{ event.destination }}</dd>
              </dl>
              <p v-if="event.result.detail" class="mt-1.5 text-sm text-subtle">{{ event.result.detail }}</p>
            </li>
          </ul>
        </template>
        <p v-else class="border-t border-line px-4 py-6 text-center text-sm text-subtle">
          {{ filter === "all" ? $t("No requests in the {window}.", { window: windowText }) : filter === "problems" ? $t("No problems among the latest requests.")
            : $t("No slow requests among the latest ones.") }}</p>
      </div>
      <div v-if="events.length > PREVIEW_LIMIT" class="border-t border-line px-4 py-2 sm:px-5">
        <button type="button" class="disclosure" aria-controls="monitor-events" :aria-expanded="expanded.events" @click="expanded.events = !expanded.events">
          {{ expanded.events ? $t("Show less") : $t("Show all ({n})", { n: number(events.length) }) }}
          <AppIcon :name="expanded.events ? 'chevron-up' : 'chevron-down'" :size="14" />
        </button>
      </div>
    </section>

    <div class="inventory-grid grid items-start gap-5">
      <section class="card min-w-0">
        <div class="summary-header">
          <h2 class="panel-title">{{ $t("Where requests come from") }}</h2>
          <button v-if="sources.length > PREVIEW_LIMIT" type="button" class="disclosure" aria-controls="monitor-sources"
                  :aria-expanded="expanded.sources" @click="expanded.sources = !expanded.sources">
            {{ expanded.sources ? $t("Show less") : $t("Show all ({n})", { n: number(sources.length) }) }}
            <AppIcon :name="expanded.sources ? 'chevron-up' : 'chevron-down'" :size="14" />
          </button>
        </div>
        <ul v-if="sources.length" id="monitor-sources" class="inventory-list">
          <li v-for="source in (expanded.sources ? sources : sources.slice(0, PREVIEW_LIMIT))" :key="source.id" class="py-3">
            <div class="inventory-row">
              <span class="inventory-icon"><AppIcon :name="source.icon" :size="16" /></span>
              <div class="min-w-0 flex-1">
                <p class="inventory-title">{{ source.title }}</p>
                <p class="inventory-meta">{{ source.sub }}</p>
                <p class="inventory-state" :title="stateText(source.state, source.reason)">
                  <span class="state-dot" :class="STATE_DOT[source.state]" />
                  {{ source.reason ? stateText(source.state, source.reason) : STATE_LABEL[source.state] }}</p>
              </div>
              <div class="inventory-count">
                <p class="font-semibold text-ink">{{ number(source.requests) }}<span class="sr-only"> {{ $t("Requests") }}</span></p>
                <p v-if="source.blocked" class="text-xs text-warn">{{ $t("{n} refused", { n: number(source.blocked) }) }}</p>
                <p v-if="source.failed" class="text-xs text-bad">{{ $t("{n} failed", { n: number(source.failed) }) }}</p>
                <p v-if="!source.blocked && !source.failed" class="text-xs text-subtle">
                  {{ source.requests ? timeAgo(source.last_seen_at) : source.last_used_at ? $t("used {time}", { time: timeAgo(source.last_used_at) }) : $t("not used yet") }}</p>
              </div>
            </div>
            <div v-if="source.requests" class="traffic-bar" aria-hidden="true">
              <span :style="{ width: Math.min(source.share, 100) + '%' }" />
            </div>
          </li>
        </ul>
        <p v-else class="px-4 pb-5 text-sm text-subtle sm:px-5">{{ $t("No client keys or chat widgets yet.") }}</p>
      </section>

      <section class="card min-w-0">
        <div class="summary-header">
          <h2 class="panel-title">{{ $t("Where requests go") }}</h2>
          <button v-if="destinations.length > PREVIEW_LIMIT" type="button" class="disclosure" aria-controls="monitor-destinations"
                  :aria-expanded="expanded.destinations" @click="expanded.destinations = !expanded.destinations">
            {{ expanded.destinations ? $t("Show less") : $t("Show all ({n})", { n: number(destinations.length) }) }}
            <AppIcon :name="expanded.destinations ? 'chevron-up' : 'chevron-down'" :size="14" />
          </button>
        </div>
        <ul v-if="destinations.length" id="monitor-destinations" class="inventory-list">
          <li v-for="item in (expanded.destinations ? destinations : destinations.slice(0, PREVIEW_LIMIT))" :key="item.id">
            <component :is="item.to ? 'RouterLink' : 'div'" v-bind="item.to ? { to: item.to } : {}"
                       class="block rounded py-3" :class="{ 'hover:bg-muted/50': item.to }">
              <div class="inventory-row">
                <span class="inventory-icon"><AppIcon :name="item.icon" :size="16" /></span>
                <div class="min-w-0 flex-1">
                  <p class="inventory-title" :class="{ link: item.to }">{{ item.title }}</p>
                  <p class="inventory-meta">{{ item.sub }}</p>
                  <p class="inventory-state" :title="stateText(item.state, item.reason)">
                    <span class="state-dot" :class="STATE_DOT[item.state]" />
                    {{ item.reason ? stateText(item.state, item.reason) : STATE_LABEL[item.state] }}</p>
                </div>
                <div class="inventory-count">
                  <p class="font-semibold text-ink">{{ number(item.requests) }}<span class="sr-only"> {{ $t("Requests") }}</span></p>
                  <p class="text-xs" :class="item.failed ? 'text-bad' : 'text-subtle'">
                    {{ item.failed ? $t("{n} failed", { n: number(item.failed) }) : item.requests ? $t("all good") : $t("no requests") }}</p>
                </div>
              </div>
              <div v-if="item.requests" class="traffic-bar" aria-hidden="true"><span :style="{ width: item.share + '%' }" /></div>
            </component>
          </li>
        </ul>
        <p v-else class="px-4 pb-5 text-sm text-subtle sm:px-5">{{ $t("No request destinations yet.") }}</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.monitor-summary { container-type: inline-size; }
.metric-grid { @apply grid grid-cols-2 gap-3; }
.metric { @apply min-w-0 p-4; }
.metric-value { @apply mt-3; overflow-wrap: anywhere; }
.metric-hint { @apply mt-1; }
.metric { @apply flex flex-col transition-shadow hover:shadow-pop; }
.metric-hint { @apply flex-1; }
.row-new { animation: row-new 2.4s ease-out; }
@keyframes row-new { from { background-color: rgb(var(--ok) / 0.16); } to { background-color: transparent; } }
@media (prefers-reduced-motion: reduce) { .row-new { animation: none; } }
.summary-header { @apply flex flex-wrap items-center justify-between gap-3 p-4 sm:p-5; }
.panel-title { @apply text-lg font-semibold leading-tight tracking-tight; }
.disclosure { @apply inline-flex min-h-8 items-center gap-1.5 rounded-sm text-sm font-medium text-ink hover:underline; }
summary::-webkit-details-marker { display: none; }
details[open] > summary > .disclosure-icon { transform: rotate(180deg); }
.event-table { display: none; overflow-wrap: anywhere; }
.inventory-list { @apply divide-y divide-line border-t border-line px-4 sm:px-5; }
.inventory-row { @apply flex items-start gap-2.5; }
.inventory-icon { @apply grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-muted text-subtle; }
.inventory-title { @apply text-sm font-medium text-ink; overflow-wrap: anywhere; }
.inventory-meta { @apply mt-0.5 text-xs leading-relaxed text-subtle; overflow-wrap: anywhere; }
.inventory-state { @apply mt-1 flex items-center gap-1.5 text-xs text-subtle; }
.inventory-count { @apply max-w-[40%] text-right text-sm tabular-nums; overflow-wrap: anywhere; }
.state-dot { @apply h-2 w-2 shrink-0 rounded-full; }
.traffic-bar { @apply ml-[2.625rem] mt-2 h-1 overflow-hidden rounded-full bg-muted; }
.traffic-bar > span { @apply block h-full min-w-px rounded-full bg-chart-1; }

@container (max-width: 23rem) {
  .metric .metric-icon { display: none; }
}
@container (min-width: 41rem) {
  .inventory-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@container (min-width: 50rem) {
  .metric-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .metric-label { min-height: 2.25rem; }
  .analysis-grid { grid-template-columns: minmax(0, 1.65fr) minmax(0, 1fr); }
  .event-table { display: table; }
  .event-list { display: none; }
}
</style>
