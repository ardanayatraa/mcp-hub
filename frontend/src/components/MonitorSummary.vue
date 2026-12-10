<script setup lang="ts">
// The monitoring summary: what needs attention, the headline numbers, requests over time, where traffic came from
// and went, the most common problems in plain words, and the latest requests.
import { computed, ref } from "vue";

import MonitorTimeline from "@/components/MonitorTimeline.vue";
import { numberLocale, t } from "@/i18n";
import type { MonitorClient, MonitorEvent, MonitorState, MonitoringBoard } from "@/services/hub";
import { badgeClass, timeAgo } from "@/utils/format";
import { GATE_ORDER, GATES, STAGE_LABEL, WINDOW_TEXT, issueText, stateText, type Stage } from "@/utils/monitoring";

const props = defineProps<{ board: MonitoringBoard }>();

const SLOW_MS = 10_000;
const windowText = computed(() => WINDOW_TEXT[props.board.window] ?? t("this window"));
const totals = computed(() => props.board.totals);
const number = (value: number) => value.toLocaleString(numberLocale());
const percent = (part: number, whole: number) => (whole ? Math.round((part / whole) * 1000) / 10 : 0);

function duration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "—";
  return ms < 1000 ? t("{n} ms", { n: Math.round(ms) })
    : t("{n} s", { n: (ms / 1000).toLocaleString(numberLocale(), { maximumFractionDigits: ms < 10_000 ? 1 : 0 }) });
}

// The headline numbers.
const tiles = computed(() => {
  const all = totals.value;
  const response = props.board.response;
  return [
    { key: "requests", icon: "activity", label: t("Requests"), value: number(all.requests),
      hint: t("{n} per minute", { n: all.per_minute.toLocaleString(numberLocale()) }), tone: "" },
    { key: "success", icon: "check", label: t("Succeeded"), value: all.requests ? `${percent(all.passed, all.requests)}%` : "—",
      hint: all.requests ? t("{n} of {total} requests", { n: number(all.passed), total: number(all.requests) }) : t("No requests yet"),
      tone: all.requests && all.passed / all.requests < 0.8 ? "text-bad" : "" },
    { key: "blocked", icon: "shield", label: t("Refused by a check"), value: number(all.blocked),
      hint: t("security checks and limits"), tone: all.blocked ? "text-warn" : "" },
    { key: "failed", icon: "alert", label: t("Failed"), value: number(all.failed),
      hint: t("in the app, the AI model or the Hub"), tone: all.failed ? "text-bad" : "" },
    { key: "response", icon: "clock", label: t("Response time"), value: duration(response.average_ms),
      hint: response.p95_ms ? t("average · 95% under {time}", { time: duration(response.p95_ms) }) : t("average"), tone: "" },
  ];
});

// What needs attention, worst first. Each item links to where it is fixed.
interface Attention { tone: "bad" | "warn" | "info"; text: string; to: string }
const attention = computed<Attention[]>(() => {
  const items: Attention[] = [];
  const all = totals.value;
  if (all.requests >= 5 && all.failed / all.requests >= 0.2) {
    items.push({ tone: "bad", to: "#activity", text: t("{pct}% of requests failed in the {window}. See the problems below.",
                                                       { pct: percent(all.failed, all.requests), window: windowText.value }) });
  }
  for (const app of props.board.apps) {
    if (app.state === "warn") items.push({ tone: "bad", to: `/apps/${app.id}`, text: `${app.name}: ${stateText(app.state, app.reason)}` });
    else if (app.state === "off" && app.reason === "setup") items.push({ tone: "info", to: `/apps/${app.id}`, text: `${app.name}: ${stateText(app.state, app.reason)}` });
  }
  for (const model of props.board.models) {
    if (model.state === "off") items.push({ tone: "warn", to: "/providers", text: `${model.name}: ${stateText(model.state, model.reason)}` });
  }
  for (const client of props.board.clients) {
    if (client.kind === "key" && client.state === "off" && client.reason && client.reason !== "revoked") {
      items.push({ tone: "warn", to: client.app ? `/apps/${client.app}?tab=keys` : "/access",
                   text: `${client.name} (${client.app_name}): ${stateText(client.state, client.reason)}` });
    }
  }
  const order = { bad: 0, warn: 1, info: 2 };
  return items.sort((a, b) => order[a.tone] - order[b.tone]);
});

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
  filter.value === "all" || (filter.value === "problems" ? !!event.stopped_at : (event.duration_ms ?? 0) >= SLOW_MS)));
