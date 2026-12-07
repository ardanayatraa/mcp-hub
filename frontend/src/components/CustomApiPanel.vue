<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";

import CustomApiEditor from "@/components/CustomApiEditor.vue";
import CustomApiAccess from "@/components/CustomApiAccess.vue";
import CustomApiSources from "@/components/CustomApiSources.vue";
import CustomApiSimple from "@/components/CustomApiSimple.vue";
import CustomApiUserBar from "@/components/CustomApiUserBar.vue";
import AssistantApiManager from "@/components/AssistantApiManager.vue";
import { hub, type AppDetail } from "@/services/hub";
import { t, tProblem } from "@/i18n";
import { useToast } from "@/stores/toast";
import { errorMessage } from "@/utils/format";
import { emptyResource, fromSpec, problems, toSpec, type Model } from "@/utils/customApiSpec";

const props = defineProps<{ app: AppDetail; editable: boolean; advancedOnly?: boolean }>();
const emit = defineEmits<{ (event: "saved"): void }>();
const toast = useToast();
const assistant = ref<"customer" | "admin">("customer");
const assistantBusy = ref(false);
const advanced = ref(!!props.advancedOnly);

const EXAMPLE = {
  resources: {
    product: {
      name: "Products",
      alias: ["produk", "menu"],
      fields: { id: "integer", title: "string", price: "number" },
      endpoints: [
        { name: "daftar_produk", path: "/products", result_path: "products" },
        { name: "cari_produk", path: "/products/search", params: { q: "string" }, required: ["q"], result_path: "products" },
        { name: "detail_produk", path: "/products/{id}" },
      ],
    },
  },
};

type Mode = "simple" | "visual" | "json";
const model = reactive<Model>(fromSpec(props.app.custom_spec ?? null));
// One card per endpoint, unless a saved resource groups several endpoints.
const mode = ref<Mode>(model.resources.every((item) => item.endpoints.length === 1) ? "simple" : "visual");
const text = ref("");
const error = ref("");
const saving = ref(false);
const testLinkId = ref("");
const signingIn = ref(false);
watch(() => model.publicChat, (publicChat) => { if (publicChat) { testLinkId.value = ""; signingIn.value = false; } });

// What the editor was last filled from. The app page refreshes itself in the background, and a refresh that
// brings the same saved list must not wipe what is being typed.
let loadedJson = "";
function load() {
  loadedJson = JSON.stringify(props.app.custom_spec ?? null);
  Object.assign(model, fromSpec(props.app.custom_spec ?? null));
  text.value = JSON.stringify(props.app.custom_spec ?? EXAMPLE, null, 2);
  error.value = "";
}
load();
watch(() => props.app.custom_spec, () => {
  if (JSON.stringify(props.app.custom_spec ?? null) !== loadedJson) load();
});

const saved = computed(() => !!props.app.custom_spec?.resources);
const issues = computed(() => (mode.value === "json" ? [] : problems(model)));

function switchTo(next: Mode) {
  error.value = "";
  if (next === mode.value) return;
  if (next === "json") {
    text.value = JSON.stringify(toSpec(model), null, 2);
  } else if (mode.value === "json") {
    try {
      Object.assign(model, fromSpec(JSON.parse(text.value)));
    } catch {
      error.value = t("This is not valid JSON, so it cannot be shown visually yet.");
      return;
    }
  }
  mode.value = next;
}

