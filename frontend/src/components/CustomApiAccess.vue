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
    <label class="block"><span class="label">Metode akses Embed</span>
      <select v-model="mode" class="input" :disabled="!editable">
        <option value="" disabled>Pilih metode akses</option>
        <option value="public" :disabled="!publicApi">Public API — tanpa login</option>
        <option value="token">Pakai token yang sudah ada</option>
        <option value="form">Login via API</option>
      </select>
    </label>
    <p v-if="mode === 'public'" class="text-sm text-subtle">Pengunjung langsung bisa chat tanpa login. Hanya pilih endpoint berisi data publik; widget tidak memakai token pengguna atau API key koneksi.</p>
    <p v-else-if="mode === 'token'" class="text-sm text-subtle">Website menyerahkan token pengguna yang sudah login lewat data-token pada snippet Embed. API toko harus menerima token tersebut.</p>
    <p v-else-if="mode === 'form'" class="text-sm text-subtle">Widget mengirim data login ke API toko. API harus mengembalikan token pengguna untuk mengakses datanya.</p>
    <p v-else class="text-sm text-subtle">Pilih Public API untuk chat tanpa login, atau atur cara setiap pengguna masuk ke akunnya.</p>
    <p v-if="!publicApi" class="text-xs text-subtle">Mode Public API memerlukan koneksi API tanpa credential. Koneksi ini memakai credential; pilih login pengguna atau token.</p>
    <div v-if="model.userAuth.enabled" class="grid gap-3 sm:grid-cols-2">
      <label v-if="!compact"><span class="label">Authentication API source</span><select v-model="model.userAuth.source" class="input" :disabled="!editable"><option value="">Main connection API</option><option v-for="source in model.sources.filter(item => item.auth === 'user_token')" :key="source.key" :value="source.key">{{ source.key }}</option></select></label>
      <template v-if="mode === 'form'">
        <label><span class="label">Login path</span><input v-model="model.userAuth.login_path" class="input font-mono" :disabled="!editable" /></label>
        <label><span class="label">Login fields</span><input v-model="model.userAuth.fields" class="input font-mono" placeholder="email, password" :disabled="!editable" />
          <span class="hint">The fields posted as JSON.</span></label>
        <label><span class="label">Token in the answer</span><input v-model="model.userAuth.token_path" class="input font-mono" :disabled="!editable" />
          <span class="hint">For example token or data.access_token.</span></label>
      </template>
      <label><span class="label">Who am I path (optional)</span><input v-model="model.userAuth.me_path" class="input font-mono" :disabled="!editable" /></label>
      <label v-if="model.userAuth.me_path"><span class="label">Name in that answer</span><input v-model="model.userAuth.name_path" class="input font-mono" :disabled="!editable" /></label>
    </div>
  </section>
</template>
