<script setup lang="ts">
import { computed, reactive, ref, shallowRef, watch } from "vue";
import CustomApiAccess from "@/components/CustomApiAccess.vue";
import CustomApiEditor from "@/components/CustomApiEditor.vue";
import CustomApiSimple from "@/components/CustomApiSimple.vue";
import CustomApiUserBar from "@/components/CustomApiUserBar.vue";
import { hub, type AppDetail } from "@/services/hub";
import { useToast } from "@/stores/toast";
import { assistantProblems, mergeAssistantSpec, type AssistantAudience } from "@/utils/assistantApi";
import { fromSpec, problems, toSpec, type Model } from "@/utils/customApiSpec";
import { errorMessage } from "@/utils/format";

const props = defineProps<{ app: AppDetail; editable: boolean; audience: AssistantAudience }>();
const emit = defineEmits<{ (event: "saved"): void; (event: "advanced"): void; (event: "busy", value: boolean): void }>();
const toast = useToast();
const title = computed(() => props.audience === "admin" ? "Admin Assistant" : "Customer Service");
const model = reactive<Model>(fromSpec(null));
const apiSource = ref("");
const newUrl = ref("");
const newSourceKey = ref("");
const grouped = ref(false);
const saving = ref(false);
const error = ref("");
const testLinkId = ref("");
const signingIn = ref(false);
const baseline = shallowRef<unknown>(null);
let loadedDraft = "";
const snapshot = () => JSON.stringify({ spec: toSpec(model), source: apiSource.value, url: newUrl.value });
const dirty = computed(() => snapshot() !== loadedDraft);

function load(spec: unknown) {
  baseline.value = JSON.parse(JSON.stringify(spec ?? {}));
  const full = fromSpec(spec);
  const owned = full.resources.filter(resource => resource.audience === props.audience);
  Object.assign(model, full, { resources: owned });
  const needsAdminSetup = props.audience === "admin" && !model.adminAuth.enabled;
  const auth = props.audience === "admin" ? model.adminAuth : model.userAuth;
  apiSource.value = auth.source || owned[0]?.source || "";
  newUrl.value = "";
  const prefix = `${props.audience}_api`;
  let key = prefix, number = 2;
  while (full.sources.some(source => source.key === key)) key = `${prefix}_${number++}`;
  newSourceKey.value = key;
  grouped.value = owned.some(resource => resource.endpoints.length !== 1);
  testLinkId.value = "";
  signingIn.value = false;
  error.value = "";
  loadedDraft = snapshot();
  if (needsAdminSetup) model.adminAuth.enabled = true;
}
load(props.app.custom_spec);
watch(() => props.app.custom_spec, spec => { if (!dirty.value) load(spec); });

