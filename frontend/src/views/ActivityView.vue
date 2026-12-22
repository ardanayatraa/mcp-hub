<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";

import PageHeader from "@/components/PageHeader.vue";
import ToolName from "@/components/ToolName.vue";
import { hub, type AppSummary, type AuditRow } from "@/services/hub";
import { t } from "@/i18n";
import { useSession } from "@/stores/session";
import { useToast } from "@/stores/toast";
import { actionLabel, badgeClass, dateTime, errorMessage, resultTone, timeAgo } from "@/utils/format";

const route = useRoute();
const session = useSession();
const toast = useToast();
const rows = ref<AuditRow[]>([]);
const apps = ref<AppSummary[]>([]);
// The log stores ids only; names are resolved here for people allowed to see them.
const names = ref<Record<string, string>>({});

const CHAT_LABELS = { owner: "Owner / admin chat", member: "Member chat", visitor: "Visitor chat" } as const;

function actor(row: AuditRow): { kind: string; name: string } {
  const ref_ = row.actor_ref;
  const [kind, id] = ref_.split(":", 2);
  const label = row.chat ? CHAT_LABELS[row.chat]
    : ({ admin: "Admin", service: "Client key", anonymous: "Anonymous", system: "System", embed: "Embedded chat", "embed-guest": "Visitor chat" } as Record<string, string>)[kind] ?? kind;
  return { kind: t(label), name: names.value[ref_] ?? (id ? `${id.slice(0, 8)}…` : "") };
}
const filters = ref({ kind: "", chat: String(route.query.chat ?? ""), app_key: "", result: "", period: "7d", search: String(route.query.trace_id ?? route.query.search ?? "") });
const more = ref(false);
const loading = ref(false);
const PAGE = 50;

function query(before?: string) {
  const params = new URLSearchParams({ limit: String(PAGE) });
  const { kind, chat, app_key, result, period, search } = filters.value;
  if (kind) params.set("kind", kind);
  if (chat) params.set("chat", chat);
  if (app_key) params.set("app_key", app_key);
  if (result) params.set("result", result);
  if (period) params.set("period", period);
  if (search.startsWith("tr_")) params.set("trace_id", search.trim());
  else if (search) params.set("tool_key", search.trim());
  if (before) params.set("before", before);
  return params;
}

async function load(append = false) {
  loading.value = true;
  try {
    const page = await hub.activity(query(append ? rows.value[rows.value.length - 1]?.created_at : undefined));
    rows.value = append ? [...rows.value, ...page] : page;
    more.value = page.length === PAGE;
  } catch (exc) {
    toast.error(errorMessage(exc));
  } finally {
    loading.value = false;
  }
}

onMounted(async () => {
  void load();
  try {
    apps.value = await hub.apps();
    const keys = await hub.keys();
    const users = session.isRoot ? await hub.users() : [];
    names.value = Object.fromEntries([
      ...keys.map((key) => [`service:${key.id}`, key.name]),
      ...users.map((user) => [`admin:${user.id}`, user.email]),
      ...(session.user ? [[`admin:${session.user.id}`, session.user.email]] : []),
    ]);
  } catch { /* filters and names are a convenience */ }
});
watch(() => [filters.value.kind, filters.value.chat, filters.value.app_key, filters.value.result, filters.value.period], () => load());
</script>