const counts = computed(() => ({
  problems: props.board.events.filter((event) => event.stopped_at).length,
  slow: props.board.events.filter((event) => (event.duration_ms ?? 0) >= SLOW_MS).length,
}));
const showTable = ref(false);
</script>

<template>
  <!-- What needs attention -->
  <section class="mb-6" aria-labelledby="attention-title">
    <h2 id="attention-title" class="sr-only">{{ $t("Needs attention") }}</h2>
    <div v-if="!attention.length" class="flex items-center gap-3 rounded-xl border border-line bg-ok-soft px-4 py-3 text-sm text-ink">
      <span class="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-ok text-surface"><AppIcon name="check" :size="15" /></span>
      <span><strong class="font-semibold">{{ $t("Everything is working.") }}</strong>
        {{ $t("No app, model or key needs attention.") }}</span>
    </div>
    <ul v-else class="space-y-2">
      <li v-for="(item, index) in attention" :key="index">
        <component :is="item.to.startsWith('#') ? 'a' : 'RouterLink'" v-bind="item.to.startsWith('#') ? { href: item.to } : { to: item.to }"
                   class="flex items-center gap-3 rounded-xl border px-4 py-3 text-sm transition-colors hover:bg-muted/40"
                   :class="item.tone === 'bad' ? 'border-bad/40 bg-bad-soft' : item.tone === 'warn' ? 'border-warn/40 bg-warn-soft' : 'border-line bg-surface'">
          <AppIcon :name="item.tone === 'info' ? 'info' : 'alert'" :size="16"
                   :class="item.tone === 'bad' ? 'text-bad' : item.tone === 'warn' ? 'text-warn' : 'text-subtle'" />
          <span class="min-w-0 flex-1 text-ink">{{ item.text }}</span>
          <AppIcon name="chevron-right" :size="14" class="shrink-0 text-subtle" />
        </component>
      </li>
    </ul>
  </section>

  <!-- Headline numbers -->
  <section class="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5" :aria-label="$t('Headline numbers')">
    <div v-for="tile in tiles" :key="tile.key" class="card">
      <div class="flex items-center justify-between gap-2 px-5 pt-5">
        <p class="truncate text-sm font-medium">{{ tile.label }}</p>
        <AppIcon :name="tile.icon" :size="16" class="text-subtle" />
      </div>
      <div class="px-5 pb-5 pt-2">
        <p class="text-2xl font-semibold" :class="tile.tone">{{ tile.value }}</p>
        <p class="mt-1 text-xs text-subtle">{{ tile.hint }}</p>
      </div>
    </div>
  </section>

  <!-- Requests over time -->
  <section class="card mb-6">
    <div class="flex flex-wrap items-start justify-between gap-3 p-6 pb-4">
      <div class="min-w-0">
        <h2 class="card-title">{{ $t("Requests over time") }}</h2>
        <p class="card-description mt-1.5">{{ $t("Every request in the {window}: succeeded, refused by a check, or failed.", { window: windowText }) }}</p>
      </div>
      <div class="segmented" role="group" :aria-label="$t('View')">
        <button type="button" class="segmented-item" :aria-pressed="!showTable" @click="showTable = false">{{ $t("Chart") }}</button>
        <button type="button" class="segmented-item" :aria-pressed="showTable" @click="showTable = true">{{ $t("Table") }}</button>
      </div>
    </div>
    <div class="px-6 pb-6">
      <MonitorTimeline :buckets="board.timeline" :bucket-seconds="board.bucket_seconds" :table="showTable" />
    </div>
  </section>

  <!-- From where, to where -->
  <div class="mb-6 grid gap-6 lg:grid-cols-2">
    <section class="card min-w-0">
      <div class="p-6 pb-3">
        <h2 class="card-title">{{ $t("Where requests come from") }}</h2>
        <p class="card-description mt-1.5">{{ $t("App servers with a client key, and each app's chat widget.") }}</p>
      </div>
      <ul v-if="sources.length" class="flex flex-col gap-1 px-4 pb-5">
        <li v-for="source in sources" :key="source.id" class="rounded-lg px-2 py-2.5" :class="source.state === 'off' ? 'opacity-60' : ''">
          <div class="flex items-center gap-3">
            <span class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-muted text-subtle"><AppIcon :name="source.icon" :size="15" /></span>
            <div class="min-w-0 flex-1">
              <p class="flex items-center gap-2 truncate text-sm font-medium text-ink">
                <span class="h-2 w-2 shrink-0 rounded-full" :class="STATE_DOT[source.state]" :title="stateText(source.state, source.reason)" />
                <span class="truncate">{{ source.title }}</span>
              </p>
              <p class="truncate text-xs text-subtle">{{ source.sub }}</p>
            </div>
            <div class="shrink-0 text-right">
              <p class="text-sm font-semibold tabular-nums text-ink">{{ number(source.requests) }}</p>
              <p class="text-xs tabular-nums text-subtle">
                <template v-if="source.blocked || source.failed">
                  <span v-if="source.blocked" class="text-warn">{{ $t("{n} refused", { n: source.blocked }) }}</span>
                  <span v-if="source.blocked && source.failed"> · </span>
                  <span v-if="source.failed" class="text-bad">{{ $t("{n} failed", { n: source.failed }) }}</span>
                </template>
                <template v-else-if="source.requests">{{ timeAgo(source.last_seen_at) }}</template>
                <template v-else>{{ source.last_used_at ? $t("used {time}", { time: timeAgo(source.last_used_at) }) : $t("not used yet") }}</template>
              </p>
            </div>
          </div>
          <div v-if="source.requests" class="ml-11 mt-2 h-1.5 overflow-hidden rounded-full bg-muted" aria-hidden="true">
            <span class="block h-full rounded-full bg-chart-1" :style="{ width: `${Math.max(2, source.share)}%` }" />
          </div>
        </li>
      </ul>
      <p v-else class="px-6 pb-6 text-sm text-subtle">{{ $t("No client keys or chat widgets yet.") }}</p>
    </section>

    <section class="card min-w-0">
      <div class="p-6 pb-3">
        <h2 class="card-title">{{ $t("Where requests go") }}</h2>
        <p class="card-description mt-1.5">{{ $t("Connected apps that answered with data, and AI models that wrote chat answers.") }}</p>
      </div>
      <ul class="flex flex-col gap-1 px-4 pb-5">
        <li v-for="item in destinations" :key="item.id">
          <component :is="item.to ? 'RouterLink' : 'div'" v-bind="item.to ? { to: item.to } : {}"
                     class="block rounded-lg px-2 py-2.5" :class="[item.to ? 'transition-colors hover:bg-muted/50' : '', item.state === 'off' ? 'opacity-60' : '']">
            <div class="flex items-center gap-3">
              <span class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-muted text-subtle"><AppIcon :name="item.icon" :size="15" /></span>
              <div class="min-w-0 flex-1">
                <p class="flex items-center gap-2 truncate text-sm font-medium text-ink">
                  <span class="h-2 w-2 shrink-0 rounded-full" :class="STATE_DOT[item.state]" :title="stateText(item.state, item.reason)" />
                  <span class="truncate">{{ item.title }}</span>
                </p>
                <p class="truncate text-xs" :class="item.state === 'warn' || item.state === 'off' ? 'text-bad' : 'text-subtle'">
                  {{ item.state === 'warn' || item.state === 'off' ? stateText(item.state, item.reason) : item.sub }}</p>
              </div>
              <div class="shrink-0 text-right">
                <p class="text-sm font-semibold tabular-nums text-ink">{{ number(item.requests) }}</p>
                <p class="text-xs tabular-nums" :class="item.failed ? 'text-bad' : 'text-subtle'">
                  {{ item.failed ? $t("{n} failed", { n: item.failed }) : item.requests ? $t("all good") : $t("no requests") }}</p>
              </div>
            </div>
            <div v-if="item.requests" class="ml-11 mt-2 h-1.5 overflow-hidden rounded-full bg-muted" aria-hidden="true">
              <span class="block h-full rounded-full bg-chart-1" :style="{ width: `${Math.max(2, item.share)}%` }" />
            </div>
          </component>
        </li>
      </ul>
    </section>
  </div>

  <!-- Problems and the checks -->
  <section class="card mb-6">
    <div class="p-6 pb-4">
      <h2 class="card-title">{{ $t("Most common problems") }}</h2>
      <p class="card-description mt-1.5">{{ $t("Why requests were refused or failed in the {window}, and what to do.", { window: windowText }) }}</p>
    </div>
    <div class="px-6 pb-6">
      <p v-if="!issues.length" class="flex items-center gap-2 rounded-lg border border-dashed border-line px-4 py-6 text-sm text-subtle">
        <AppIcon name="check" :size="15" class="text-ok" />{{ $t("No refused or failed requests.") }}</p>
      <ul v-else class="divide-y divide-line rounded-lg border border-line">
        <li v-for="issue in issues" :key="issue.code" class="flex items-start gap-3 px-4 py-3">
          <span :class="badgeClass(issue.refused ? 'warn' : 'bad')" class="mt-0.5 shrink-0 tabular-nums">{{ number(issue.count) }}×</span>
          <div class="min-w-0 flex-1">
            <p class="text-sm font-medium text-ink">{{ issue.what }}</p>
            <p class="mt-0.5 text-xs text-subtle">
              {{ issue.stageLabel }} · <span class="font-mono">{{ issue.code }}</span><template v-if="issue.fix"> · {{ issue.fix }}</template></p>
          </div>
        </li>
      </ul>

      <h3 class="mb-2 mt-6 text-sm font-medium text-ink">{{ $t("Checks every request passes") }}</h3>
      <ol class="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <li v-for="(gate, index) in gates" :key="gate.key" class="rounded-lg border border-line p-3">
          <p class="flex items-center gap-2 text-sm font-medium text-ink">
            <span class="flex h-5 w-5 items-center justify-center rounded-full bg-muted text-[11px] tabular-nums text-subtle">{{ index + 1 }}</span>
            <AppIcon :name="gate.icon" :size="14" class="text-subtle" />{{ gate.name }}
            <span class="ml-auto text-xs tabular-nums" :class="gate.stopped ? 'text-warn' : 'text-subtle'">
              {{ gate.stopped ? $t("{n} refused", { n: gate.stopped }) : $t("none refused") }}</span>
          </p>
          <p class="mt-1.5 text-xs leading-relaxed text-subtle">{{ gate.help }}</p>
        </li>
      </ol>
    </div>
  </section>

  <!-- Latest requests -->
  <section id="activity" class="card">
    <div class="flex flex-wrap items-start justify-between gap-3 p-6 pb-4">
      <div class="min-w-0">
        <h2 class="card-title">{{ $t("Latest requests") }}</h2>
        <p class="card-description mt-1.5">{{ $t("The newest {n} requests. Open one to see its full trace in the activity log.", { n: board.events.length }) }}</p>
      </div>
      <div class="segmented" role="group" :aria-label="$t('Show')">
        <button type="button" class="segmented-item" :aria-pressed="filter === 'all'" @click="filter = 'all'">{{ $t("All") }}</button>
        <button type="button" class="segmented-item" :aria-pressed="filter === 'problems'" @click="filter = 'problems'">
          {{ $t("Problems") }} <span class="text-xs tabular-nums text-subtle">{{ counts.problems }}</span></button>
        <button type="button" class="segmented-item" :aria-pressed="filter === 'slow'" @click="filter = 'slow'">
          {{ $t("Slow") }} <span class="text-xs tabular-nums text-subtle">{{ counts.slow }}</span></button>
      </div>
    </div>
    <div class="overflow-x-auto px-6 pb-6">
      <table v-if="events.length" class="tbl">
        <thead>
          <tr><th>{{ $t("When") }}</th><th>{{ $t("Request") }}</th><th>{{ $t("From") }}</th><th>{{ $t("To") }}</th>
            <th>{{ $t("Result") }}</th><th class="text-right">{{ $t("Time taken") }}</th></tr>
        </thead>
        <tbody>
          <tr v-for="event in events" :key="event.id">
            <td class="whitespace-nowrap text-xs text-subtle" :title="new Date(event.at).toLocaleString(numberLocale())">{{ timeAgo(event.at) }}</td>
            <td class="max-w-[16rem]">
              <RouterLink :to="{ path: '/activity', query: { trace_id: event.trace_id } }" class="link block truncate text-sm">{{ event.kind === "chat" ? $t(event.label) : event.label }}</RouterLink>
              <span v-if="event.kind !== 'chat'" class="text-xs text-subtle">{{ $t(KIND_LABEL[event.kind]) }}</span>
            </td>
            <td class="max-w-[14rem] truncate text-sm">{{ from(event) }}</td>
            <td class="max-w-[12rem] truncate text-sm">{{ to(event) }}</td>
            <td class="max-w-[20rem]">
              <span :class="badgeClass(outcome(event).tone)">{{ outcome(event).label }}</span>
              <p v-if="outcome(event).detail" class="mt-1 truncate text-xs text-subtle" :title="outcome(event).detail">{{ outcome(event).detail }}</p>
            </td>
            <td class="whitespace-nowrap text-right text-sm tabular-nums" :class="(event.duration_ms ?? 0) >= SLOW_MS ? 'text-warn' : ''">
              {{ duration(event.duration_ms) }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="rounded-lg border border-dashed border-line px-4 py-8 text-center text-sm text-subtle">
        {{ filter === "all" ? $t("No requests in the {window}.", { window: windowText }) : filter === "problems" ? $t("No problems among the latest requests.")
          : $t("No slow requests among the latest ones.") }}</p>
    </div>
  </section>
</template>
