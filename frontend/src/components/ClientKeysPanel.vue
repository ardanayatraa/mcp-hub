<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";

import EmptyState from "@/components/EmptyState.vue";
import LoadingSkeleton from "@/components/LoadingSkeleton.vue";
import McpClientSetup from "@/components/McpClientSetup.vue";
import ModalDialog from "@/components/ModalDialog.vue";
import { hub, type AppSummary, type ClientKey, type McpAccessProfile, type SystemInfo, type Tool } from "@/services/hub";
import { useSession } from "@/stores/session";
import { useToast } from "@/stores/toast";
import { t } from "@/i18n";
import { errorMessage, timeAgo, untilLabel } from "@/utils/format";
import { MCP_CLIENTS, type McpClient } from "@/utils/mcpSetup";

// Client keys let AI clients call one app's tools. `scoped` shows only the keys of apps[0].
const props = withDefaults(defineProps<{ apps: AppSummary[]; scoped?: boolean; appsLoaded?: boolean; appsError?: string }>(),
  { scoped: false, appsLoaded: true, appsError: "" });
const session = useSession();
const toast = useToast();
const keys = ref<ClientKey[]>([]);
const tools = ref<Tool[]>([]);
const system = ref<SystemInfo | null>(null);
const loaded = ref(false);
const busy = ref(false);
const showRevoked = ref(false);
const profiles = ref<McpAccessProfile[]>([]);
const profilesLoaded = ref(false);
let profileRequest = 0;

const keyForm = ref({ open: false, editing: "" as string, name: "AI assistant", app_id: "", profile_id: "", ttl_days: 30 as number | null, write: false, limit: false, allowed: [] as string[] });
const created = ref<ClientKey | null>(null);
const revoking = ref<ClientKey | null>(null);

const scopedApp = computed(() => props.scoped ? props.apps[0] : undefined);
const setupClient = ref<McpClient>("claude");
const setupAppId = ref("");
const setupApp = computed(() => scopedApp.value ?? activeApps.value.find((app) => app.id === setupAppId.value) ?? activeApps.value[0]);
const createdApp = computed(() => props.apps.find((app) => app.app_id === created.value?.app_id));

async function load() {
  try {
    [keys.value, tools.value, system.value] = await Promise.all([hub.keys(scopedApp.value?.app_id), hub.tools(), hub.system()]);
  } catch (exc) {
    toast.error(errorMessage(exc));
  } finally {
    loaded.value = true;
  }
}
onMounted(load);

const visibleKeys = computed(() => keys.value.filter((key) => showRevoked.value || ["active", "blocked"].includes(key.status)));
const activeApps = computed(() => props.apps.filter((app) => app.status !== "archived"));
watch(() => [keyForm.value.open, keyForm.value.app_id] as const, async ([open, appId], old) => {
  const request = ++profileRequest;
  profiles.value = [];
  profilesLoaded.value = false;
  if (!open) return;
  if (old?.[0] && appId !== old[1]) keyForm.value.profile_id = "";
  const app = props.apps.find((item) => item.id === appId);
  if (!app) return;
  try {
    const rows = await hub.profiles(app.app_id);
    if (request === profileRequest) { profiles.value = rows; profilesLoaded.value = true; }
  } catch (exc) { if (request === profileRequest) toast.error(errorMessage(exc)); }
});
const appTools = computed(() => {
  const app = props.apps.find((item) => item.id === keyForm.value.app_id);
  const own = tools.value.filter((tool) => tool.app_id === app?.app_id && tool.status !== "archived")
    .map((tool) => ({ name: tool.mcp_name, label: tool.display_title, write: ["create", "update", "delete"].includes(tool.template) }));
  return [{ name: "list_data_sources", label: t("List data sources"), write: false }, { name: "run_report", label: t("Run report"), write: false },
          { name: "recall_memory", label: t("Recall memory (when memory is on)"), write: false },
          { name: "save_memory", label: t("Save memory (when memory is on)"), write: false },
          { name: "forget_memory", label: t("Forget memory (when memory is on)"), write: false }, ...own];
});
const writeNames = computed(() => new Set(appTools.value.filter((tool) => tool.write).map((tool) => tool.name)));
// A read-only key never keeps a tick on a tool that changes data.
watch(() => keyForm.value.write, (write) => {
  if (!write) keyForm.value.allowed = keyForm.value.allowed.filter((name) => !writeNames.value.has(name));
});
function newKey() {
  const name = MCP_CLIENTS.find((client) => client.id === setupClient.value)?.name ?? t("AI assistant");
  keyForm.value = { open: true, editing: "", name, app_id: setupApp.value?.id ?? "", profile_id: "", ttl_days: 30, write: false, limit: false, allowed: [] };
}

