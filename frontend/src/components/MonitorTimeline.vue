<script setup lang="ts">
// Requests over the window as stacked bars: succeeded, refused by a check, failed. The colours are the status
// colours (their meaning is the state), always with a legend, a tooltip, keyboard reading and a table view.
import { computed, onBeforeUnmount, ref, watch } from "vue";

import { numberLocale, t } from "@/i18n";
import type { MonitorBucket } from "@/services/hub";

const props = withDefaults(defineProps<{ buckets: MonitorBucket[]; bucketSeconds: number; table?: boolean }>(), { table: false });

const HEIGHT = 200;
const M = { top: 10, right: 8, bottom: 26, left: 34 };
const GAP = 2;
const SERIES = [
  { key: "passed", label: "Succeeded", color: "rgb(var(--ok))" },
  { key: "blocked", label: "Refused by a check", color: "rgb(var(--warn))" },
  { key: "failed", label: "Failed", color: "rgb(var(--bad))" },
] as const;

const root = ref<HTMLElement | null>(null);
const width = ref(640);
const hover = ref<number | null>(null);
let observer: ResizeObserver | undefined;
watch(root, (element) => {
  observer?.disconnect();
  if (!element) return;
  width.value = Math.max(280, element.clientWidth || 640);
  observer = new ResizeObserver(([entry]) => { width.value = Math.max(280, entry.contentRect.width); });
  observer.observe(element);
});
onBeforeUnmount(() => observer?.disconnect());

const n = computed(() => props.buckets.length);
const total = (bucket: MonitorBucket) => bucket.passed + bucket.blocked + bucket.failed;
const innerW = computed(() => width.value - M.left - M.right);
const innerH = HEIGHT - M.top - M.bottom;
const slot = computed(() => (n.value ? innerW.value / n.value : innerW.value));
const barW = computed(() => Math.max(2, Math.min(28, slot.value - GAP * 2)));
const empty = computed(() => props.buckets.every((bucket) => total(bucket) === 0));

// Four whole-number intervals.
const yMax = computed(() => {
  const peak = Math.max(0, ...props.buckets.map(total));
  const raw = Math.max(1, peak / 4);
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((factor) => factor * power).find((value) => value >= raw) ?? 10 * power;
  return Math.max(1, Math.ceil(step)) * 4;
});
const yTicks = computed(() => [0, 1, 2, 3, 4].map((index) => (yMax.value / 4) * index));
const y = (value: number) => M.top + innerH - (value / yMax.value) * innerH;
const xLeft = (index: number) => M.left + index * slot.value + (slot.value - barW.value) / 2;

/** Each bar's segments, bottom up, with a 2px surface gap between them and a rounded top on the last. */
const bars = computed(() => props.buckets.map((bucket, index) => {
  let base = 0;
  const parts = [];
  const shown = SERIES.filter((series) => bucket[series.key] > 0);
  for (const [position, series] of shown.entries()) {
    const value = bucket[series.key];
    const top = y(base + value);
    const bottom = y(base) - (position ? GAP : 0);
    parts.push({ key: series.key, color: series.color, y: top, h: Math.max(1, bottom - top), last: position === shown.length - 1 });
    base += value;
  }
  return { index, x: xLeft(index), parts };
}));

function roundedTop(x: number, top: number, w: number, h: number) {
  const r = Math.min(4, w / 2, h);
  return `M${x},${top + h}V${top + r}Q${x},${top} ${x + r},${top}H${x + w - r}Q${x + w},${top} ${x + w},${top + r}V${top + h}Z`;
}

const xTicks = computed(() => {
  const count = Math.min(n.value, Math.max(2, Math.floor(innerW.value / 90)));
  if (count <= 1) return n.value ? [0] : [];
  return [...new Set(Array.from({ length: count }, (_, index) => Math.round((index * (n.value - 1)) / (count - 1))))];
});

function clock(iso: string, seconds = false) {
  return new Date(iso).toLocaleTimeString(numberLocale(), { hour: "2-digit", minute: "2-digit", ...(seconds ? { second: "2-digit" } : {}) });
}
function range(bucket: MonitorBucket) {
  const end = new Date(Date.parse(bucket.at) + props.bucketSeconds * 1000).toISOString();
  return `${clock(bucket.at, props.bucketSeconds < 60)}–${clock(end, props.bucketSeconds < 60)}`;
}

