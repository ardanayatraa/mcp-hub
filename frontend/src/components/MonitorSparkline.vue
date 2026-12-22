<script setup lang="ts">
// A small trend line for a stat tile: the de-emphasis ink for the trend, the latest point in the tile's accent.
// The numbers it summarises stay readable in the timeline's table view; its label names the range.
import { computed, ref, watch } from "vue";

const props = withDefaults(defineProps<{ values: number[]; label: string; accent?: string; height?: number; area?: boolean }>(),
  { accent: "rgb(var(--chart-1))", height: 32, area: false });

const root = ref<SVGSVGElement | null>(null);
const width = ref(160);
let observer: ResizeObserver | undefined;
watch(root, (element) => {
  observer?.disconnect();
  if (!element) return;
  width.value = element.clientWidth || 160;
  observer = new ResizeObserver(([entry]) => { width.value = entry.contentRect.width || 160; });
  observer.observe(element);
});

const PAD = 4;
const points = computed(() => {
  const values = props.values.length > 1 ? props.values : [props.values[0] ?? 0, props.values[0] ?? 0];
  const top = Math.max(1, ...values);
  const step = (width.value - PAD * 2) / (values.length - 1);
  return values.map((value, index) => ({ x: PAD + index * step, y: PAD + (props.height - PAD * 2) * (1 - value / top) }));
});
const line = computed(() => points.value.map((point, index) => `${index ? "L" : "M"}${point.x.toFixed(1)},${point.y.toFixed(1)}`).join(""));
const fill = computed(() => {
  const all = points.value;
  return `${line.value}L${all[all.length - 1].x.toFixed(1)},${props.height}L${all[0].x.toFixed(1)},${props.height}Z`;
});
const last = computed(() => points.value[points.value.length - 1]);
const gradient = `spark-${Math.random().toString(36).slice(2, 9)}`;
</script>

<template>
  <svg ref="root" class="block w-full overflow-visible" :height="height" role="img" :aria-label="label">
    <defs v-if="area">
      <linearGradient :id="gradient" x1="0" x2="0" y1="0" y2="1">
        <stop offset="0" :stop-color="accent" stop-opacity="0.22" />
        <stop offset="1" :stop-color="accent" stop-opacity="0" />
      </linearGradient>
    </defs>
    <path v-if="area" :d="fill" :fill="`url(#${gradient})`" />
    <path :d="line" fill="none" :stroke="area ? accent : 'rgb(var(--subtle) / 0.55)'" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />
    <circle :cx="last.x" :cy="last.y" r="4" :fill="accent" stroke="rgb(var(--surface))" stroke-width="2" />
  </svg>
</template>
