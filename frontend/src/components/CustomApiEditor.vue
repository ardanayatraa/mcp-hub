<script setup lang="ts">
import { reactive, ref } from "vue";

import CustomApiResourceAccess from "@/components/CustomApiResourceAccess.vue";
import { hub, type CustomApiProbe } from "@/services/hub";
import { t } from "@/i18n";
import { useToast } from "@/stores/toast";
import { errorMessage } from "@/utils/format";
import { emptyEndpoint, emptyResource, FIELD_TYPES, slug, type Endpoint, type Field, type Model, type Resource } from "@/utils/customApiSpec";

const props = defineProps<{ model: Model; connectorId: string; editable: boolean; linkId?: string; defaultAudience?: "customer" | "admin"; defaultSource?: string }>();
const emit = defineEmits<{ (event: "signIn"): void }>();
const toast = useToast();

// One test result per endpoint, kept only while this page is open.
const results = reactive<Record<string, CustomApiProbe & { error?: string; busy?: boolean }>>({});
const open = ref<Record<string, boolean>>({});
const slot = (resource: Resource, endpoint: Endpoint) => `${resource.key}/${endpoint.name}/${props.model.resources.indexOf(resource)}`;

function addResource() {
  const resource = emptyResource();
  resource.audience = props.defaultAudience || "both";
  resource.source = props.defaultSource || "";
  props.model.resources.push(resource);
}
function removeResource(index: number) { props.model.resources.splice(index, 1); }
function addEndpoint(resource: Resource) { resource.endpoints.push(emptyEndpoint()); }
function removeEndpoint(resource: Resource, index: number) { resource.endpoints.splice(index, 1); }
function addField(resource: Resource) { resource.fields.push({ name: "", type: "string", nullable: false, maxLength: null }); }
function nameResource(resource: Resource) {
  const key = (name: string) => props.defaultAudience ? `${props.defaultAudience}_${slug(name)}`.slice(0, 40) : slug(name);
  if (!resource.key || resource.key === key(resource.name.slice(0, -1))) resource.key = key(resource.name);
}

async function send(resource: Resource, endpoint: Endpoint) {
  if (endpoint.method !== "GET") return;
  const key = slot(resource, endpoint);
  results[key] = { status: 0, elapsed_ms: 0, json: false, busy: true } as never;
  try {
    const params: Record<string, string> = {};
    for (const param of endpoint.params.filter((item) => item.name.trim() && item.test !== "")) params[param.name.trim()] = param.test;
    const headers: Record<string, string> = {};
    for (const header of endpoint.headers.filter((item) => item.name.trim() && item.value)) headers[header.name.trim()] = header.value;
    // Placeholders in the path take their value from the matching test value.
    for (const match of endpoint.path.matchAll(/\{([A-Za-z][A-Za-z0-9_]*)\}/g)) {
      if (!(match[1] in params)) throw new Error(t("Give a test value for {name} under Parameters.", { name: `{${match[1]}}` }));
    }
    results[key] = {
      ...(await hub.probeCustomApi(props.connectorId, {
        path: endpoint.path.trim(), params, headers, ...(resource.source ? { source: resource.source } : {}), ...(props.linkId ? { link_id: props.linkId } : {}),
      })),
      busy: false,
    };
  } catch (exc) {
    results[key] = { status: 0, elapsed_ms: 0, json: false, busy: false, error: errorMessage(exc) } as never;
  }
}

function useDetected(resource: Resource, endpoint: Endpoint) {
  const found = results[slot(resource, endpoint)];
  if (!found?.fields) return;
  endpoint.result_path = found.result_path ?? "";
  const keep = new Map(resource.fields.map((field) => [field.name, field]));
  const next: Field[] = [];
  for (const [name, raw] of Object.entries(found.fields)) {
    if (found.sensitive?.includes(name)) continue;
    const type = raw.replace(/\?$/, "") as Field["type"];
    next.push(keep.get(name) ?? { name, type: FIELD_TYPES.includes(type) ? type : "string", nullable: raw.endsWith("?"), maxLength: null });
  }
  if (next.length) resource.fields = next;
  toast.ok("Result path and fields filled in from the response");
}

const statusTone = (status: number) => (status >= 200 && status < 300 ? "text-ok" : status === 0 ? "text-subtle" : "text-bad");
</script>