function onPointer(event: PointerEvent) {
  if (!n.value) return;
  const box = (event.currentTarget as SVGElement).ownerSVGElement?.getBoundingClientRect();
  if (!box) return;
  hover.value = Math.min(n.value - 1, Math.max(0, Math.floor((event.clientX - box.left - M.left) / slot.value)));
}
function onKey(event: KeyboardEvent) {
  if (!n.value || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
  event.preventDefault();
  const current = hover.value ?? n.value - 1;
  hover.value = event.key === "Home" ? 0 : event.key === "End" ? n.value - 1
    : Math.min(n.value - 1, Math.max(0, current + (event.key === "ArrowRight" ? 1 : -1)));
}

const tip = computed(() => {
  if (hover.value === null || !props.buckets[hover.value]) return null;
  const center = xLeft(hover.value) + barW.value / 2;
  return { bucket: props.buckets[hover.value], center, flip: center > width.value - 200 };
});
const summary = computed(() => {
  const sum = (key: "passed" | "blocked" | "failed") => props.buckets.reduce((acc, bucket) => acc + bucket[key], 0);
  return t("{passed} succeeded, {blocked} refused and {failed} failed, over {n} bars. Use the arrow keys to read each bar.",
           { passed: sum("passed"), blocked: sum("blocked"), failed: sum("failed"), n: n.value });
});
</script>

<template>
  <div v-if="table" class="max-h-72 overflow-auto rounded-lg border border-line">
    <table class="tbl">
      <thead class="sticky top-0 bg-surface">
        <tr><th>{{ $t("Time") }}</th><th v-for="series in SERIES" :key="series.key" class="text-right">{{ $t(series.label) }}</th></tr>
      </thead>
      <tbody>
        <tr v-for="bucket in [...buckets].reverse().filter((item) => total(item) > 0)" :key="bucket.at">
          <td class="text-xs">{{ range(bucket) }}</td>
          <td v-for="series in SERIES" :key="series.key" class="text-right tabular-nums">{{ bucket[series.key] }}</td>
        </tr>
        <tr v-if="empty"><td :colspan="4" class="py-6 text-center text-sm text-subtle">{{ $t("No requests in this period") }}</td></tr>
      </tbody>
    </table>
  </div>

  <div v-else>
    <ul class="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-subtle" :aria-label="$t('Legend')">
      <li v-for="series in SERIES" :key="series.key" class="flex items-center gap-1.5">
        <span class="h-2.5 w-2.5 rounded-sm" :style="{ background: series.color }" aria-hidden="true" />{{ $t(series.label) }}
      </li>
    </ul>
    <div ref="root" class="relative w-full">
      <svg :width="width" :height="HEIGHT" class="block max-w-full overflow-visible outline-none" role="img" :aria-label="summary" tabindex="0"
           @keydown="onKey" @focus="hover = hover ?? n - 1" @blur="hover = null">
        <template v-for="tick in yTicks" :key="tick">
          <line :x1="M.left" :x2="width - M.right" :y1="y(tick)" :y2="y(tick)" stroke="rgb(var(--line))" stroke-width="1" shape-rendering="crispEdges" />
          <text :x="M.left - 8" :y="y(tick)" dy="0.32em" text-anchor="end" class="fill-subtle text-[11px] tabular-nums">{{ tick }}</text>
        </template>
        <text v-for="(index, position) in xTicks" :key="index" :x="xLeft(index) + barW / 2" :y="HEIGHT - 8" class="fill-subtle text-[11px]"
              :text-anchor="position === 0 ? 'start' : position === xTicks.length - 1 ? 'end' : 'middle'">{{ clock(buckets[index].at) }}</text>

        <rect v-if="tip && hover !== null" :x="xLeft(hover) - GAP" :y="M.top" :width="barW + GAP * 2" :height="innerH" rx="4"
              fill="rgb(var(--muted))" pointer-events="none" />
        <g v-for="bar in bars" :key="bar.index">
          <template v-for="part in bar.parts" :key="part.key">
            <path v-if="part.last" :d="roundedTop(bar.x, part.y, barW, part.h)" :fill="part.color" />
            <rect v-else :x="bar.x" :y="part.y" :width="barW" :height="part.h" :fill="part.color" />
          </template>
        </g>
        <rect :x="M.left" :y="M.top" :width="innerW" :height="innerH" fill="transparent" @pointermove="onPointer" @pointerleave="hover = null" />
      </svg>

      <p v-if="empty" class="pointer-events-none absolute inset-x-0 top-[38%] text-center text-sm text-subtle">{{ $t("No requests in this period") }}</p>

      <div v-if="tip" class="pointer-events-none absolute top-1 z-10 min-w-[11rem] rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-pop"
           :style="tip.flip ? { right: `${width - tip.center + 14}px` } : { left: `${tip.center + 14}px` }">
        <p class="mb-1.5 font-medium text-ink">{{ range(tip.bucket) }}</p>
        <p v-for="series in SERIES" :key="series.key" class="flex items-center justify-between gap-4 text-subtle">
          <span class="flex items-center gap-1.5"><span class="h-2 w-2 rounded-sm" :style="{ background: series.color }" />{{ $t(series.label) }}</span>
          <span class="tabular-nums text-ink">{{ tip.bucket[series.key] }}</span>
        </p>
      </div>
    </div>
  </div>
</template>
