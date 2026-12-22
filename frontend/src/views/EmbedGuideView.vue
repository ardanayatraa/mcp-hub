<script setup lang="ts">
import { computed } from "vue";

import GuidePage from "@/components/GuidePage.vue";
import { embedGuide } from "@/docs/embedGuide";
import { locale } from "@/i18n";
import { useSession } from "@/stores/session";

const session = useSession();
const content = computed(() => embedGuide(locale.value));
</script>

<template>
  <GuidePage :key="locale" :guide="content.guide" :sections="content.sections" hub-origin
             :markdown-name="locale === 'id' ? 'PANDUAN_EMBED_MCP_HUB.md' : 'MCP_HUB_EMBED_GUIDE.md'">
    <template #footer>
      <section class="card mb-6 p-6">
        <h2 class="card-title">{{ $t("Start now") }}</h2>
        <p class="card-description mt-1.5">{{ $t("Add your API, then copy the chat bubble script for your website.") }}</p>
        <div class="mt-4 flex flex-wrap gap-2">
          <RouterLink v-if="session.canWrite" to="/apps/new" class="btn-primary"><AppIcon name="plus" :size="16" /> {{ $t("Set up Embed") }}</RouterLink>
          <RouterLink to="/chat-agent" class="btn-secondary"><AppIcon name="chat" :size="16" /> {{ $t("Chat Agent") }}</RouterLink>
        </div>
      </section>
    </template>
  </GuidePage>
</template>
