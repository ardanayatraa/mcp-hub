<script setup lang="ts">
import { computed, reactive, ref, shallowRef, watch } from "vue";
import CustomApiAccess from "@/components/CustomApiAccess.vue";
import CustomApiEditor from "@/components/CustomApiEditor.vue";
import CustomApiSimple from "@/components/CustomApiSimple.vue";
import CustomApiUserBar from "@/components/CustomApiUserBar.vue";
import { hub, type AppDetail } from "@/services/hub";
import { t, tProblem } from "@/i18n";
import { useToast } from "@/stores/toast";
import { assistantProblems, mergeAssistantSpec, ownedBy, type AssistantAudience } from "@/utils/assistantApi";
import { fromSpec, problems, toSpec, type Model } from "@/utils/customApiSpec";
import { errorMessage } from "@/utils/format";

const props = defineProps<{ app: AppDetail; editable: boolean; audience: AssistantAudience }>();
const emit = defineEmits<{ (event: "saved"): void; (event: "advanced"): void; (event: "busy", value: boolean): void }>();
const toast = useToast();
const title = computed(() => t(props.audience === "admin" ? "Admin chat" : "Customer chat"));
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
  const owned = full.resources.filter(resource => ownedBy(resource.audience, props.audience));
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
  // Admin sign-in is always on for the admin assistant: switch it on before the snapshot, so opening the tab
  // does not count as an unsaved change.
  if (needsAdminSetup) model.adminAuth.enabled = true;
  loadedDraft = snapshot();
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
  if (apiSource.value === "__new__" && !/^https?:\/\//.test(newUrl.value.trim())) result.unshift(t("Enter the full API address, for example https://api.example.com."));
  const source = model.sources.find(item => item.key === defaultSource.value);
  const needsToken = props.audience === "admin" || model.userAuth.enabled;
  if (source && source.auth !== (needsToken ? "user_token" : "none")) result.unshift(t("Choose a public API for visitors, or an API with a token for signed-in users. Use another URL if needed."));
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
  if (issueList.value.length) { error.value = tProblem(issueList.value[0]); return; }
  saving.value = true;
  emit("busy", true);
  try {
    const latest = await hub.app(props.app.id);
    const body = mergeAssistantSpec(baseline.value, toSpec(model), latest.custom_spec, props.audience);
    const saved = await hub.saveCustomApi(props.app.id, body);
    load(saved.custom_spec);
    emit("saved");
    toast.ok(t("{name} API saved", { name: title.value }));
  } catch (exc) {
    const message = errorMessage(exc);
    const used = /^The endpoint name '(.+)' is already used\. Choose another name\.$/.exec(message);
    error.value = used ? t("The endpoint name '{key}' is already used. Choose another name.", { key: used[1] }) : tProblem(message);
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
        <h2 class="section-title">{{ $t("API for {name}", { name: title }) }}</h2>
        <p class="mt-1 text-sm text-subtle">{{ $t(audience === 'admin' ? 'Connect the admin API, verify the role, then add the endpoints it may use.' : 'Used by the Public and Login embeds. Choose how users reach the chat, then add the endpoints they may read.') }}</p>
      </div>
      <span class="badge-neutral">{{ $t(audience === 'admin' ? 'Admin sign-in required' : 'Read only') }}</span>
    </header>

    <fieldset :disabled="!editable || saving" class="min-w-0 space-y-5">
      <section class="space-y-3 rounded-lg border border-line p-4">
        <h3 class="text-sm font-semibold">{{ $t("1. API connection") }}</h3>
        <label class="block"><span class="label">{{ $t("API to use") }}</span>
          <select v-model="apiSource" class="input" @change="applySource">
            <option value="">{{ $t("This app's API") }}</option>
            <option v-for="source in eligibleSources" :key="source.key" :value="source.key">{{ source.key }} - {{ source.base_url }}</option>
            <option value="__new__">{{ $t("Use another API URL") }}</option>
          </select>
        </label>
        <label v-if="apiSource === '__new__'" class="block"><span class="label">{{ $t("{name} API address", { name: title }) }}</span><input v-model="newUrl" class="input font-mono" type="url" placeholder="https://api.example.com" @input="applySource" /></label>
        <p v-else class="break-all font-mono text-xs text-subtle">{{ sourceUrl }}</p>
        <p class="text-xs text-subtle">{{ $t("The API choice applies to these endpoints only. The Customer chat and the Admin chat are saved separately.") }}</p>
      </section>

      <section class="space-y-3">
        <h3 class="text-sm font-semibold">{{ $t("2. {name} access", { name: title }) }}</h3>
        <CustomApiAccess v-if="audience === 'customer'" :model="model" :editable="editable && !saving" :public-api="app.auth_type === 'none'" compact />
        <div v-else class="space-y-3 rounded-lg border border-line p-4">
          <label class="block"><span class="label">{{ $t("How admins sign in") }}</span><select v-model="model.adminAuth.mode" class="input"><option value="token">{{ $t("Use the admin token from the website") }}</option><option value="form">{{ $t("Sign in through the API") }}</option></select></label>
          <p class="text-xs text-subtle">{{ $t("The token is verified against your API. Accounts without an allowed role get the Customer chat.") }}</p>
          <div v-if="model.adminAuth.mode === 'form'" class="grid gap-3 sm:grid-cols-2">
            <label><span class="label">{{ $t("Login endpoint") }}</span><input v-model="model.adminAuth.login_path" class="input font-mono" placeholder="/api/login" /></label>
            <label><span class="label">{{ $t("Token location in the response") }}</span><input v-model="model.adminAuth.token_path" class="input font-mono" placeholder="data.access_token" /></label>
            <label class="sm:col-span-2"><span class="label">{{ $t("Login fields") }}</span><input v-model="model.adminAuth.fields" class="input" placeholder="email, password" /></label>
          </div>
          <label class="block"><span class="label">{{ $t("Admin identity endpoint") }}</span><input v-model="model.adminAuth.me_path" class="input font-mono" placeholder="/api/me" /></label>
          <div class="grid gap-3 sm:grid-cols-2">
            <label><span class="label">{{ $t("Role location in the response") }}</span><input v-model="model.adminAuth.role_path" class="input font-mono" placeholder="role" /></label>
            <label><span class="label">{{ $t("Allowed roles") }}</span><input v-model="model.adminAuth.admin_roles" class="input" placeholder="owner, admin" /></label>
          </div>
          <details><summary class="cursor-pointer text-sm text-subtle">{{ $t("More response settings") }}</summary><label class="mt-3 block"><span class="label">{{ $t("User name location") }}</span><input v-model="model.adminAuth.name_path" class="input font-mono" placeholder="name" /></label></details>
        </div>
      </section>

      <section class="space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h3 class="text-sm font-semibold">{{ $t("3. {name} endpoints", { name: title }) }}</h3>
          <button type="button" class="btn-ghost btn-sm" @click="grouped = !grouped">{{ $t(grouped ? 'Simple view' : 'Group endpoints') }}</button>
        </div>
        <p class="text-xs text-subtle">{{ $t("New endpoints belong to {name} automatically.", { name: title }) }} {{ $t(audience === 'admin' ? 'Actions still need to be enabled in the Embed settings and confirmed when used.' : 'The Customer chat only uses GET endpoints.') }}</p>
        <CustomApiUserBar v-if="auth.enabled" v-model="testLinkId" v-model:signing-in="signingIn" :connector-id="app.id" :user-auth="auth" :editable="editable && !saving" />
        <p v-if="auth.enabled && audience === 'admin'" class="text-xs text-subtle">{{ $t("Test users are shared by the Customer chat and the Admin chat. To test admin endpoints, sign in with an account that has an allowed role.") }}</p>
        <CustomApiSimple v-if="!grouped" :model="model" :connector-id="app.id" :editable="editable && !saving" :link-id="testLinkId" :default-audience="audience" :default-source="defaultSource" @advanced="grouped = true" @sign-in="signingIn = true" />
        <CustomApiEditor v-else :model="model" :connector-id="app.id" :editable="editable && !saving" :link-id="testLinkId" :default-audience="audience" :default-source="defaultSource" @sign-in="signingIn = true" />
        <p class="text-xs text-subtle">{{ $t("For a new API URL, save the settings before using Send. Starting fields can be entered by hand and then detected from a GET response.") }}</p>
      </section>
    </fieldset>

    <details v-if="shared.length" class="rounded-lg border border-line p-4">
      <summary class="cursor-pointer text-sm font-medium">{{ $t("{n} older resources are shared", { n: shared.length }) }}</summary>
      <p class="mt-2 text-xs text-subtle">{{ $t("Shared endpoints stay available to the Customer chat and the Admin chat under their access rules. Manage the split in the advanced editor.") }}</p>
      <ul class="my-3 space-y-1 text-sm"><li v-for="resource in shared" :key="resource.key">{{ resource.name || resource.key }} <span class="text-subtle">({{ $t("{n} endpoints", { n: resource.endpoints.length }) }})</span></li></ul>
      <button type="button" class="btn-secondary btn-sm" :disabled="saving" @click="emit('advanced')">{{ $t("Manage shared endpoints") }}</button>
    </details>
    <p v-if="error" role="alert" class="rounded-lg bg-bad-soft p-3 text-sm text-bad">{{ error }}</p>
    <div class="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
      <span class="text-xs text-subtle">{{ $t(dirty ? 'There are unsaved changes' : 'Settings saved') }}</span>
      <div class="flex gap-2"><button v-if="dirty" type="button" class="btn-ghost" :disabled="saving" @click="load(app.custom_spec)">{{ $t("Discard") }}</button><button v-if="editable" type="button" class="btn-primary" :disabled="saving || !dirty" @click="save"><span v-if="saving" class="spinner" /> {{ $t("Save {name} API", { name: title }) }}</button></div>
    </div>
  </section>
</template>