<template>
  <div class="space-y-5">
    <section v-for="(resource, index) in model.resources" :key="index" class="rounded-lg border border-line">
      <header class="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-muted/40 px-4 py-3">
        <h3 class="text-sm font-semibold">{{ resource.name || resource.key || $t("New resource") }}</h3>
        <button v-if="editable" type="button" class="btn-ghost btn-sm text-bad" @click="removeResource(index)">{{ $t("Remove resource") }}</button>
      </header>
      <div class="space-y-5 p-4">
        <CustomApiResourceAccess v-if="!defaultAudience" :model="model" :resource="resource" :editable="editable" />
        <label v-if="defaultAudience === 'customer'" class="flex items-center gap-2 text-sm"><input type="checkbox" :checked="resource.audience === 'public'" :disabled="!editable" @change="resource.audience = ($event.target as HTMLInputElement).checked ? 'public' : 'customer'" /> {{ $t("Also for visitors who have not signed in (Public embed, sent without a token)") }}</label>
        <div class="grid gap-3 sm:grid-cols-3">
          <label><span class="label">{{ $t("Name") }}</span><input v-model="resource.name" class="input" :placeholder="$t('Products')" :disabled="!editable" @input="nameResource(resource)" /></label>
          <label><span class="label">{{ $t("Key") }}</span><input v-model="resource.key" class="input font-mono" placeholder="products" :disabled="!editable" />
            <span class="hint">{{ $t("Part of each tool's name.") }}</span></label>
          <label><span class="label">{{ $t("Also called") }}</span><input v-model="resource.alias" class="input" placeholder="produk, barang" :disabled="!editable" />
            <span class="hint">{{ $t("Everyday words, comma separated.") }}</span></label>
        </div>

        <div>
          <div class="mb-2 flex items-center justify-between">
            <h4 class="text-xs font-semibold uppercase tracking-wide text-subtle">{{ $t("Fields AI may see") }}</h4>
            <button v-if="editable" type="button" class="btn-ghost btn-sm" @click="addField(resource)">{{ $t("+ Field") }}</button>
          </div>
          <div class="space-y-2">
            <div v-for="(field, n) in resource.fields" :key="n" class="grid grid-cols-[1fr_7rem_auto_5.5rem_auto] items-center gap-2">
              <input v-model="field.name" class="input font-mono" :placeholder="$t('field name')" :disabled="!editable" :aria-label="$t('Field name')" />
              <select v-model="field.type" class="input" :disabled="!editable" :aria-label="$t('Field type')"><option v-for="t in FIELD_TYPES" :key="t">{{ t }}</option></select>
              <label class="flex items-center gap-1 text-xs"><input v-model="field.nullable" type="checkbox" :disabled="!editable" /> {{ $t("may be empty") }}</label>
              <input v-if="field.type === 'string'" v-model.number="field.maxLength" class="input" type="number" min="1" max="2000" :placeholder="$t('max length')" :disabled="!editable" :aria-label="$t('Maximum length')" />
              <span v-else />
              <button v-if="editable" type="button" class="btn-ghost btn-sm text-bad" :aria-label="$t('Remove field')" @click="resource.fields.splice(n, 1)">✕</button>
            </div>
          </div>
        </div>

        <div class="space-y-3">
          <div class="flex items-center justify-between">
            <h4 class="text-xs font-semibold uppercase tracking-wide text-subtle">{{ $t("Endpoints") }}</h4>
            <button v-if="editable" type="button" class="btn-secondary btn-sm" @click="addEndpoint(resource)">{{ $t("+ Endpoint") }}</button>
          </div>

          <article v-for="(endpoint, e) in resource.endpoints" :key="e" class="space-y-3 rounded-lg border border-line p-3">
            <div class="flex flex-wrap items-center gap-2">
              <select v-model="endpoint.method" class="input w-28 font-mono" :disabled="!editable" :aria-label="$t('HTTP method')"><option v-for="method in defaultAudience === 'customer' ? ['GET'] : ['GET', 'POST', 'PUT', 'PATCH', 'DELETE']" :key="method" :value="method">{{ method }}</option></select>
              <input v-model="endpoint.path" class="input min-w-[14rem] flex-1 font-mono" placeholder="/products/search" :disabled="!editable" :aria-label="$t('Path')" />
              <button type="button" class="btn-primary btn-sm" :disabled="results[slot(resource, endpoint)]?.busy || endpoint.method !== 'GET'" @click="send(resource, endpoint)">
                <span v-if="results[slot(resource, endpoint)]?.busy" class="spinner" /> {{ $t("Send") }}</button>
              <button v-if="editable" type="button" class="btn-ghost btn-sm text-bad" :aria-label="$t('Remove endpoint')" @click="removeEndpoint(resource, e)">✕</button>
            </div>
            <div class="grid gap-3 sm:grid-cols-3">
              <label><span class="label">{{ $t("Name") }}</span><input v-model="endpoint.name" class="input font-mono" placeholder="search" :disabled="!editable" /></label>
              <label><span class="label">{{ $t("Records are at") }}</span><input v-model="endpoint.result_path" class="input font-mono" :placeholder="$t('products (empty = the body)')" :disabled="!editable" /></label>
              <label><span class="label">{{ $t("What it returns") }}</span><input v-model="endpoint.description" class="input" :placeholder="$t('Search the catalogue')" :disabled="!editable" /></label>
            </div>

            <div class="grid gap-4 lg:grid-cols-2">
              <div>
                <div class="mb-1 flex items-center justify-between">
                  <span class="label mb-0">{{ $t("Parameters") }}</span>
                  <button v-if="editable" type="button" class="btn-ghost btn-sm" @click="endpoint.params.push({ name: '', type: 'string', required: false, test: '' })">{{ $t("+ Parameter") }}</button>
                </div>
                <p v-if="!endpoint.params.length" class="text-xs text-subtle">{{ $t("None. Use") }} <span class="code">{id}</span> {{ $t("in the path for a value taken from the question.") }}</p>
                <div v-for="(param, n) in endpoint.params" :key="n" class="mb-2 grid grid-cols-[1fr_6.5rem_auto_1fr_auto] items-center gap-2">
                  <input v-model="param.name" class="input font-mono" placeholder="q" :disabled="!editable" :aria-label="$t('Parameter name')" />
                  <select v-model="param.type" class="input" :disabled="!editable" :aria-label="$t('Parameter type')"><option v-for="t in FIELD_TYPES" :key="t">{{ t }}</option></select>
                  <label class="flex items-center gap-1 text-xs"><input v-model="param.required" type="checkbox" :disabled="!editable" /> {{ $t("required") }}</label>
                  <input v-model="param.test" class="input" :placeholder="$t('test value')" :aria-label="$t('Test value (not saved)')" />
                  <button v-if="editable" type="button" class="btn-ghost btn-sm text-bad" :aria-label="$t('Remove parameter')" @click="endpoint.params.splice(n, 1)">✕</button>
                </div>
              </div>
              <div>
                <div class="mb-1 flex items-center justify-between">
                  <span class="label mb-0">{{ $t("Headers") }}</span>
                  <button v-if="editable" type="button" class="btn-ghost btn-sm" @click="endpoint.headers.push({ name: '', value: '' })">{{ $t("+ Header") }}</button>
                </div>
                <p v-if="!endpoint.headers.length" class="text-xs text-subtle">{{ $t("None. Fixed, non-secret headers only; the API key belongs to the connection.") }}</p>
                <div v-for="(header, n) in endpoint.headers" :key="n" class="mb-2 grid grid-cols-[1fr_1fr_auto] items-center gap-2">
                  <input v-model="header.name" class="input font-mono" placeholder="Accept-Language" :disabled="!editable" :aria-label="$t('Header name')" />
                  <input v-model="header.value" class="input font-mono" placeholder="id" :disabled="!editable" :aria-label="$t('Header value')" />
                  <button v-if="editable" type="button" class="btn-ghost btn-sm text-bad" :aria-label="$t('Remove header')" @click="endpoint.headers.splice(n, 1)">✕</button>
                </div>
              </div>
            </div>

            <div v-if="results[slot(resource, endpoint)] && !results[slot(resource, endpoint)].busy" class="space-y-2 rounded-lg bg-muted/60 p-3 text-sm">
              <p v-if="results[slot(resource, endpoint)].error" class="text-bad">{{ results[slot(resource, endpoint)].error }}</p>
              <template v-else>
                <p>
                  <span class="font-mono font-semibold" :class="statusTone(results[slot(resource, endpoint)].status)">{{ results[slot(resource, endpoint)].status }}</span>
                  <span class="text-subtle"> · {{ results[slot(resource, endpoint)].elapsed_ms }} ms</span>
                  <span v-if="results[slot(resource, endpoint)].user_rejected" class="text-subtle">
                    · {{ $t("this user's sign-in was refused.") }}
                    <button v-if="editable" type="button" class="font-medium underline" @click="emit('signIn')">{{ $t("Sign in again") }}</button>
                  </span>
                  <span v-else-if="results[slot(resource, endpoint)].needs_user_sign_in || ([401, 403].includes(results[slot(resource, endpoint)].status) && !linkId)" class="text-subtle">
                    · {{ $t("this API wants a signed-in user.") }}
                    <button v-if="editable" type="button" class="font-medium underline" @click="emit('signIn')">{{ $t("Sign in as user") }}</button>
                  </span>
                  <span v-else-if="!results[slot(resource, endpoint)].json" class="text-subtle"> · {{ $t("the answer is not JSON") }}</span>
                </p>
                <template v-if="results[slot(resource, endpoint)].fields">
                  <p class="text-xs text-subtle">
                    {{ $t("Records at") }} <span class="code">{{ results[slot(resource, endpoint)].result_path || $t("(the body)") }}</span>,
                    {{ $t("{n} found.", { n: results[slot(resource, endpoint)].count }) }}
                    {{ $t("Fields:") }} <span class="font-mono">{{ Object.entries(results[slot(resource, endpoint)].fields ?? {}).map(([k, v]) => `${k}: ${v}`).join(", ") }}</span>
                  </p>
                  <p v-if="results[slot(resource, endpoint)].sensitive?.length" class="text-xs text-warn">
                    {{ $t("Blocked from AI as sensitive:") }} {{ results[slot(resource, endpoint)].sensitive?.join(", ") }}</p>
                  <pre class="max-h-40 overflow-auto rounded bg-surface p-2 font-mono text-xs">{{ JSON.stringify(results[slot(resource, endpoint)].sample, null, 2) }}</pre>
                  <button v-if="editable" type="button" class="btn-secondary btn-sm" @click="useDetected(resource, endpoint)">{{ $t("Use this result path and these fields") }}</button>
                </template>
              </template>
            </div>
          </article>
        </div>
      </div>
    </section>

    <button v-if="editable" type="button" class="btn-secondary" @click="addResource">{{ $t("+ Resource") }}</button>
  </div>
</template>