function editKey(key: ClientKey) {
  const app = props.apps.find((item) => item.app_id === key.app_id);
  keyForm.value = { open: true, editing: key.id, name: key.name, app_id: app?.id ?? "", profile_id: key.profile_id ?? "", ttl_days: 30, write: key.write,
                    limit: key.allowed_tools !== null, allowed: [...(key.allowed_tools ?? [])] };
}

async function saveKey() {
  if (!profilesLoaded.value) return;
  busy.value = true;
  const form = keyForm.value;
  try {
    const allowed_tools = form.limit ? form.allowed.filter((name) => form.write || !writeNames.value.has(name)) : null;
    const profile_id = form.profile_id || null;
    if (form.editing) {
      await hub.updateKey(form.editing, { name: form.name, write: form.write, allowed_tools, profile_id });
      toast.ok("Client key updated");
    } else {
      const app = props.apps.find((item) => item.id === form.app_id);
      created.value = await hub.createKey({ name: form.name, app_key: app?.app_key, environment: app?.environment,
                                            ttl_days: form.ttl_days, write: form.write, allowed_tools, profile_id });
    }
    keyForm.value.open = false;
    await load();
  } catch (exc) {
    toast.error(errorMessage(exc));
  } finally {
    busy.value = false;
  }
}

async function revoke() {
  if (!revoking.value) return;
  busy.value = true;
  try {
    await hub.revokeKey(revoking.value.id);
    toast.ok("Key revoked: calls using it are refused immediately");
    revoking.value = null;
    await load();
  } catch (exc) {
    toast.error(errorMessage(exc));
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <section>
    <label v-if="!scoped && activeApps.length && system?.mcp_url" class="mb-4 block max-w-sm">
      <span class="label">{{ $t("App to connect to AI") }}</span>
      <select :value="setupApp?.id" class="input" @change="setupAppId = ($event.target as HTMLSelectElement).value">
        <option v-for="app in activeApps" :key="app.id" :value="app.id">{{ app.name }} · {{ app.environment }}</option>
      </select>
    </label>
    <McpClientSetup v-if="system?.mcp_url && setupApp" v-model="setupClient" class="mb-8" :url="system.mcp_url" :app="setupApp"
                    :can-create="session.canWrite && setupApp.status !== 'archived'" @create-key="newKey" />

    <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
      <div v-if="scoped">
        <h2 class="section-title">{{ $t("Client keys") }}</h2>
        <p class="text-xs text-subtle">{{ $t("Keys AI clients use to call {name}'s tools through the Hub. Each is shown once.", { name: scopedApp?.name }) }}</p>
      </div>
      <label class="flex items-center gap-2 text-xs text-subtle" :class="scoped ? 'ml-auto' : ''">
        <input v-model="showRevoked" type="checkbox" /> {{ $t("Show revoked and expired") }}</label>
      <button v-if="session.canWrite && activeApps.length" class="btn-primary" type="button" @click="newKey">
        <AppIcon name="plus" :size="16" /> {{ $t("Create client key") }}</button>
      <RouterLink v-else-if="session.canWrite && appsLoaded && !appsError && !scoped" to="/apps/new" class="btn-primary">
        <AppIcon name="plus" :size="16" /> {{ $t("Set up Embed") }}</RouterLink>
    </div>

    <p v-if="appsError" class="mb-4 rounded-lg bg-bad-soft px-3 py-2 text-sm text-bad">{{ $t("Could not load apps: {error}", { error: appsError }) }}</p>
    <p v-else-if="appsLoaded && !activeApps.length && !scoped" class="mb-4 text-sm text-subtle">
      {{ $t("Client keys belong to an app. Set up an Embed first, then create its key here.") }}
    </p>
    <LoadingSkeleton v-if="!loaded" label="Loading client keys" />
    <EmptyState v-else-if="!visibleKeys.length" icon="key" title="No client keys"
                :text="scoped && !activeApps.length ? 'Archived apps cannot issue client keys.'
                  : appsLoaded && !activeApps.length && !appsError ? 'Set up an Embed before creating its client key.'
                  : 'A client key lets an AI client (an MCP client or your app\'s AI gateway) call this app\'s tools. It is shown once.'">
      <button v-if="session.canWrite && activeApps.length" class="btn-primary" type="button" @click="newKey">{{ $t("Create client key") }}</button>
      <RouterLink v-else-if="session.canWrite && appsLoaded && !appsError && !scoped" to="/apps/new" class="btn-primary">{{ $t("Set up your first Embed") }}</RouterLink>
    </EmptyState>
    <div v-else class="card overflow-x-auto">
      <table class="tbl">
        <thead><tr><th>{{ $t("Name") }}</th><th v-if="!scoped">{{ $t("App") }}</th><th>{{ $t("Permissions") }}</th><th>{{ $t("Tools") }}</th><th>{{ $t("Last used") }}</th><th>{{ $t("Status") }}</th><th /></tr></thead>
        <tbody>
          <tr v-for="key in visibleKeys" :key="key.id">
            <td class="font-medium">{{ key.name }}</td>
            <td v-if="!scoped" class="text-xs">{{ key.app_name }}<p class="text-subtle">{{ key.environment }}</p></td>
            <td><span :class="key.write ? 'badge-warn' : 'badge-neutral'">{{ $t(key.write ? "Read & write" : "Read") }}</span></td>
            <td class="text-xs">{{ key.allowed_tools === null ? $t("All allowed tools") : $t("{n} selected", { n: key.allowed_tools.length }) }}
              <p v-if="key.profile_id" class="text-subtle">{{ $t("Profile: {name}", { name: key.profile_name ?? $t('Unavailable') }) }}</p></td>
            <td class="text-xs text-subtle">{{ timeAgo(key.last_used_at) }}</td>
            <td class="text-xs">
              <span :class="key.status === 'active' ? 'badge-ok' : 'badge-neutral'">{{ $t(key.status) }}</span>
              <p v-if="key.status === 'blocked'" class="mt-1 text-subtle">{{ $t("Access profile is unavailable or disabled.") }}</p>
              <p v-if="key.status === 'active'" class="mt-1 text-subtle">{{ untilLabel(key.expires_at) }}</p>
            </td>
            <td class="whitespace-nowrap text-right">
              <template v-if="session.canWrite && ['active', 'blocked'].includes(key.status)">
                <button class="btn-ghost btn-sm" type="button" @click="editKey(key)">{{ $t("Edit") }}</button>
                <button class="btn-ghost btn-sm text-bad" type="button" @click="revoking = key">{{ $t("Revoke") }}</button>
              </template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <ModalDialog v-if="keyForm.open" :title="keyForm.editing ? 'Edit client key' : 'Create client key'" @close="keyForm.open = false">
      <form id="key-form" class="space-y-4" @submit.prevent="saveKey">
        <label class="block"><span class="label">{{ $t("Name") }}</span><input v-model="keyForm.name" class="input" required maxlength="120" :placeholder="$t('Support assistant')" /></label>
        <label v-if="!scoped" class="block"><span class="label">{{ $t("App") }}</span>
          <select v-model="keyForm.app_id" class="input" :disabled="!!keyForm.editing" required>
            <option v-for="app in activeApps" :key="app.id" :value="app.id">{{ app.name }} · {{ app.environment }}</option>
          </select></label>
        <label v-if="!keyForm.editing" class="block"><span class="label">{{ $t("Expires after") }}</span>
          <select v-model="keyForm.ttl_days" class="input"><option :value="1">{{ $t("1 day") }}</option><option :value="7">{{ $t("1 week") }}</option><option :value="30">{{ $t("1 month") }}</option><option :value="null">{{ $t("Never") }}</option></select></label>
        <p v-if="!keyForm.editing && keyForm.ttl_days === null" class="text-xs text-subtle">{{ $t("A key without expiry stays active until you revoke it or remove its app.") }}</p>
        <label class="block"><span class="label">{{ $t("Access profile") }}</span>
          <select v-model="keyForm.profile_id" class="input" :disabled="!profilesLoaded">
            <option value="">{{ $t("App permissions") }}</option>
            <option v-for="profile in profiles" :key="profile.id" :value="profile.id">{{ profile.name }}{{ profile.enabled ? '' : ` ${$t('(disabled)')}` }}</option>
          </select>
          <span class="hint">{{ $t("A profile further restricts this key's modules and tools. Disabled profiles block their keys.") }}</span></label>
        <label class="flex items-start gap-3 rounded-lg border border-line p-3">
          <input v-model="keyForm.write" type="checkbox" class="mt-0.5" />
          <span><span class="font-medium">{{ $t("Allow write tools") }}</span>
            <span class="block text-xs text-subtle">{{ $t("Lets this key call published create, update and delete tools. The app still checks the user and may require confirmation.") }}</span></span>
        </label>
        <div class="rounded-lg border border-line p-3">
          <label class="flex items-center gap-3"><input v-model="keyForm.limit" type="checkbox" /> <span class="font-medium">{{ $t("Only selected tools") }}</span></label>
          <div v-if="keyForm.limit" class="mt-3 max-h-48 space-y-1.5 overflow-y-auto">
            <p v-if="!keyForm.write && writeNames.size" class="text-xs text-subtle">
              <AppIcon name="lock" :size="12" class="mr-1 inline align-[-1px]" />{{ $t("Read-only key: tools that create, update or delete are off.") }}
              {{ $t("Tick") }} <span class="font-medium">{{ $t("Allow write tools") }}</span> {{ $t("to choose them.") }}</p>
            <label v-for="tool in appTools" :key="tool.name" class="flex items-center gap-2 text-sm"
                   :class="tool.write && !keyForm.write ? 'cursor-not-allowed opacity-50' : 'cursor-pointer'">
              <input v-model="keyForm.allowed" type="checkbox" :value="tool.name" :disabled="tool.write && !keyForm.write" />
              {{ tool.label }} <span class="font-mono text-xs text-subtle">{{ tool.name }}</span>
              <span v-if="tool.write" class="badge-warn">{{ $t("Changes data") }}</span>
            </label>
          </div>
        </div>
      </form>
      <template #footer>
        <button class="btn-secondary" type="button" @click="keyForm.open = false">{{ $t("Cancel") }}</button>
        <button class="btn-primary" type="submit" form="key-form" :disabled="busy || !keyForm.app_id || !profilesLoaded">
          <span v-if="busy" class="spinner" /> {{ $t(keyForm.editing ? "Save" : "Create key") }}</button>
      </template>
    </ModalDialog>

    <ModalDialog v-if="created" title="Client key created" wide @close="created = null">
      <div class="space-y-4">
        <div class="rounded-lg border border-warn/40 bg-warn-soft p-3 text-sm">{{ $t("Copy the key now. For security it is stored as a hash and cannot be shown again.") }}</div>
        <div class="flex items-center gap-2"><code class="code flex-1 break-all py-2">{{ created.token }}</code><CopyButton :text="created.token ?? ''" /></div>
        <McpClientSetup v-if="system?.mcp_url" v-model="setupClient" :url="system.mcp_url" :app="createdApp" :token="created.token" />
        <p v-else class="text-sm text-subtle">{{ $t("Copy your key now, then reopen Connect AI to load the client setup instructions.") }}</p>
      </div>
      <template #footer><button class="btn-primary" type="button" @click="created = null">{{ $t("Done") }}</button></template>
    </ModalDialog>

    <ModalDialog v-if="revoking" :title="$t('Revoke {name}?', { name: revoking.name })" @close="revoking = null">
      <p class="text-sm text-subtle">{{ $t("Clients using this key lose access immediately. This cannot be undone; create a new key if needed.") }}</p>
      <template #footer>
        <button class="btn-secondary" type="button" @click="revoking = null">{{ $t("Cancel") }}</button>
        <button class="btn-danger" type="button" :disabled="busy" @click="revoke"><span v-if="busy" class="spinner" /> {{ $t("Revoke key") }}</button>
      </template>
    </ModalDialog>
  </section>
</template>
