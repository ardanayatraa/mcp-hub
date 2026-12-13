<script setup lang="ts">
// Requests over the window as stacked bars: succeeded, refused by a check, failed. The colours are the status
// colours (their meaning is the state), always with a legend, a tooltip, keyboard reading and a table view.
import { computed, onBeforeUnmount, ref, useId, watch } from "vue";

import { numberLocale, t } from "@/i18n";
import type { MonitorBucket } from "@/services/hub";

const props = withDefaults(defineProps<{ buckets: MonitorBucket[]; bucketSeconds: number; table?: boolean }>(), { table: false });

const HEIGHT = 200;
const M = { top: 12, right: 6, bottom: 30 };
const GAP = 2;
const TIP_WIDTH = 208;
const SERIES = [
  { key: "passed", label: "Succeeded", color: "rgb(var(--ok))" },
  { key: "blocked", label: "Refused by a check", color: "rgb(var(--warn))" },
  { key: "failed", label: "Failed", color: "rgb(var(--bad))" },
] as const;

const root = ref<HTMLElement | null>(null);
const summaryId = useId();
const width = ref(640);
const hover = ref<number | null>(null);
watch(() => props.bucketSeconds, () => { hover.value = null; });
let observer: ResizeObserver | undefined;
watch(root, (element) => {
  observer?.disconnect();
  if (!element) {
    hover.value = null;
    return;
  }
  width.value = element.clientWidth;
  observer = new ResizeObserver(([entry]) => { width.value = entry.contentRect.width; });
  observer.observe(element);
});
onBeforeUnmount(() => observer?.disconnect());

const n = computed(() => props.buckets.length);
const total = (bucket: MonitorBucket) => bucket.passed + bucket.blocked + bucket.failed;
const count = computed(() => new Intl.NumberFormat(numberLocale()));
const axisLeft = computed(() => Math.max(24, count.value.format(yMax.value).length * 8 + 10));
const innerW = computed(() => Math.max(1, width.value - axisLeft.value - M.right));
const innerH = HEIGHT - M.top - M.bottom;
const slot = computed(() => (n.value ? innerW.value / n.value : innerW.value));
const barW = computed(() => Math.min(28, Math.max(slot.value * 0.62, slot.value - GAP * 2)));
const empty = computed(() => props.buckets.every((bucket) => total(bucket) === 0));

// Use up to four whole-number intervals, including for a single request.
const yTicks = computed(() => {
  const peak = Math.max(0, ...props.buckets.map(total));
  const raw = Math.max(1, peak / 4);
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((factor) => factor * power).find((value) => value >= raw) ?? 10 * power;
  const intervals = Math.max(1, Math.ceil(peak / step));
  return Array.from({ length: intervals + 1 }, (_, index) => index * step);
});
const yMax = computed(() => yTicks.value[yTicks.value.length - 1]);
const y = (value: number) => M.top + innerH - (value / yMax.value) * innerH;
const xLeft = (index: number) => axisLeft.value + index * slot.value + (slot.value - barW.value) / 2;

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

const timeFormat = computed(() => new Intl.DateTimeFormat(numberLocale(), {
  hour: "2-digit", minute: "2-digit", hourCycle: "h23", ...(props.bucketSeconds < 60 ? { second: "2-digit" } : {}),
}));
function clock(iso: string | number) {
  return timeFormat.value.format(new Date(iso));
}
function range(bucket: MonitorBucket) {
  return `${clock(bucket.at)}–${clock(Date.parse(bucket.at) + props.bucketSeconds * 1000)}`;
}

function onPointer(event: PointerEvent) {
  if (!n.value) return;
  const box = (event.currentTarget as SVGElement).ownerSVGElement?.getBoundingClientRect();
  if (!box) return;
  hover.value = Math.min(n.value - 1, Math.max(0, Math.floor((event.clientX - box.left - axisLeft.value) / slot.value)));
}
function onKey(event: KeyboardEvent) {
  const current = hover.value ?? n.value - 1;
  const next: Record<string, number> = {
    Home: 0, End: n.value - 1,
    ArrowLeft: current - 1, ArrowDown: current - 1,
    ArrowRight: current + 1, ArrowUp: current + 1,
  };
  if (!n.value || !(event.key in next)) return;
  event.preventDefault();
  hover.value = Math.min(n.value - 1, Math.max(0, next[event.key]));
}

const tip = computed(() => {
  if (hover.value === null || !props.buckets[hover.value]) return null;
  const center = xLeft(hover.value) + barW.value / 2;
  const preferred = center + 12 + TIP_WIDTH <= width.value ? center + 12 : center - 12 - TIP_WIDTH;
  return { bucket: props.buckets[hover.value], left: Math.max(0, preferred) };
});
const reading = computed(() => {
  const bucket = props.buckets[hover.value ?? n.value - 1];
  return bucket && [range(bucket), ...SERIES.map((s) => `${t(s.label)} ${count.value.format(bucket[s.key])}`)].join(", ");
});
const summary = computed(() => {
  const sum = (key: "passed" | "blocked" | "failed") => props.buckets.reduce((acc, bucket) => acc + bucket[key], 0);
  return t("{passed} succeeded, {blocked} refused and {failed} failed, over {n} bars. Use the arrow keys to read each bar.",
           { passed: sum("passed"), blocked: sum("blocked"), failed: sum("failed"), n: n.value });
});
</script>

