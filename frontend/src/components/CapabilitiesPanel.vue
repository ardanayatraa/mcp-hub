<script setup lang="ts">
import { computed } from "vue";

import CopyButton from "@/components/CopyButton.vue";
import type { Capabilities, CapabilityApp } from "@/services/hub";
import { numberLocale, plural as countOf, t } from "@/i18n";
import { appStatus, badgeClass } from "@/utils/format";
import { kindStyle } from "@/utils/toolKinds";

// Everything this MCP Hub can do right now, in plain words with the technical detail underneath.
const props = defineProps<{ data: Capabilities }>();

const OPERATORS: Record<string, string> = {
  eq: "equals", ne: "is not", in: "one of", gt: "greater than", gte: "at least", lt: "less than", lte: "at most",
  between: "between", contains: "contains", is_null: "is empty", not_null: "has a value",
};
const KINDS = ["list", "count", "get", "read", "report", "create", "update", "delete"];
const READS = ["list", "count", "get", "read"];
const WRITES = ["create", "update", "delete"];

const sum = (counts: Record<string, number>, kinds: string[]) => kinds.reduce((total, name) => total + (counts[name] ?? 0), 0);
const plural = (count: number, word: string) => countOf(count, `{count} ${word}`, `{count} ${word}s`);
const bytes = (value: number) => (value >= 1_048_576 ? `${+(value / 1_048_576).toFixed(1)} MB` : `${Math.round(value / 1024)} KB`);

const totals = computed(() => {
  const s = props.data.summary;
  return { reads: sum(s.by_kind, READS), writes: sum(s.by_kind, WRITES), calls: Object.values(props.data.usage).reduce((a, b) => a + b, 0) };
});

const stats = computed(() => {
  const s = props.data.summary;
  return [
    { label: t("Apps connected"), icon: "apps", value: s.apps, hint: t("{n} active", { n: s.apps_active }) },
    { label: t("Live tools"), icon: "tools", value: s.tools_live, suffix: t("of {n}", { n: s.tools_total }), hint: s.switched_off ? t("{n} switched off", { n: s.switched_off }) : t("None switched off") },
    { label: t("Data sources on"), icon: "database", value: s.data_sources_on, hint: t("Readable by AI clients") },
    { label: t("Calls (7 days)"), icon: "activity", value: totals.value.calls, hint: t("Every tool, every app") },
    { label: t("Skills"), icon: "book", value: s.skills, hint: t("Ready-made prompts") },
    { label: t("Memory"), icon: "sparkles", value: s.memory_apps, suffix: t(s.memory_apps === 1 ? "app" : "apps"), hint: t("Remembers each user") },
    { label: t("AI chat"), icon: "chat", value: s.chat_apps, suffix: t(s.chat_apps === 1 ? "app" : "apps"), hint: t("Chat built into the app") },
    { label: t("Client keys"), icon: "key", value: s.client_keys, hint: t("{n} may propose changes", { n: s.write_keys }) },
  ];
});

