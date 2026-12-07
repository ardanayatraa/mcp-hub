<script setup lang="ts">
import { computed } from "vue";
import type { Model } from "@/utils/customApiSpec";

const props = defineProps<{ model: Model; editable: boolean; publicApi: boolean; compact?: boolean }>();
const mode = computed({
  get: () => props.model.userAuth.enabled ? props.model.userAuth.mode : props.model.publicChat ? "public" : "",
  set: (value: string) => {
    props.model.publicChat = value === "public";
    props.model.userAuth.enabled = value === "form" || value === "token";
    if (value === "form" || value === "token") props.model.userAuth.mode = value;
  },
});
</script>

<template>
  <section class="space-y-3 rounded-lg border border-line p-4">
    <label class="block"><span class="label">{{ $t("Embed access method") }}</span>
      <select v-model="mode" class="input" :disabled="!editable">
        <option value="" disabled>{{ $t("Choose an access method") }}</option>
        <option value="public" :disabled="!publicApi">{{ $t("Public API — no sign-in") }}</option>
        <option value="token">{{ $t("Use an existing token") }}</option>
        <option value="form">{{ $t("Sign in through the API") }}</option>
      </select>
    </label>
    <p v-if="mode === 'public'" class="text-sm text-subtle">{{ $t("Visitors can chat right away without signing in. Choose only endpoints with public data; the widget uses neither user tokens nor the connection's API key.") }}</p>
    <p v-else-if="mode === 'token'" class="text-sm text-subtle">{{ $t("The website passes the signed-in user's token through data-token on the Embed snippet. The store API must accept that token.") }}</p>
    <p v-else-if="mode === 'form'" class="text-sm text-subtle">{{ $t("The widget sends the sign-in details to the store API. The API must return a user token to reach their data.") }}</p>
    <p v-else class="text-sm text-subtle">{{ $t("Choose Public API for chat without sign-in, or set how each user signs in to their account.") }}</p>
    <p v-if="!publicApi" class="text-xs text-subtle">{{ $t("Public API mode needs an API connection without credentials. This connection uses credentials; choose user sign-in or a token.") }}</p>
    <div v-if="model.userAuth.enabled" class="grid gap-3 sm:grid-cols-2">
      <label v-if="!compact"><span class="label">{{ $t("Authentication API source") }}</span><select v-model="model.userAuth.source" class="input" :disabled="!editable"><option value="">{{ $t("Main connection API") }}</option><option v-for="source in model.sources.filter(item => item.auth === 'user_token')" :key="source.key" :value="source.key">{{ source.key }}</option></select></label>
      <template v-if="mode === 'form'">
        <label><span class="label">{{ $t("Login path") }}</span><input v-model="model.userAuth.login_path" class="input font-mono" :disabled="!editable" /></label>
        <label><span class="label">{{ $t("Login fields") }}</span><input v-model="model.userAuth.fields" class="input font-mono" placeholder="email, password" :disabled="!editable" />
          <span class="hint">{{ $t("The fields posted as JSON.") }}</span></label>
        <label><span class="label">{{ $t("Token in the answer") }}</span><input v-model="model.userAuth.token_path" class="input font-mono" :disabled="!editable" />
          <span class="hint">{{ $t("For example token or data.access_token.") }}</span></label>
      </template>
      <label><span class="label">{{ $t(mode === "form" ? "Who am I path (optional)" : "Who am I path (recommended)") }}</span><input v-model="model.userAuth.me_path" class="input font-mono" placeholder="/api/me" :disabled="!editable" />
        <span v-if="mode !== 'form' && !model.userAuth.me_path.trim()" class="hint text-warn">{{ $t("Without it the Hub cannot check a page's token, so any token opens a chat session. Your API still refuses the data, but users show as unnamed.") }}</span></label>
      <label v-if="model.userAuth.me_path"><span class="label">{{ $t("Name in that answer") }}</span><input v-model="model.userAuth.name_path" class="input font-mono" :disabled="!editable" /></label>
      <label v-if="model.userAuth.me_path"><span class="label">{{ $t("User ID in that answer") }}</span><input v-model="model.userAuth.id_path" class="input font-mono" placeholder="id" :disabled="!editable" />
        <span class="hint">{{ $t("Lets users continue saved conversations and keep their memory after signing in again.") }}</span></label>
    </div>
  </section>
</template>
