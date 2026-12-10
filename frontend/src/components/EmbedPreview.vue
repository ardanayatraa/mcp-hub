<script setup lang="ts">
// A live mock of the embedded chat, drawn like the real widget, so changes show before they are saved.
import { computed } from "vue";

const props = defineProps<{
  title: string;
  accent: string;
  position: "left" | "right";
  subtitle: string;
  welcome: string;
  suggestions: string[];
  placeholder: string;
  /** A short sample exchange under the welcome message. */
  sample?: { question: string; answer: string; step?: string } | null;
}>();

const color = computed(() => (/^#[0-9a-fA-F]{6}$/.test(props.accent) ? props.accent : "#2563eb"));
const soft = computed(() => `color-mix(in srgb, ${color.value} 10%, #fff)`);
</script>

<template>
  <div class="relative flex w-full max-w-[380px] flex-col" :class="position === 'left' ? 'items-start' : 'items-end'" aria-hidden="true">
    <div class="flex h-[480px] w-full flex-col overflow-hidden rounded-[20px] border border-black/5 bg-white text-[13px] leading-relaxed text-slate-900 shadow-[0_24px_60px_rgba(15,23,42,.18),0_4px_14px_rgba(15,23,42,.08)]">
      <div class="flex items-center gap-2.5 border-b border-slate-100 px-3.5 py-3">
        <span class="grid h-8 w-8 shrink-0 place-items-center rounded-full text-white" :style="{ background: color, boxShadow: `0 0 0 3px ${soft}` }">
          <AppIcon name="sparkles" :size="16" />
        </span>
        <span class="min-w-0 flex-1">
          <span class="block truncate text-sm font-semibold tracking-tight">{{ title || "Chat" }}</span>
          <span class="block truncate text-xs text-slate-500">{{ subtitle }}</span>
        </span>
        <span class="grid h-7 w-7 place-items-center rounded-lg text-slate-400"><AppIcon name="clock" :size="15" /></span>
        <span class="grid h-7 w-7 place-items-center rounded-lg text-slate-400"><AppIcon name="x" :size="15" /></span>
      </div>
      <div class="flex flex-1 flex-col gap-2.5 overflow-hidden px-3.5 py-4">
        <p class="max-w-[88%] self-start rounded-[18px] rounded-bl-md bg-slate-100 px-3 py-2">{{ welcome }}</p>
        <div v-if="suggestions.length" class="flex flex-wrap gap-1.5">
          <span v-for="item in suggestions.slice(0, 4)" :key="item" class="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs">{{ item }}</span>
        </div>
        <template v-if="sample">
          <p class="max-w-[88%] self-end rounded-[18px] rounded-br-md px-3 py-2 text-white" :style="{ background: color }">{{ sample.question }}</p>
          <span v-if="sample.step" class="inline-flex items-center gap-1.5 self-start pl-1 text-[11.5px] text-slate-500">
            <AppIcon name="check" :size="12" class="text-emerald-600" />{{ sample.step }}</span>
          <p class="max-w-[88%] self-start rounded-[18px] rounded-bl-md bg-slate-100 px-3 py-2">{{ sample.answer }}</p>
        </template>
      </div>
      <div class="m-3 mt-1 flex items-center gap-2 rounded-full border border-slate-200 py-1 pl-4 pr-1 shadow-sm">
        <span class="flex-1 truncate text-slate-400">{{ placeholder }}</span>
        <span class="grid h-8 w-8 place-items-center rounded-full text-white" :style="{ background: color }">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5M5 12l7-7 7 7" /></svg>
        </span>
      </div>
    </div>
    <span class="mt-4 grid h-14 w-14 place-items-center rounded-full text-white shadow-[0_8px_24px_rgba(15,23,42,.22)]" :style="{ background: color }">
      <AppIcon name="x" :size="22" />
    </span>
  </div>
</template>
