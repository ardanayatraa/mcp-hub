<script setup lang="ts">
import type { Model } from "@/utils/customApiSpec";
defineProps<{ model: Model; editable: boolean }>();
</script>

<template>
  <section class="space-y-3 rounded-lg border border-line p-4">
    <div class="flex items-center justify-between gap-3">
      <h3 class="font-semibold text-sm">Additional API sources</h3>
      <button v-if="editable" type="button" class="btn-secondary btn-sm" @click="model.sources.push({ key: '', base_url: '', auth: 'none' })">+ API source</button>
    </div>
    <p class="text-xs text-subtle">Keep one API for both assistants, or register extra public/admin API addresses and select a source per resource. User tokens are sent only to sources explicitly configured to receive them.</p>
    <div v-for="(source, index) in model.sources" :key="index" class="grid gap-2 sm:grid-cols-2">
      <label><span class="label">Source key</span><input v-model="source.key" class="input font-mono" placeholder="admin_api" :disabled="!editable" /></label>
      <label><span class="label">Base URL</span><input v-model="source.base_url" class="input font-mono" placeholder="https://api.example.com" :disabled="!editable" /></label>
      <label><span class="label">Authentication</span><select v-model="source.auth" class="input" :disabled="!editable"><option value="none">Public API</option><option value="user_token">Signed-in user's token</option></select></label>
      <button v-if="editable" class="btn-ghost btn-sm text-bad self-end" type="button" @click="model.sources.splice(index, 1)">Remove source</button>
    </div>
  </section>
  <section class="space-y-3 rounded-lg border border-line p-4">
    <label class="flex items-center gap-2 text-sm font-semibold"><input v-model="model.adminAuth.enabled" type="checkbox" :disabled="!editable" /> Admin assistant authentication</label>
    <p class="text-xs text-subtle">The application verifies the account's role. Public visitors and ordinary members cannot open the admin assistant using their token.</p>
    <fieldset v-if="model.adminAuth.enabled" :disabled="!editable" class="grid gap-3 sm:grid-cols-2">
      <label><span class="label">Sign-in method</span><select v-model="model.adminAuth.mode" class="input"><option value="token">Existing user token</option><option value="form">API login form</option></select></label>
      <template v-if="model.adminAuth.mode === 'form'">
        <label><span class="label">Login path</span><input v-model="model.adminAuth.login_path" class="input font-mono" /></label>
        <label><span class="label">Login fields</span><input v-model="model.adminAuth.fields" class="input" /></label>
        <label><span class="label">Token response path</span><input v-model="model.adminAuth.token_path" class="input font-mono" /></label>
      </template>
      <label><span class="label">Authentication API source</span><select v-model="model.adminAuth.source" class="input"><option value="">Main connection API</option><option v-for="source in model.sources.filter(item => item.auth === 'user_token')" :key="source.key" :value="source.key">{{ source.key }}</option></select></label>
      <label><span class="label">Identity endpoint</span><input v-model="model.adminAuth.me_path" class="input font-mono" required /></label>
      <label><span class="label">Name response path</span><input v-model="model.adminAuth.name_path" class="input font-mono" /></label>
      <label><span class="label">Role response path</span><input v-model="model.adminAuth.role_path" class="input font-mono" required /></label>
      <label><span class="label">Accepted admin roles</span><input v-model="model.adminAuth.admin_roles" class="input" placeholder="owner, admin" required /></label>
    </fieldset>
  </section>
</template>