async function save() {
  error.value = "";
  let body: unknown;
  if (mode.value !== "json") {
    if (issues.value.length) { error.value = tProblem(issues.value[0]); return; }
    body = toSpec(model);
  } else {
    try {
      body = JSON.parse(text.value);
    } catch {
      error.value = t("This is not valid JSON. Check for a missing comma, quote or bracket.");
      return;
    }
  }
  saving.value = true;
  try {
    await hub.saveCustomApi(props.app.id, body);
    toast.ok("Endpoints saved. Test the connection, then activate the app.");
    emit("saved");
  } catch (exc) {
    error.value = errorMessage(exc);
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <section v-if="!advancedOnly" v-show="!advanced" class="space-y-5">
    <header class="flex flex-wrap items-center justify-between gap-3">
      <nav class="segmented" role="tablist" :aria-label="$t('API assistant')">
        <button type="button" role="tab" class="segmented-item" :aria-selected="assistant === 'customer'" :disabled="assistantBusy" @click="assistant = 'customer'">{{ $t("Customer Service") }}</button>
        <button type="button" role="tab" class="segmented-item" :aria-selected="assistant === 'admin'" :disabled="assistantBusy" @click="assistant = 'admin'">{{ $t("Admin Assistant") }}</button>
      </nav>
      <button type="button" class="btn-ghost btn-sm" :disabled="assistantBusy" @click="advanced = true">{{ $t("Advanced editor") }}</button>
    </header>
    <KeepAlive><AssistantApiManager :key="assistant" :app="app" :editable="editable" :audience="assistant" @saved="emit('saved')" @advanced="advanced = true" @busy="assistantBusy = $event" /></KeepAlive>
  </section>
  <section v-if="advanced" class="space-y-4">
    <button v-if="!advancedOnly" type="button" class="btn-secondary btn-sm" @click="advanced = false">{{ $t("Back to assistant management") }}</button>
    <section class="grid gap-6 xl:grid-cols-3">
    <form class="card card-pad space-y-4 xl:col-span-2" @submit.prevent="save">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 class="section-title">{{ $t("API of {url}", { url: app.base_url }) }}</h2>
          <p class="text-sm text-subtle">
            {{ $t("Describe the requests AI may send, like in an API client. Each endpoint becomes a tool named") }}
            <span class="code">{{ app.app_key }}__resource__endpoint</span>. {{ $t("Customer chat reads data; admin chat can request confirmed actions.") }}
          </p>
        </div>
        <div class="inline-flex rounded-lg border border-line p-0.5 text-sm" role="tablist" :aria-label="$t('Editor mode')">
          <button type="button" role="tab" :aria-selected="mode === 'simple'" :class="mode === 'simple' ? 'btn-primary btn-sm' : 'btn-ghost btn-sm'" @click="switchTo('simple')">{{ $t("Simple") }}</button>
          <button type="button" role="tab" :aria-selected="mode === 'visual'" :class="mode === 'visual' ? 'btn-primary btn-sm' : 'btn-ghost btn-sm'" @click="switchTo('visual')">{{ $t("Advanced") }}</button>
          <button type="button" role="tab" :aria-selected="mode === 'json'" :class="mode === 'json' ? 'btn-primary btn-sm' : 'btn-ghost btn-sm'" @click="switchTo('json')">JSON</button>
        </div>
      </div>

      <CustomApiAccess v-if="mode !== 'json'" :model="model" :editable="editable" :public-api="app.auth_type === 'none'" />
      <CustomApiSources v-if="mode !== 'json'" :model="model" :editable="editable" />
      <CustomApiUserBar v-if="mode !== 'json' && !model.publicChat" v-model="testLinkId" v-model:signing-in="signingIn"
                        :connector-id="app.id" :user-auth="model.userAuth" :editable="editable" />

      <CustomApiSimple v-if="mode === 'simple'" :model="model" :connector-id="app.id" :editable="editable"
                       :link-id="testLinkId" @advanced="switchTo('visual')" @sign-in="signingIn = true" />
      <CustomApiEditor v-else-if="mode === 'visual'" :model="model" :connector-id="app.id" :editable="editable"
                       :link-id="testLinkId" @sign-in="signingIn = true" />
      <textarea v-else v-model="text" class="input min-h-[26rem] font-mono text-xs leading-relaxed" spellcheck="false"
                :disabled="!editable || saving" :aria-label="$t('Endpoint list as JSON')" />

      <ul v-if="issues.length" class="rounded-lg bg-warn-soft px-3 py-2 text-sm">
        <li v-for="item in issues.slice(0, 4)" :key="item">{{ $tProblem(item) }}</li>
      </ul>
      <p v-if="error" role="alert" class="rounded-lg bg-bad-soft px-3 py-2 text-sm text-bad">{{ error }}</p>
      <div v-if="editable" class="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
        <button v-if="mode === 'json'" type="button" class="btn-ghost btn-sm" :disabled="saving" @click="text = JSON.stringify(EXAMPLE, null, 2)">{{ $t("Insert example") }}</button>
        <span v-else />
        <div class="flex items-center gap-3">
          <span v-if="saved" class="text-xs text-ok">{{ $t("Saved") }}</span>
          <button class="btn-primary" type="submit" :disabled="saving || issues.length > 0">
            <span v-if="saving" class="spinner" /> {{ $t(saving ? "Saving…" : "Save endpoints") }}</button>
        </div>
      </div>
    </form>

    <aside class="card card-pad space-y-3 self-start text-sm">
      <h2 class="section-title">{{ $t("How it works") }}</h2>
      <dl class="space-y-2 text-subtle">
        <div><dt class="font-medium text-ink">Send</dt>
          <dd>{{ $t("Sends the request to the API with this connection's credentials and shows the answer. One click then fills in where the records are and which fields exist.") }}</dd></div>
        <div><dt class="font-medium text-ink">{{ $t("Fields AI may see") }}</dt>
          <dd>{{ $t("Only these reach AI, whatever else the API returns. Names such as email or password are always blocked.") }}</dd></div>
        <div><dt class="font-medium text-ink">{{ $t("Parameters") }}</dt>
          <dd>{{ $t("Query values for GET/DELETE, or JSON body fields for POST/PUT/PATCH.") }} <span class="code">{id}</span> {{ $t("in the path becomes a required parameter. Test values are only used by Send and are not saved.") }}</dd></div>
        <div><dt class="font-medium text-ink">Headers</dt>
          <dd>{{ $t("Fixed, non-secret headers for one endpoint. The API key belongs to the connection (Connection tab), stored encrypted.") }}</dd></div>
        <div><dt class="font-medium text-ink">{{ $t("Data per user") }}</dt>
          <dd>{{ $t("Choose public access for public data, or API login / an existing token for each user's own data. The API decides what a signed-in user sees.") }}</dd></div>
      </dl>
      <p class="text-xs text-subtle">{{ $t("Saving applies right away; nothing is redeployed.") }}</p>
    </aside>
    </section>
  </section>
</template>
