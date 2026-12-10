<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";

import LoadingSkeleton from "@/components/LoadingSkeleton.vue";
import MonitorBoard from "@/components/MonitorBoard.vue";
import MonitorSummary from "@/components/MonitorSummary.vue";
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
const loading = ref(false);
let pending = false;
let poll: ReturnType<typeof setInterval> | undefined;

async function load(background = true) {
  if (pending || stopped.value || (background && (paused.value || document.hidden))) return;
  pending = true;
  if (!background) loading.value = true;
  try {
    board.value = await hub.monitoring(windowKey.value);
    error.value = "";
  } catch (exc) {
    error.value = errorMessage(exc);
    // A finished session will not come back by itself: stop asking until the page is opened again.
    if (exc instanceof ApiError && exc.status === 401) stopped.value = true;
  } finally {
    pending = false;
    loading.value = false;
  }
}
const resume = () => { void load(); };
onMounted(() => {
  void load(false);
  poll = setInterval(resume, POLL_MS);
  document.addEventListener("visibilitychange", resume);
});
onBeforeUnmount(() => {
  clearInterval(poll);
  document.removeEventListener("visibilitychange", resume);
});
watch(windowKey, () => { void load(false); });
watch(paused, (value) => { if (!value) void load(); });
watch(view, (value) => { localStorage.setItem(VIEW_STORE, value); });

const status = computed(() => {
  if (stopped.value) return { text: "Stopped", dot: "bg-bad" };
  if (error.value) return { text: "Reconnecting…", dot: "bg-warn" };
  if (paused.value) return { text: "Paused", dot: "bg-subtle" };
  return { text: "Live", dot: "bg-ok" };
});
</script>

<template>
  <div class="mb-5 flex flex-wrap items-end justify-between gap-4">
    <div class="min-w-0">
      <h1 class="text-2xl font-semibold tracking-tight text-ink">{{ $t("Monitoring") }}</h1>
      <p class="mt-1 text-sm text-subtle">{{ $t("What the Hub is doing right now: requests, problems and response times. Updates every few seconds.") }}</p>
    </div>
    <!-- One row of controls for both views. -->
    <div class="flex flex-wrap items-center gap-2">
      <div class="flex items-center gap-1 rounded-lg border border-line bg-surface p-1">
        <span class="inline-flex items-center gap-2 px-2 text-xs text-subtle" role="status" aria-live="polite">
          <span class="relative flex h-2.5 w-2.5">
            <span v-if="status.text === 'Live'" class="absolute inline-flex h-full w-full rounded-full bg-ok opacity-60 motion-safe:animate-ping" />
            <span class="relative inline-flex h-2.5 w-2.5 rounded-full" :class="status.dot" />
          </span>
          {{ $t(status.text) }}
        </span>
        <button type="button" class="btn-ghost btn-icon h-8 w-8" :disabled="stopped" :title="$t(paused ? 'Resume' : 'Pause')"
                :aria-label="$t(paused ? 'Resume' : 'Pause')" @click="paused = !paused">
          <AppIcon :name="paused ? 'play' : 'pause'" :size="14" />
        </button>
      </div>
      <div class="segmented" role="group" :aria-label="$t('Time window')">
        <button v-for="item in WINDOWS" :key="item.key" type="button" class="segmented-item" :aria-pressed="windowKey === item.key"
                @click="windowKey = item.key">{{ $t(item.label) }}</button>
      </div>
      <div class="segmented" role="tablist" :aria-label="$t('View')">
        <button type="button" role="tab" class="segmented-item" :aria-selected="view === 'summary'" @click="view = 'summary'">
          <AppIcon name="chart" :size="14" />{{ $t("Summary") }}</button>
        <button type="button" role="tab" class="segmented-item" :aria-selected="view === 'map'" @click="view = 'map'">
          <AppIcon name="layers" :size="14" />{{ $t("Flow map") }}</button>
      </div>
    </div>
  </div>

  <p v-if="error" role="alert" class="mb-4 rounded-lg bg-bad-soft px-3 py-2 text-sm text-bad">
    {{ error }}<template v-if="stopped"> {{ $t("Sign in again to resume live updates.") }}</template>
  </p>

  <LoadingSkeleton v-if="!board && !error" variant="panel" :count="8" label="Loading the board" />
  <!-- A refresh keeps the last numbers on screen, dimmed, instead of flashing a skeleton. -->
  <div v-if="board" class="transition-opacity" :class="loading ? 'opacity-60' : ''" :aria-busy="loading">
    <MonitorSummary v-if="view === 'summary'" :board="board" />
    <section v-else class="card overflow-hidden">
      <MonitorBoard :board="board" />
    </section>
  </div>
</template>