<template>
  <PageHeader title="Activity" subtitle="Every call and admin change. Content and secrets are never stored." />

  <form class="mb-4 flex flex-wrap items-center gap-2" @submit.prevent="load()">
    <label class="min-w-[14rem] flex-1"><span class="sr-only">{{ $t("Search") }}</span>
      <span class="relative block"><AppIcon name="search" :size="14" class="pointer-events-none absolute left-2.5 top-2.5 text-subtle" />
        <input v-model="filters.search" class="input pl-8" :placeholder="$t('Tool name or trace id (tr_…)')" /></span></label>
    <label><span class="sr-only">{{ $t("Type") }}</span>
      <select v-model="filters.kind" class="input w-auto"><option value="">{{ $t("All events") }}</option><option value="calls">{{ $t("Tool calls") }}</option><option value="admin">{{ $t("Admin changes") }}</option></select></label>
    <label><span class="sr-only">{{ $t("Chat") }}</span>
      <select v-model="filters.chat" class="input w-auto"><option value="">{{ $t("Everyone") }}</option>
        <option value="owner">{{ $t("Owner / admin") }}</option><option value="member">{{ $t("Member / visitor") }}</option></select></label>
    <label><span class="sr-only">{{ $t("App") }}</span>
      <select v-model="filters.app_key" class="input w-auto max-w-[12rem]"><option value="">{{ $t("All apps") }}</option>
        <option v-for="app in apps" :key="app.id" :value="app.app_key">{{ app.name }}</option></select></label>
    <label><span class="sr-only">{{ $t("Result") }}</span>
        <select v-model="filters.result" class="input w-auto"><option value="">{{ $t("Any result") }}</option><option value="success">{{ $t("Success") }}</option><option value="denied">{{ $t("Denied") }}</option><option value="error">{{ $t("Error") }}</option></select>
</label>
    <label><span class="sr-only">{{ $t("Period") }}</span>
        <select v-model="filters.period" class="input w-20"><option value="24h">24h</option><option value="7d">7d</option><option value="30d">30d</option></select></label>
  </form>

  <div class="card overflow-x-auto">
    <table class="tbl">
      <thead><tr><th>{{ $t("When") }}</th><th>{{ $t("Event") }}</th><th>{{ $t("App") }}</th><th>{{ $t("Actor") }}</th><th>{{ $t("Result") }}</th><th>{{ $t("Time") }}</th><th>{{ $t("Trace") }}</th></tr></thead>
      <tbody>
        <tr v-for="row in rows" :key="row.trace_id + row.created_at + row.action">
          <td class="whitespace-nowrap text-xs" :title="dateTime(row.created_at)">{{ timeAgo(row.created_at) }}</td>
          <td class="max-w-[22rem]">
            <template v-if="row.tool"><p class="mb-1 text-xs text-subtle">{{ actionLabel(row.action) }}</p><ToolName :card="row.tool" size="sm" /></template>
            <template v-else><p class="text-sm">{{ actionLabel(row.action) }}</p><p v-if="row.tool_key" class="font-mono text-xs text-subtle">{{ row.tool_key }}</p></template>
          </td>
          <td class="text-xs">{{ row.app_key ?? "—" }}</td>
          <td class="max-w-[12rem] text-xs" :title="row.actor_ref">
            <p class="truncate">{{ actor(row).name }}</p><p class="text-subtle">{{ actor(row).kind }}</p></td>
          <td><span :class="badgeClass(resultTone(row.result))">{{ $t(row.result) }}</span>
            <p v-if="row.error_code" class="mt-1 text-xs text-subtle">{{ row.error_code }}</p></td>
          <td class="whitespace-nowrap text-xs text-subtle">{{ row.tool || row.duration_ms ? `${row.duration_ms ?? 0} ms` : "—" }}<template v-if="row.retry_count"> · {{ $t("{n} retry", { n: row.retry_count }) }}</template></td>
          <td class="font-mono text-xs"><span class="inline-flex items-center gap-1">{{ row.trace_id.slice(0, 12) }}…
            <button type="button" class="text-subtle hover:text-ink" :title="$t('Show only this trace')" @click="filters.search = row.trace_id; load()"><AppIcon name="search" :size="12" /></button></span></td>
        </tr>
        <tr v-if="!rows.length && !loading"><td colspan="7" class="py-10 text-center text-subtle">{{ $t("No activity for these filters.") }}</td></tr>
      </tbody>
    </table>
  </div>
  <div v-if="more" class="mt-4 text-center"><button class="btn-secondary" type="button" :disabled="loading" @click="load(true)">{{ $t("Load more") }}</button></div>
</template>