const cards = computed(() => {
  const { summary: s, report: r, limits: l, protocol: p } = props.data;
  return [
    {
      icon: "table", tone: "bg-chart-1/10 text-chart-1", title: t("Read data"), status: plural(totals.value.reads, "live tool"),
      text: t("Answers questions from app records: list with filters, sorting and pages, count, or look up one record."),
      points: [t("Up to {n} records per page", { n: l.page_size }), t("Runs as the signed-in user, so people only see their own data"),
        t("list_data_sources tells the AI which fields it may filter, group or total")],
    },
    {
      icon: "chart", tone: "bg-chart-2/10 text-chart-2", title: t("Reports and analytics"), status: t("Always on"),
      text: t("run_report totals, averages and groups any allowed data source, with no custom tool needed."),
      points: [t("Group by up to {group} fields, {metrics} totals and {filters} filters per report", { group: r.max_group_by, metrics: r.max_metrics, filters: r.max_filters }),
        t("Returns up to {rows} rows, reads up to {records} records", { rows: r.max_rows, records: r.max_records_read.toLocaleString(numberLocale()) }), t("Stops after {n} seconds", { n: r.timeout_seconds })],
      report: true,
    },
    {
      icon: "pencil", tone: "bg-warn/10 text-warn", title: t("Create, update and delete"), status: plural(totals.value.writes, "live tool"),
      text: t("Nothing changes straight away. The app answers with a proposal, and the person confirms or cancels it in the app."),
      points: [t("Needs a client key allowed to propose changes ({a} of {b})", { a: s.write_keys, b: s.client_keys }),
        t("Each request carries an Idempotency-Key, so a retry never applies a change twice"), t("Every proposal and decision is in Activity")],
      kinds: WRITES,
    },
    {
      icon: "book", tone: "bg-chart-1/10 text-chart-1", title: t("Skills"), status: plural(s.skills, "skill"),
      text: t("Saved instructions that AI clients load as MCP prompts, so a common job runs the same way every time."),
      points: [t("Listed with prompts/list, loaded with prompts/get"), t("Can take arguments, such as a period or a customer")],
    },
    {
      icon: "sparkles", tone: "bg-chart-2/10 text-chart-2", title: t("Memory"), status: s.memory_apps ? t("On in {apps}", { apps: plural(s.memory_apps, "app") }) : t("Off everywhere"),
      text: t("Opt-in per app. The AI can save, recall and forget short notes and preferences for each user."),
      points: [t("Belongs to the signed-in user, never shared between users"), t("Encrypted, expires after the app's retention period"),
        t("Hidden from Hub administrators")],
    },
    {
      icon: "chat", tone: "bg-brand/10 text-brand", title: t("AI chat"), status: s.chat_apps ? t("On in {apps}", { apps: plural(s.chat_apps, "app") }) : t("Off everywhere"),
      text: t("A chat apps build into their own screens. It streams answers, uses the same tools and asks before any change."),
      points: [t("Claude or any OpenAI-compatible provider, models listed automatically"), p.chat, t("Up to {limit}", { limit: l.chat_messages })],
    },
    {
      icon: "power", tone: "bg-muted text-ink", title: t("Tool switches"), status: s.switched_off ? t("{n} switched off", { n: s.switched_off }) : t("All tools on"),
      text: t("Turn any tool off for one app without deleting it. AI clients stop seeing it on their next request."),
      points: [t("Per app, from the app's Tools tab"), t("Switched-off tools keep their settings and history")],
    },
    {
      icon: "shield", tone: "bg-ok/10 text-ok", title: t("Safety"), status: t("Always on"),
      text: t("Every call is checked before it reaches the app, and recorded after."),
      points: [t("Rate limit: {limit}", { limit: l.tool_calls }), t("Requests up to {size}", { size: bytes(l.payload_bytes) }), t("Personal data is checked on the way in and out"),
        t("Signed user context: {value}", { value: p.user_context })],
    },
  ];
});

const protocol = computed(() => {
  const p = props.data.protocol;
  return [
    { label: t("Transport"), value: p.transport },
    { label: t("Authentication"), value: p.auth, mono: true },
    { label: t("User context"), value: p.user_context },
    { label: t("Hub → app"), value: p.app_auth },
    { label: t("Chat API"), value: p.chat },
    { label: t("Built on"), value: p.sdk },
    { label: t("Hub version"), value: props.data.version },
  ];
});

function reads(app: CapabilityApp) {
  return sum(app.kinds, READS);
}
</script>