<template>
  <div v-if="empty" class="flex min-h-32 flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-line bg-muted/30 p-4 text-center">
    <AppIcon name="chart" :size="22" class="text-subtle" aria-hidden="true" />
    <p class="text-sm font-medium text-ink">{{ $t("No requests in this period") }}</p>
  </div>
  <div v-else-if="table" class="max-h-72 overflow-auto rounded-lg border border-line">
    <table class="w-full text-left text-sm tabular-nums" :aria-label="$t('Requests over time')">
      <thead class="sticky top-0 bg-muted text-xs text-subtle">
        <tr>
          <th scope="col" class="px-2 py-3 font-medium sm:px-3">{{ $t("Time window") }}</th>
          <th v-for="series in SERIES" :key="series.key" scope="col" class="px-1.5 py-3 text-right font-medium sm:px-3">
            {{ $t(series.key === "blocked" ? "Refused" : series.label) }}
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="bucket in [...buckets].reverse().filter((item) => total(item) > 0)" :key="bucket.at" class="border-t border-line hover:bg-muted/50">
          <th scope="row" class="px-2 py-2 text-xs font-medium sm:px-3">{{ range(bucket) }}</th>
          <td v-for="series in SERIES" :key="series.key" class="px-1.5 py-2 text-right sm:px-3"
              :class="bucket[series.key] ? 'font-semibold text-ink' : 'text-subtle'">
            {{ count.format(bucket[series.key]) }}
          </td>
        </tr>
      </tbody>
    </table>
  </div>

  <div v-else>
    <ul class="mb-4 flex flex-wrap gap-x-4 gap-y-2 text-xs font-medium text-ink sm:text-sm" :aria-label="$t('Legend')">
      <li v-for="series in SERIES" :key="series.key" class="flex items-center gap-2">
        <span class="h-2.5 w-2.5 shrink-0 rounded-sm" :style="{ background: series.color }" aria-hidden="true" />{{ $t(series.label) }}
      </li>
    </ul>
    <div ref="root" class="relative w-full">
      <p :id="summaryId" class="sr-only">{{ summary }}</p>
      <svg width="100%" :height="HEIGHT" class="block rounded" role="slider" tabindex="0"
           :aria-label="$t('Requests over time')" :aria-describedby="summaryId" :aria-valuemin="1" :aria-valuemax="n"
           :aria-valuenow="(hover ?? n - 1) + 1" :aria-valuetext="reading"
           @keydown="onKey" @keydown.esc="hover = null" @focus="hover = hover ?? n - 1" @blur="hover = null">
        <template v-for="tick in yTicks" :key="tick">
          <line :x1="axisLeft" :x2="width - M.right" :y1="y(tick)" :y2="y(tick)" stroke="rgb(var(--line))"
                :stroke-dasharray="tick ? '3 4' : undefined" shape-rendering="crispEdges" />
          <text :x="axisLeft - 8" :y="y(tick)" dy="0.32em" text-anchor="end" class="fill-subtle text-xs tabular-nums">{{ count.format(tick) }}</text>
        </template>
        <text v-for="(index, position) in xTicks" :key="index" :x="xLeft(index) + barW / 2" :y="HEIGHT - 8" class="fill-subtle text-xs tabular-nums"
              :text-anchor="position === 0 ? 'start' : position === xTicks.length - 1 ? 'end' : 'middle'">{{ clock(buckets[index].at) }}</text>

        <rect v-if="tip && hover !== null" :x="xLeft(hover) - GAP" :y="M.top" :width="barW + GAP * 2" :height="innerH" rx="4"
              fill="rgb(var(--muted))" pointer-events="none" />
        <g v-for="bar in bars" :key="bar.index">
          <template v-for="part in bar.parts" :key="part.key">
            <path v-if="part.last" :d="roundedTop(bar.x, part.y, barW, part.h)" :fill="part.color" />
            <rect v-else :x="bar.x" :y="part.y" :width="barW" :height="part.h" :fill="part.color" />
          </template>
        </g>
        <rect :x="axisLeft" :y="M.top" :width="innerW" :height="innerH" fill="transparent"
              @pointerdown="onPointer" @pointermove="onPointer" @pointerleave="($event.pointerType === 'mouse') && (hover = null)" />
      </svg>

      <div v-if="tip" class="pointer-events-none absolute top-1 z-10 max-w-full rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-pop"
           :style="{ left: `${tip.left}px`, width: `${TIP_WIDTH}px` }" aria-hidden="true">
        <p class="mb-1.5 font-semibold tabular-nums text-ink">{{ range(tip.bucket) }}</p>
        <p v-for="series in SERIES" :key="series.key" class="flex items-center justify-between gap-2 py-0.5 text-subtle">
          <span class="flex items-center gap-1.5"><span class="h-2 w-2 rounded-sm" :style="{ background: series.color }" />{{ $t(series.label) }}</span>
          <span class="font-medium tabular-nums text-ink">{{ count.format(tip.bucket[series.key]) }}</span>
        </p>
      </div>
    </div>
  </div>
</template>
