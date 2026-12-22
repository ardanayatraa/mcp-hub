<script setup lang="ts">
// The head of the monitoring summary: one status line in words, the window's request count as the hero figure
// with its trend, and how those requests ended, as a thin segmented bar with a legend that carries the numbers.
import { computed, onBeforeUnmount, ref, watch } from "vue";

import MonitorSparkline from "@/components/MonitorSparkline.vue";
import { numberLocale, plural, t } from "@/i18n";
import type { MonitoringBoard } from "@/services/hub";
import { timeAgo } from "@/utils/format";
import { WINDOW_TEXT } from "@/utils/monitoring";

const props = defineProps<{ board: MonitoringBoard; tone: "ok" | "info" | "warn" | "bad"; points: number[] }>();

const number = (value: number) => value.toLocaleString(numberLocale());
const totals = computed(() => props.board.totals);
const windowText = computed(() => WINDOW_TEXT[props.board.window] ?? t("this window"));

// The hero figure counts up to each new value, unless the reader asked for less motion.
const shown = ref(props.board.totals.requests);
let frame = 0;
watch(() => props.board.totals.requests, (target, from) => {
  cancelAnimationFrame(frame);
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches || from === undefined) { shown.value = target; return; }
  const start = performance.now();
  const begin = shown.value;
  const step = (now: number) => {
    const progress = Math.min(1, (now - start) / 700);
    shown.value = Math.round(begin + (target - begin) * (1 - (1 - progress) ** 3));
    if (progress < 1) frame = requestAnimationFrame(step);
  };
  frame = requestAnimationFrame(step);
});
onBeforeUnmount(() => cancelAnimationFrame(frame));

const headline = computed(() => ({
  ok: { title: t("Everything is running normally"), dot: "bg-ok", glow: "from-ok/10" },
  info: { title: t("Running, with setup left to finish"), dot: "bg-chart-1", glow: "from-chart-1/10" },
  warn: { title: t("Something needs a look"), dot: "bg-warn", glow: "from-warn/15" },
  bad: { title: t("Something is failing"), dot: "bg-bad", glow: "from-bad/15" },
}[props.tone]));

const lastSeen = computed(() => props.board.events[0]?.at ?? null);
const facts = computed(() => {
  const live = props.board.apps.filter((app) => app.state !== "off").length;
  const models = props.board.models.filter((model) => model.state !== "off").length;
  return [
    t("{n} of {total} apps on", { n: number(live), total: number(props.board.apps.length) }),
    plural(models, "{count} model ready", "{count} models ready"),
    lastSeen.value ? t("last request {time}", { time: timeAgo(lastSeen.value) }) : t("no requests yet"),
  ];
});

// How the requests ended. Status colours carry the state, always with the legend's names beside them.
const parts = computed(() => {
  const all = totals.value;
  return [
    { key: "passed", label: t("Succeeded"), value: all.passed, color: "bg-ok", icon: "check" },
    { key: "blocked", label: t("Refused by a check"), value: all.blocked, color: "bg-warn", icon: "shield" },
    { key: "failed", label: t("Failed"), value: all.failed, color: "bg-bad", icon: "alert" },
  ].map((part) => ({ ...part, share: all.requests ? (part.value / all.requests) * 100 : 0 }));
});
const pct = (share: number) => `${(Math.round(share * 10) / 10).toLocaleString(numberLocale())}%`;
const barLabel = computed(() => parts.value.map((part) => `${part.label} ${number(part.value)} (${pct(part.share)})`).join(", "));
const trendLabel = computed(() => t("Requests over the {window}: {min} to {max} per bar, {last} in the latest", {
  window: windowText.value, min: number(Math.min(...props.points)), max: number(Math.max(...props.points)),
  last: number(props.points[props.points.length - 1] ?? 0) }));
</script>

<template>
  <section class="hero card relative overflow-hidden" :aria-label="$t('Status')">
    <div class="pointer-events-none absolute inset-0 bg-gradient-to-br via-transparent to-transparent" :class="headline.glow" aria-hidden="true" />
    <div class="hero-grid relative">
      <div class="min-w-0 p-5 sm:p-6">
        <h2 class="flex items-center gap-3 text-base font-semibold text-ink sm:text-lg">
          <span class="relative flex h-3 w-3 shrink-0" aria-hidden="true">
            <span class="absolute inline-flex h-full w-full rounded-full opacity-60 motion-safe:animate-ping" :class="headline.dot" />
            <span class="relative inline-flex h-3 w-3 rounded-full" :class="headline.dot" />
          </span>
          {{ headline.title }}
        </h2>
        <p class="mt-1.5 flex flex-wrap gap-x-2 text-sm text-subtle">
          <template v-for="(fact, index) in facts" :key="index"><span v-if="index" aria-hidden="true">·</span><span>{{ fact }}</span></template>
        </p>

        <div class="mt-6 flex flex-wrap items-end gap-x-4 gap-y-1">
          <p class="hero-figure text-5xl font-semibold leading-none tracking-tight text-ink sm:text-6xl">{{ number(shown) }}</p>
          <p class="pb-1 text-sm text-subtle">{{ $t("requests in the {window}", { window: windowText }) }}<br>
            <span class="font-medium text-ink">{{ $t("{n} per minute", { n: number(totals.per_minute) }) }}</span></p>
        </div>
        <MonitorSparkline class="mt-4" :values="points" :label="trendLabel" :height="56" area />
      </div>

      <div class="hero-side min-w-0 border-t border-line p-5 sm:p-6">
        <h3 class="text-sm font-medium text-subtle">{{ $t("How requests ended") }}</h3>
        <p v-if="totals.requests" class="mt-1 text-3xl font-semibold tracking-tight text-ink">
          {{ pct(parts[0].share) }}<span class="ml-2 text-sm font-normal text-subtle">{{ $t("succeeded") }}</span></p>
        <p v-else class="mt-1 text-sm text-subtle">{{ $t("No requests yet") }}</p>
        <div v-if="totals.requests" class="mt-4 flex h-2 w-full gap-0.5 overflow-hidden rounded-full bg-muted" role="img" :aria-label="barLabel">
          <span v-for="part in parts.filter((item) => item.value > 0)" :key="part.key" class="h-full first:rounded-l-full last:rounded-r-full transition-[width] duration-700"
                :class="part.color" :style="{ width: `${part.share}%` }" />
        </div>
        <ul class="mt-4 space-y-2.5 text-sm">
          <li v-for="part in parts" :key="part.key" class="flex items-center gap-2.5">
            <span class="grid h-6 w-6 shrink-0 place-items-center rounded-md text-surface" :class="part.color" aria-hidden="true">
              <AppIcon :name="part.icon" :size="13" /></span>
            <span class="min-w-0 flex-1 text-ink">{{ part.label }}</span>
            <span class="tabular-nums font-semibold text-ink">{{ number(part.value) }}</span>
            <span v-if="totals.requests" class="w-14 text-right tabular-nums text-subtle">{{ pct(part.share) }}</span>
          </li>
        </ul>
      </div>
    </div>
  </section>
</template>

<style scoped>
.hero { container-type: inline-size; }
.hero-grid { display: grid; }
@container (min-width: 44rem) {
  .hero-grid { grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr); }
  .hero-side { border-top: 0; border-left: 1px solid rgb(var(--line)); }
}
</style>