<template>
  <div class="space-y-8">
    <section class="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
      <div v-for="stat in stats" :key="stat.label" class="card">
        <div class="flex items-center justify-between gap-2 p-4 pb-1 sm:p-5 sm:pb-1">
          <p class="truncate text-sm font-medium">{{ stat.label }}</p>
          <AppIcon :name="stat.icon" :size="18" class="text-subtle" />
        </div>
        <div class="px-4 pb-4 sm:px-5 sm:pb-5">
          <p class="text-2xl font-semibold tabular-nums">{{ stat.value.toLocaleString(numberLocale()) }}<span v-if="stat.suffix" class="ml-1 text-sm font-normal text-subtle">{{ stat.suffix }}</span></p>
          <p class="mt-1 text-xs text-subtle">{{ stat.hint }}</p>
        </div>
      </div>
    </section>

    <section>
      <h2 class="mb-1 font-semibold">{{ $t("Live tools by kind") }}</h2>
      <p class="mb-3 text-sm text-subtle">{{ $t("App tools that AI clients can call right now, not counting the Hub's own tools.") }}</p>
      <div class="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-8">
        <div v-for="name in KINDS" :key="name" class="card flex items-center gap-3 p-3">
          <span class="grid h-9 w-9 shrink-0 place-items-center rounded-md" :class="kindStyle(name).tile"><AppIcon :name="kindStyle(name).icon" :size="16" /></span>
          <span class="min-w-0"><span class="block text-lg font-semibold leading-tight tabular-nums">{{ data.summary.by_kind[name] ?? 0 }}</span>
            <span class="block truncate text-xs text-subtle">{{ $t(kindStyle(name).label) }}</span></span>
        </div>
      </div>
    </section>

    <section>
      <h2 class="mb-1 font-semibold">{{ $t("What this MCP can do") }}</h2>
      <p class="mb-3 text-sm text-subtle">{{ $t("Each capability, what it means for people using it, and how it works.") }}</p>
      <div class="grid gap-4 lg:grid-cols-2">
        <article v-for="card in cards" :key="card.title" class="card card-pad">
          <div class="mb-3 flex items-start gap-3">
            <span class="grid h-10 w-10 shrink-0 place-items-center rounded-lg" :class="card.tone"><AppIcon :name="card.icon" :size="18" /></span>
            <div class="min-w-0 flex-1">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <h3 class="font-semibold">{{ card.title }}</h3>
                <span class="badge-outline">{{ card.status }}</span>
              </div>
              <p class="mt-1 text-sm text-subtle">{{ card.text }}</p>
            </div>
          </div>
          <ul class="space-y-1.5 text-sm">
            <li v-for="point in card.points" :key="point" class="flex gap-2"><AppIcon name="check" :size="14" class="mt-0.5 shrink-0 text-ok" />{{ point }}</li>
          </ul>
          <div v-if="card.kinds" class="mt-3 flex flex-wrap gap-2">
            <span v-for="name in card.kinds" :key="name" class="badge-neutral"><AppIcon :name="kindStyle(name).icon" :size="12" />
              {{ $t(kindStyle(name).label) }} · {{ data.summary.by_kind[name] ?? 0 }}</span>
          </div>
          <div v-if="card.report" class="mt-4 space-y-3 border-t border-line pt-4">
            <div>
              <p class="mb-1.5 text-xs font-medium text-subtle">{{ $t("Filters") }}</p>
              <div class="flex flex-wrap gap-1.5">
                <span v-for="op in data.report.filters" :key="op" class="badge-outline" :title="op"><code class="font-mono">{{ op }}</code>
                  <span class="font-normal text-subtle">{{ OPERATORS[op] ? $t(OPERATORS[op]) : op }}</span></span>
              </div>
            </div>
            <div class="grid gap-3 sm:grid-cols-2">
              <div><p class="mb-1.5 text-xs font-medium text-subtle">{{ $t("Totals") }}</p>
                <div class="flex flex-wrap gap-1.5"><code v-for="metric in data.report.metrics" :key="metric" class="code">{{ metric }}</code></div></div>
              <div><p class="mb-1.5 text-xs font-medium text-subtle">{{ $t("Time buckets") }}</p>
                <div class="flex flex-wrap gap-1.5"><code v-for="interval in data.report.intervals" :key="interval" class="code">{{ interval }}</code></div></div>
            </div>
            <RouterLink to="/tools/report" class="link inline-block text-xs">{{ $t("Try it in the report playground →") }}</RouterLink>
          </div>
        </article>
      </div>
    </section>

    <section class="card">
      <div class="card-header pb-4">
        <h2 class="card-title">{{ $t("How AI clients connect") }}</h2>
        <p class="card-description">{{ $t("Any MCP client (Claude, Cursor, your own agent) connects with these settings.") }}</p>
      </div>
      <dl class="divide-y divide-line border-t border-line text-sm">
        <div class="grid gap-1 px-6 py-3 sm:grid-cols-[10rem_1fr] sm:items-center">
          <dt class="text-subtle">{{ $t("MCP endpoint") }}</dt>
          <dd class="flex flex-wrap items-center gap-2"><code class="code break-all">{{ data.protocol.endpoint }}</code>
            <CopyButton :text="data.protocol.endpoint" /></dd>
        </div>
        <div class="grid gap-1 px-6 py-3 sm:grid-cols-[10rem_1fr] sm:items-center">
          <dt class="text-subtle">{{ $t("Methods") }}</dt>
          <dd class="flex flex-wrap gap-1.5"><code v-for="method in data.protocol.methods" :key="method" class="code">{{ method }}</code></dd>
        </div>
        <div v-for="row in protocol" :key="row.label" class="grid gap-1 px-6 py-3 sm:grid-cols-[10rem_1fr] sm:items-center">
          <dt class="text-subtle">{{ row.label }}</dt>
          <dd><code v-if="row.mono" class="code">{{ row.value }}</code><template v-else>{{ row.value }}</template></dd>
        </div>
      </dl>
    </section>

    <section>
      <h2 class="mb-1 font-semibold">{{ $t("By app") }}</h2>
      <p class="mb-3 text-sm text-subtle">{{ $t("What each app lets AI clients do. Numbers are live tools; switched-off and draft tools are left out.") }}</p>
      <div class="card overflow-x-auto">
        <table class="tbl">
          <thead>
            <tr>
              <th>{{ $t("App") }}</th><th>{{ $t("Status") }}</th><th class="text-right">{{ $t("Data sources") }}</th><th class="text-right">{{ $t("Live tools") }}</th>
              <th class="text-center">{{ $t("Read") }}</th><th class="text-center">{{ $t("Report") }}</th><th class="text-center">{{ $t("Create") }}</th>
              <th class="text-center">{{ $t("Update") }}</th><th class="text-center">{{ $t("Delete") }}</th><th class="text-center">{{ $t("Skills") }}</th>
              <th class="text-center">{{ $t("Memory") }}</th><th>{{ $t("AI chat") }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="app in data.apps" :key="app.connector_id">
              <td><RouterLink :to="`/apps/${app.connector_id}`" class="font-medium hover:underline">{{ app.name }}</RouterLink>
                <span class="block font-mono text-xs text-subtle">{{ app.app_key }}</span></td>
              <td><span :class="badgeClass(appStatus[app.status]?.tone ?? 'neutral')">{{ appStatus[app.status]?.label ?? app.status }}</span></td>
              <td class="text-right tabular-nums">{{ app.sources_on }}</td>
              <td class="text-right tabular-nums"><span class="font-medium">{{ app.tools_live }}</span><span class="text-subtle"> / {{ app.tools_total }}</span>
                <span v-if="app.switched_off" class="block text-xs text-subtle">{{ $t("{n} off", { n: app.switched_off }) }}</span></td>
              <td v-for="(count, index) in [reads(app), app.kinds.report, app.kinds.create, app.kinds.update, app.kinds.delete, app.skills]" :key="index"
                  class="text-center tabular-nums" :class="count ? '' : 'text-subtle/60'">{{ count || "—" }}</td>
              <td class="text-center"><AppIcon v-if="app.memory" name="check" :size="16" class="inline text-ok" :aria-label="$t('On')" />
                <span v-else class="text-subtle/60" :aria-label="$t('Off')">—</span></td>
              <td class="text-xs"><template v-if="app.chat"><span class="text-ok">{{ $t("On") }}</span>
                <span class="block max-w-[12rem] truncate text-subtle" :title="app.chat_model ?? ''">{{ app.chat_model }}</span></template>
                <span v-else class="text-subtle/60">—</span></td>
            </tr>
            <tr v-if="!data.apps.length"><td colspan="12" class="py-10 text-center text-subtle">{{ $t("No apps connected yet.") }}</td></tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>
