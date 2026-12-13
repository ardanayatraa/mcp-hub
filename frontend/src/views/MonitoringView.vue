<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";

import LoadingSkeleton from "@/components/LoadingSkeleton.vue";
import MonitorBoard from "@/components/MonitorBoard.vue";
import MonitorSummary from "@/components/MonitorSummary.vue";
import { numberLocale } from "@/i18n";
import { ApiError } from "@/services/api";
import { hub, type MonitoringBoard } from "@/services/hub";
import { errorMessage } from "@/utils/format";

const POLL_MS = 4000;
const WINDOWS = [
  { key: "5m", label: "5 min" },
  { key: "1h", label: "1 hour" },
  { key: "24h", label: "24 hours" },
] as const;
const VIEW_STORE = "hub_monitor_view";

const board = ref<MonitoringBoard | null>(null);
const windowKey = ref("1h");
const view = ref<"summary" | "map">(localStorage.getItem(VIEW_STORE) === "map" ? "map" : "summary");
const paused = ref(false);
const error = ref("");
const stopped = ref(false);
const currentBoard = computed(() => board.value?.window === windowKey.value ? board.value : null);
const updatedTime = computed(() => currentBoard.value && new Date(currentBoard.value.as_of).toLocaleTimeString(numberLocale()));
let pending: AbortController | null = null;
let poll: ReturnType<typeof setInterval> | undefined;

async function load(background = true) {
  if (stopped.value || (background && (pending || paused.value || document.hidden))) return;
  pending?.abort();
  const request = new AbortController();
  pending = request;
  if (!background) error.value = "";
  try {
    const snapshot = await hub.monitoring(windowKey.value, request.signal);
    if (request.signal.aborted) return;
    board.value = snapshot;
    error.value = "";
  } catch (exc) {
    if (request.signal.aborted) return;
    error.value = errorMessage(exc);
    // A finished session will not come back by itself: stop asking until the page is opened again.
    if (exc instanceof ApiError && exc.status === 401) stopped.value = true;
  } finally {
    if (pending === request) pending = null;
  }
}
const resume = () => { void load(); };
onMounted(() => {
  void load(false);
  poll = setInterval(resume, POLL_MS);
  document.addEventListener("visibilitychange", resume);
});
onBeforeUnmount(() => {
  pending?.abort();
  clearInterval(poll);
  document.removeEventListener("visibilitychange", resume);
});
watch(windowKey, () => { void load(false); });
watch(paused, (value) => {
  if (!value) void load(false);
  else if (currentBoard.value) pending?.abort();
});
watch(view, (value) => { localStorage.setItem(VIEW_STORE, value); });

const status = computed(() => {
  if (stopped.value) return { text: "Stopped", dot: "bg-bad" };
  if (paused.value) return { text: "Paused", dot: "bg-subtle" };
  if (error.value) return { text: "Reconnecting…", dot: "bg-warn" };
  if (!currentBoard.value) return { text: "Loading", dot: "bg-subtle" };
  return { text: "Live updates", dot: "bg-ok" };
});
</script>

<template>
  <header class="mb-4 flex flex-wrap items-center justify-between gap-x-5 gap-y-2">
    <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
      <h1 class="text-2xl font-semibold tracking-tight text-ink sm:text-3xl">{{ $t("Monitoring") }}</h1>
      <span class="inline-flex items-center gap-2 rounded-full border border-line px-2.5 py-1 text-xs font-medium" role="status">
        <span class="h-2 w-2 rounded-full" :class="status.dot" aria-hidden="true" />{{ $t(status.text) }}
      </span>
    </div>
    <div class="flex flex-wrap items-center gap-3">
      <time v-if="currentBoard" :datetime="currentBoard.as_of" class="text-xs tabular-nums text-subtle"
            :title="new Date(currentBoard.as_of).toLocaleString(numberLocale())">{{ $t("Updated {time}", { time: updatedTime }) }}</time>
      <button type="button" class="btn-secondary btn-sm" :disabled="stopped" :aria-label="$t(paused ? 'Resume updates' : 'Pause updates')" @click="paused = !paused">
        <AppIcon :name="paused ? 'play' : 'pause'" :size="14" />{{ $t(paused ? "Resume" : "Pause") }}
      </button>
    </div>
  </header>

  <div class="mb-5 flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-b border-line pb-3">
    <div class="flex max-w-full flex-wrap gap-1" role="group" :aria-label="$t('View')">
      <button type="button" class="view-button" :aria-pressed="view === 'summary'" @click="view = 'summary'">
        <AppIcon name="chart" :size="16" />{{ $t("Summary") }}</button>
      <button type="button" class="view-button" :aria-pressed="view === 'map'" @click="view = 'map'">
        <AppIcon name="layers" :size="16" />{{ $t("Flow map") }}</button>
    </div>
    <div class="flex max-w-full flex-wrap items-center gap-2">
      <span id="monitor-window-label" class="text-xs font-medium text-subtle">{{ $t("Time window") }}</span>
      <div class="segmented" role="group" aria-labelledby="monitor-window-label">
        <button v-for="item in WINDOWS" :key="item.key" type="button" class="segmented-item h-8 px-2 sm:px-3" :disabled="stopped" :aria-pressed="windowKey === item.key"
                @click="windowKey = item.key">{{ $t(item.label) }}</button>
      </div>
    </div>
  </div>

  <p v-if="error" role="alert" class="mb-4 rounded-lg bg-bad-soft px-3 py-2 text-sm text-bad">
    {{ error }}<template v-if="stopped"> {{ $t("Sign in again to resume live updates.") }}</template>
  </p>

  <LoadingSkeleton v-if="!currentBoard && !error" variant="panel" :count="6" label="Loading the board" />
  <div v-if="board" v-show="currentBoard">
    <MonitorSummary v-if="view === 'summary'" :board="board" />
    <section v-else class="card overflow-hidden">
      <MonitorBoard :board="board" />
    </section>
  </div>
</template>

<style scoped>
.view-button {
  @apply inline-flex min-h-9 items-center gap-2 rounded-md px-3 text-sm font-medium text-subtle hover:bg-muted hover:text-ink;
}
.view-button[aria-pressed="true"] {
  @apply bg-brand text-brand-ink;
}
</style>