const shared = computed(() => fromSpec(baseline.value).resources.filter(resource => !resource.audience || resource.audience === "both"));
const defaultSource = computed(() => apiSource.value === "__new__" ? newSourceKey.value : apiSource.value);
const auth = computed(() => props.audience === "admin" ? model.adminAuth : model.userAuth);
const sourceUrl = computed(() => apiSource.value === "__new__" ? newUrl.value : model.sources.find(source => source.key === apiSource.value)?.base_url || props.app.base_url);
const eligibleSources = computed(() => model.sources.filter(source => source.key !== newSourceKey.value));
const issueList = computed(() => {
  const all = fromSpec(baseline.value).resources.length;
  const result = [...assistantProblems(model, props.audience), ...problems(model).filter(issue => issue !== "Add at least one endpoint." || !all)];
  if (apiSource.value === "__new__" && !/^https?:\/\//.test(newUrl.value.trim())) result.unshift("Isi alamat API lengkap, misalnya https://api.example.com.");
  const source = model.sources.find(item => item.key === defaultSource.value);
  const needsToken = props.audience === "admin" || model.userAuth.enabled;
  if (source && source.auth !== (needsToken ? "user_token" : "none")) result.unshift("Pilih API publik untuk pengunjung, atau API dengan token untuk pengguna yang login. Gunakan URL lain jika perlu.");
  return result;
});

function applySource() {
  if (apiSource.value === "__new__") {
    const value = { key: newSourceKey.value, base_url: newUrl.value.trim(), auth: props.audience === "admin" || model.userAuth.enabled ? "user_token" as const : "none" as const };
    const index = model.sources.findIndex(item => item.key === value.key);
    if (index < 0) model.sources.push(value); else model.sources[index] = value;
  } else {
    model.sources = model.sources.filter(source => source.key !== newSourceKey.value);
  }
  auth.value.source = defaultSource.value;
  for (const resource of model.resources) resource.source = defaultSource.value;
  testLinkId.value = "";
}
watch(() => model.userAuth.enabled, () => { if (apiSource.value === "__new__") applySource(); });

async function save() {
  error.value = "";
  if (issueList.value.length) { error.value = issueList.value[0]; return; }
  saving.value = true;
  emit("busy", true);
  try {
    const latest = await hub.app(props.app.id);
    const body = mergeAssistantSpec(baseline.value, toSpec(model), latest.custom_spec, props.audience);
    const saved = await hub.saveCustomApi(props.app.id, body);
    load(saved.custom_spec);
    emit("saved");
    toast.ok(`API ${title.value} disimpan`);
  } catch (exc) {
    error.value = errorMessage(exc);
  } finally {
    saving.value = false;
    emit("busy", false);
  }
}
</script>

<template>
  <section :id="`assistant-api-${audience}`" class="card card-pad space-y-5">
    <header class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 class="section-title">API untuk {{ title }}</h2>
        <p class="mt-1 text-sm text-subtle">{{ audience === 'admin' ? 'Hubungkan API admin, verifikasi role, lalu tambahkan endpoint yang boleh dipakai.' : 'Pilih akses pengunjung atau member, lalu masukkan endpoint layanan customer.' }}</p>
      </div>
      <span class="badge-neutral">{{ audience === 'admin' ? 'Login admin wajib' : 'Hanya baca' }}</span>
    </header>

    <fieldset :disabled="!editable || saving" class="min-w-0 space-y-5">
      <section class="space-y-3 rounded-lg border border-line p-4">
        <h3 class="text-sm font-semibold">1. Koneksi API</h3>
        <label class="block"><span class="label">API yang digunakan</span>
          <select v-model="apiSource" class="input" @change="applySource">
            <option value="">API aplikasi ini</option>
            <option v-for="source in eligibleSources" :key="source.key" :value="source.key">{{ source.key }} - {{ source.base_url }}</option>
            <option value="__new__">Gunakan URL API lain</option>
          </select>
        </label>
        <label v-if="apiSource === '__new__'" class="block"><span class="label">Alamat API {{ title }}</span><input v-model="newUrl" class="input font-mono" type="url" placeholder="https://api.example.com" @input="applySource" /></label>
        <p v-else class="break-all font-mono text-xs text-subtle">{{ sourceUrl }}</p>
        <p class="text-xs text-subtle">Pilihan API berlaku untuk endpoint asisten ini. Pengaturan asisten lainnya disimpan terpisah.</p>
      </section>

      <section class="space-y-3">
        <h3 class="text-sm font-semibold">2. Akses {{ title }}</h3>
        <CustomApiAccess v-if="audience === 'customer'" :model="model" :editable="editable && !saving" :public-api="app.auth_type === 'none'" compact />
        <div v-else class="space-y-3 rounded-lg border border-line p-4">
          <label class="block"><span class="label">Cara admin masuk</span><select v-model="model.adminAuth.mode" class="input"><option value="token">Pakai token admin dari website</option><option value="form">Login melalui API</option></select></label>
          <p class="text-xs text-subtle">Token diverifikasi ke API Anda. Akun member biasa tidak bisa mengakses asisten admin.</p>
          <div v-if="model.adminAuth.mode === 'form'" class="grid gap-3 sm:grid-cols-2">
            <label><span class="label">Endpoint login</span><input v-model="model.adminAuth.login_path" class="input font-mono" placeholder="/api/login" /></label>
            <label><span class="label">Lokasi token pada respons</span><input v-model="model.adminAuth.token_path" class="input font-mono" placeholder="data.access_token" /></label>
            <label class="sm:col-span-2"><span class="label">Field login</span><input v-model="model.adminAuth.fields" class="input" placeholder="email, password" /></label>
          </div>
          <label class="block"><span class="label">Endpoint identitas admin</span><input v-model="model.adminAuth.me_path" class="input font-mono" placeholder="/api/me" /></label>
          <div class="grid gap-3 sm:grid-cols-2">
            <label><span class="label">Lokasi role pada respons</span><input v-model="model.adminAuth.role_path" class="input font-mono" placeholder="role" /></label>
            <label><span class="label">Role yang diizinkan</span><input v-model="model.adminAuth.admin_roles" class="input" placeholder="owner, admin" /></label>
          </div>
          <details><summary class="cursor-pointer text-sm text-subtle">Pengaturan respons tambahan</summary><label class="mt-3 block"><span class="label">Lokasi nama pengguna</span><input v-model="model.adminAuth.name_path" class="input font-mono" placeholder="name" /></label></details>
        </div>
      </section>

      <section class="space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h3 class="text-sm font-semibold">3. Endpoint {{ title }}</h3>
          <button type="button" class="btn-ghost btn-sm" @click="grouped = !grouped">{{ grouped ? 'Tampilan sederhana' : 'Kelompokkan endpoint' }}</button>
        </div>
        <p class="text-xs text-subtle">Endpoint baru otomatis khusus {{ title }}. {{ audience === 'admin' ? 'Action tetap perlu diaktifkan di pengaturan Embed dan dikonfirmasi saat digunakan.' : 'Customer Service hanya menggunakan endpoint GET.' }}</p>
        <CustomApiUserBar v-if="auth.enabled" v-model="testLinkId" v-model:signing-in="signingIn" :connector-id="app.id" :user-auth="auth" :editable="editable && !saving" />
        <CustomApiSimple v-if="!grouped" :model="model" :connector-id="app.id" :editable="editable && !saving" :link-id="testLinkId" :default-audience="audience" :default-source="defaultSource" @advanced="grouped = true" @sign-in="signingIn = true" />
        <CustomApiEditor v-else :model="model" :connector-id="app.id" :editable="editable && !saving" :link-id="testLinkId" :default-audience="audience" :default-source="defaultSource" @sign-in="signingIn = true" />
        <p class="text-xs text-subtle">Untuk URL API baru, simpan pengaturan dahulu sebelum memakai Send. Field awal dapat diisi manual lalu dideteksi dari respons GET.</p>
      </section>
    </fieldset>

    <details v-if="shared.length" class="rounded-lg border border-line p-4">
      <summary class="cursor-pointer text-sm font-medium">{{ shared.length }} resource lama dipakai bersama</summary>
      <p class="mt-2 text-xs text-subtle">Endpoint bersama tetap tersedia untuk kedua asisten sesuai izin aksesnya. Kelola pembagiannya melalui editor lanjutan.</p>
      <ul class="my-3 space-y-1 text-sm"><li v-for="resource in shared" :key="resource.key">{{ resource.name || resource.key }} <span class="text-subtle">({{ resource.endpoints.length }} endpoint)</span></li></ul>
      <button type="button" class="btn-secondary btn-sm" :disabled="saving" @click="emit('advanced')">Kelola endpoint bersama</button>
    </details>
    <p v-if="error" role="alert" class="rounded-lg bg-bad-soft p-3 text-sm text-bad">{{ error }}</p>
    <div class="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
      <span class="text-xs text-subtle">{{ dirty ? 'Ada perubahan yang belum disimpan' : 'Pengaturan tersimpan' }}</span>
      <div class="flex gap-2"><button v-if="dirty" type="button" class="btn-ghost" :disabled="saving" @click="load(app.custom_spec)">Batalkan</button><button v-if="editable" type="button" class="btn-primary" :disabled="saving || !dirty" @click="save"><span v-if="saving" class="spinner" /> Simpan API {{ title }}</button></div>
    </div>
  </section>
</template>
