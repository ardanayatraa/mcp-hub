<script setup lang="ts">
import { LOCALES, useI18n } from "@/i18n";

// English or Indonesian as two small buttons ("full"), or one button that flips between them ("toggle").
withDefaults(defineProps<{ variant?: "full" | "toggle" }>(), { variant: "full" });
const { t, locale, setLocale } = useI18n();
</script>

<template>
  <button v-if="variant === 'toggle'" type="button" class="btn-ghost btn-icon w-auto px-2 text-xs font-semibold"
          :aria-label="t('Language')" :title="t('Language')" @click="setLocale(locale === 'en' ? 'id' : 'en')">
    <AppIcon name="globe" :size="16" /> {{ locale.toUpperCase() }}
  </button>
  <div v-else class="segmented w-full" role="radiogroup" :aria-label="t('Language')">
    <button v-for="option in LOCALES" :key="option.value" type="button" role="radio" class="segmented-item flex-1 justify-center"
            :aria-checked="locale === option.value" :aria-pressed="locale === option.value" :title="option.label" @click="setLocale(option.value)">
      {{ option.short }} <span class="hidden sm:inline">· {{ option.label }}</span>
    </button>
  </div>
</template>
