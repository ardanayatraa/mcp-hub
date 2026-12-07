<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";

import CodeBlock from "@/components/CodeBlock.vue";
import CustomApiPanel from "@/components/CustomApiPanel.vue";
import AssistantApiManager from "@/components/AssistantApiManager.vue";
import ToggleSwitch from "@/components/ToggleSwitch.vue";
import { hub, type AppDetail, type EmbedAudience, type EmbedUser, type EmbedWidget, type ToolSwitchRow } from "@/services/hub";
import type { AssistantAudience } from "@/utils/assistantApi";
import { t } from "@/i18n";
import { useToast } from "@/stores/toast";
import { dateTime, errorMessage, timeAgo } from "@/utils/format";
import { fromSpec } from "@/utils/customApiSpec";

const props = defineProps<{ app: AppDetail; editable: boolean }>();
const emit = defineEmits<{ (event: "saved"): void }>();
const toast = useToast();
const route = useRoute();
// Two embeds per app: one for visitors, one for everyone who signs in. Administrators sign in to the same Login
// embed and get the admin settings when the app reports their role.
const embedTabs = [
  { key: "public", label: "Public" },
  { key: "login", label: "Login" },
] as const;
const profileTabs = [
  { key: "customer", label: "Customers" },
  { key: "admin", label: "Admins" },
] as const;

const initial = route.query.audience;
const audience = ref<EmbedAudience>(initial === "public" || initial === "admin" ? initial : "customer");
const tab = computed(() => (audience.value === "public" ? "public" : "login"));
const isAdmin = computed(() => audience.value === "admin");
// Endpoints for visitors are managed with the customer ones (marked "Everyone").
const managerAudience = computed<AssistantAudience>(() => (audience.value === "admin" ? "admin" : "customer"));
const chooseTab = (key: "public" | "login") => { audience.value = key === "public" ? "public" : "customer"; };
watch(audience, () => { confirming.value = ""; void load(); });
const widget = ref<EmbedWidget | null>(null);
const users = ref<EmbedUser[]>([]);
const form = ref({ enabled: false, title: "", accent: "#2563eb", position: "right" as "left" | "right", session_days: 30, origins: "", instructions: "", allow_actions: false, skills: "", allSkills: true });
const pending = ref("");
const loading = ref(false);
const error = ref("");
// A second click confirms actions that cut users off.
const confirming = ref("");

// Each profile has its own allowlist. Customer profiles never offer write tools.
const toolRows = ref<ToolSwitchRow[]>([]);
const toolMode = ref<"all" | "some">("all");
const picked = ref<string[]>([]);
const editingEndpoints = ref(false);
const apiBusy = ref(false);

function fill(value: EmbedWidget) {
  widget.value = value;
  form.value = { enabled: value.enabled, title: value.title, accent: value.accent, position: value.position,
                 session_days: value.session_days, origins: value.allowed_origins.join("\n"), instructions: value.instructions, allow_actions: value.allow_actions,
                 skills: (value.allowed_skills ?? []).join("\n"), allSkills: value.allowed_skills === null };
  toolMode.value = value.allowed_tools === null ? "all" : "some";
  picked.value = [...(value.allowed_tools ?? [])];
}

async function load() {
  const target = audience.value;
  loading.value = true;
  error.value = "";
  try {
    const [value, tools, definitions] = await Promise.all([hub.embed(props.app.id, target), hub.toolSwitches(props.app.id), hub.tools()]);
    // Everyone signs in to the Login embed, administrators too.
    const members = props.editable && target !== "public" ? await hub.embedUsers(props.app.id, "customer") : [];
    if (target !== audience.value) return;
    fill(value);
    const moduleFor = new Map(definitions.filter(tool => tool.connector_id === props.app.id).map(tool => [tool.id, tool.module_key]));
    const resources = new Map(fromSpec(props.app.custom_spec).resources.map(resource => [resource.key, resource.audience || "both"]));
    const publicApi = (props.app.custom_spec as { public_chat?: boolean } | null)?.public_chat === true;
    const readable = target === "public" ? (publicApi ? ["both", "customer", "public"] : ["public"]) : ["both", "public", target];
    toolRows.value = tools.tools.filter(row => {
      const audience = row.tool_id ? resources.get(moduleFor.get(row.tool_id) || "") || "both" : "both";
      return (target === "admin" || !row.write) && row.kind !== "memory" && readable.includes(audience);
    });
    users.value = members;
  } catch (exc) {
    error.value = errorMessage(exc);
  } finally {
    loading.value = false;
  }
}
onMounted(load);

const appTools = computed(() => toolRows.value.filter((row) => row.kind === "app"));
const builtIn = computed(() => toolRows.value.filter((row) => row.kind !== "app"));
// Names picked earlier whose endpoint was removed since; they are dropped on the next save.
const known = computed(() => new Set(toolRows.value.map((row) => row.name)));
const toolsChanged = computed(() => {
  const saved = widget.value?.allowed_tools ?? null;
  if (toolMode.value === "all") return saved !== null;
  const now = [...new Set(picked.value.filter((name) => known.value.has(name)))].sort();
  return saved === null || JSON.stringify(now) !== JSON.stringify([...saved].filter((name) => known.value.has(name)).sort());
});

// Everything the embedded chat needs, in the order it is usually done.
const steps = computed(() => {
  const value = widget.value;
  if (!value) return [];
  const access = {
    public: value.ready.access_configured ? "Visitors can chat without signing in."
      : "Make the API public, or mark the endpoints visitors may read as \"Everyone\" in the endpoint list.",
    customer: "Set up a sign-in in the endpoint list: API login, the token your page already has, or admin identity.",
    admin: "Configure admin identity verification in Endpoints.",
  }[audience.value];
  return [
    { done: appTools.value.length > 0, text: "Register at least one endpoint (below, or in the Endpoints tab).", action: "endpoints" },
    { done: !!(value.ready.access_configured ?? value.ready.user_sign_in), text: access, action: "endpoints" },
    { done: value.ready.app_active, text: "Test the connection and activate the app (buttons at the top).", action: "" },
    { done: value.ready.chat_enabled, text: "Turn the chat on in the Chat tab (its model, instructions and welcome message are used here too).", action: "" },
    ...(isAdmin.value ? [] : [{ done: value.allowed_origins.length > 0, text: "List the websites that may show it.", action: "" }]),
    { done: value.enabled, text: isAdmin.value ? "Switch the admin settings on and save." : "Switch the embedded chat on and save.", action: "" },
  ];
});
const allDone = computed(() => steps.value.every((step) => step.done));
const blocking = computed(() => {
  const value = widget.value?.ready;
  return !!value && (!(value.access_configured ?? value.user_sign_in) || !value.app_active || !value.chat_enabled);
});

async function save() {
  if (loading.value) return;
  error.value = "";
  pending.value = "save";
  try {
    const { origins, skills, allSkills, ...rest } = form.value;
    fill(await hub.updateEmbed(props.app.id, { ...rest, allowed_skills: allSkills ? null : skills.split(/[,\s]+/).filter(Boolean), allowed_origins: origins.split(/\s+/).filter(Boolean) }, audience.value));
    toast.ok("Embedded chat saved");
  } catch (exc) {
    error.value = errorMessage(exc);
  } finally {
    pending.value = "";
  }
}

async function saveTools() {
  if (loading.value) return;
  if (toolMode.value === "some" && !picked.value.some((name) => known.value.has(name))) {
    toast.error("Pick at least one tool, or choose Every tool.");
    return;
  }
  pending.value = "tools";
  try {
    const allowed = toolMode.value === "all" ? null : picked.value.filter((name) => known.value.has(name));
    fill(await hub.updateEmbed(props.app.id, { allowed_tools: allowed }, audience.value));
    toast.ok(allowed === null ? t("The chat may use every tool") : t("The chat may use {n} tools", { n: allowed.length }));
  } catch (exc) {
    toast.error(errorMessage(exc));
  } finally {
    pending.value = "";
  }
}

function toggle(name: string, on: boolean) {
  picked.value = on ? [...new Set([...picked.value, name])] : picked.value.filter((item) => item !== name);
}

function focusApi() {
  if (props.app.connector_type !== "custom_api") { editingEndpoints.value = true; return; }
  document.getElementById(`assistant-api-${managerAudience.value}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function endpointsSaved() {
  emit("saved");
  await load();
}

async function act(key: string, task: () => Promise<unknown>, message: string) {
  if (loading.value) return;
  if (confirming.value !== key) {
    confirming.value = key;
    return;
  }
  confirming.value = "";
  pending.value = key;
  try {
    await task();
    toast.ok(message);
    await load();
  } catch (exc) {
    toast.error(errorMessage(exc));
  } finally {
    pending.value = "";
  }
}
const rotate = () => act("rotate", () => hub.rotateEmbed(props.app.id, audience.value), "New id: update the snippet on your sites");
const revokeUser = (linkId: string) => act(`user:${linkId}`, () => hub.revokeEmbedUser(props.app.id, linkId, "customer"), "Signed out");
const revokeAll = () => act("all", () => hub.revokeEmbedUsers(props.app.id, "customer"), "Everyone was signed out");
</script>

<template>
  <div class="space-y-6">
    <nav class="segmented" role="tablist" :aria-label="$t('Embed')">
      <button v-for="item in embedTabs" :id="`embed-tab-${item.key}`" :key="item.key" type="button"
              role="tab" class="segmented-item" :aria-selected="tab === item.key"
              :aria-controls="`embed-panel-${item.key}`" :disabled="!!pending || loading || apiBusy"
              @click="chooseTab(item.key)">{{ $t(item.label) }}</button>
    </nav>
    <div :id="`embed-panel-${tab}`" role="tabpanel" :aria-labelledby="`embed-tab-${tab}`"
         :aria-busy="loading" class="space-y-6">
    <p class="text-sm text-subtle">{{ tab === "public"
      ? $t("For visitors who have not signed in. Paste its snippet on public pages.")
      : $t("One chat for everyone who signs in, however they sign in. {name} says who is an administrator; they get the Admins settings in this same chat.", { name: app.name }) }}</p>
    <div v-if="tab === 'login'" class="flex flex-wrap items-center gap-3">
      <span class="text-sm font-medium">{{ $t("Settings for") }}</span>
      <nav class="segmented" role="tablist" :aria-label="$t('Settings for')">
        <button v-for="item in profileTabs" :key="item.key" type="button" role="tab" class="segmented-item"
                :aria-selected="audience === item.key" :disabled="!!pending || loading || apiBusy"
                @click="audience = item.key">{{ $t(item.label) }}</button>
      </nav>
    </div>
    <KeepAlive><AssistantApiManager v-if="app.connector_type === 'custom_api'" :key="managerAudience" :app="app" :editable="editable" :audience="managerAudience" @saved="endpointsSaved" @advanced="editingEndpoints = true" @busy="apiBusy = $event" /></KeepAlive>
    <div class="card card-pad flex flex-wrap items-start justify-between gap-4">
      <div>
        <h2 class="section-title">{{ $t("AI model for this Embed") }}</h2>
        <p class="mt-1 max-w-xl text-sm text-subtle">{{ $t("Choose your provider and model in Chat. You can use a custom OpenAI-compatible or Anthropic-compatible server.") }}</p>
      </div>
      <div class="flex flex-wrap gap-2">
        <RouterLink :to="{ path: `/apps/${app.id}`, query: { tab: 'chat' } }" class="btn-secondary">{{ $t("Choose model") }}</RouterLink>
        <RouterLink to="/providers" class="btn-secondary">{{ $t("Manage AI providers") }}</RouterLink>
      </div>
    </div>
    <section class="grid gap-6 lg:grid-cols-3">
      <div class="space-y-6 lg:col-span-2">
        <div v-if="widget && !allDone" class="card card-pad space-y-3">
          <h2 class="section-title">{{ $t("Setup") }}</h2>
          <ol class="space-y-2 text-sm">
            <li v-for="(step, index) in steps" :key="index" class="flex items-start gap-2">
              <span class="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full text-xs"
                    :class="step.done ? 'bg-ok-soft text-ok' : 'bg-muted text-subtle'">
                <AppIcon v-if="step.done" name="check" :size="12" /><template v-else>{{ index + 1 }}</template></span>
              <span :class="step.done ? 'text-subtle line-through' : ''">{{ $t(step.text) }}</span>
              <button v-if="!step.done && step.action === 'endpoints' && editable" type="button" class="btn-ghost btn-sm ml-auto"
                      @click="focusApi">{{ $t("Open API settings") }}</button>
            </li>
          </ol>
        </div>

        <form class="card card-pad space-y-4" @submit.prevent="save">
          <div class="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 class="section-title">{{ $t(isAdmin ? "Settings for administrators" : "Embedded chat") }}</h2>
              <p v-if="isAdmin" class="text-sm text-subtle">{{ $t("Administrators sign in to the Login embed like everyone else. When {name} reports an allowed admin role, they chat with these settings. Actions require explicit confirmation and can be switched off below.", { name: app.name }) }}</p>
              <p v-else-if="audience === 'public'" class="text-sm text-subtle">{{ $t("Visitors chat right away without signing in. The assistant reads only endpoints open to everyone and never changes data.") }}</p>
              <p v-else class="text-sm text-subtle">{{ $t("A chat button other websites can show. Users sign in with their {name} account and the assistant reads only what {name} lets them see. It never changes data.", { name: app.name }) }}</p>
            </div>
            <RouterLink v-if="widget?.enabled" :to="{ path: '/chat-agent', query: { app: app.id, audience: isAdmin ? 'customer' : audience } }" class="btn-secondary btn-sm">
              <AppIcon name="chat" :size="14" /> {{ $t("Try in Chat Agent") }}</RouterLink>
          </div>

          <p v-if="blocking" class="rounded-lg border border-warn/40 bg-warn-soft p-3 text-sm">
            {{ $t("It can be switched on once the first steps of the setup above are done.") }}</p>

          <fieldset :disabled="!editable || !!pending || loading" class="grid gap-4 sm:grid-cols-2">
            <label class="flex items-center gap-3 sm:col-span-2"><ToggleSwitch v-model="form.enabled" :label="isAdmin ? 'Admin settings on' : 'Embedded chat on'" />
              {{ $t(isAdmin ? "Admin settings on" : "Embedded chat on") }}</label>
            <p v-if="isAdmin && !form.enabled" class="hint sm:col-span-2">{{ $t("While off, administrators chat with the Customers settings.") }}</p>
            <label class="sm:col-span-2"><span class="label">{{ $t("Instructions for this assistant") }}</span><textarea v-model="form.instructions" class="input" rows="4" maxlength="4000" /></label>
            <label v-if="audience === 'admin'" class="flex items-center gap-3 sm:col-span-2"><ToggleSwitch v-model="form.allow_actions" label="Enable confirmed data actions" /> {{ $t("Enable confirmed data actions") }} (POST, PUT, PATCH, DELETE)</label>
            <label v-if="!isAdmin"><span class="label">{{ $t("Title") }}</span><input v-model="form.title" class="input" maxlength="80" /></label>
            <label v-if="!isAdmin" class="sm:col-span-2"><span class="label">{{ $t("Websites that may show it") }}</span>
              <textarea v-model="form.origins" class="input font-mono text-xs" rows="3" placeholder="https://www.example.com" />
              <span class="hint">{{ $t("One per line, scheme and host only. Browsers refuse to show the chat on any other site.") }}</span></label>
            <details class="sm:col-span-2 rounded-lg border border-line p-3">
              <summary class="cursor-pointer text-sm font-medium">{{ $t(isAdmin ? "Skills (advanced)" : "Skills, appearance and session (advanced)") }}</summary>
              <div class="mt-4 grid gap-4 sm:grid-cols-2">
                <label class="flex items-center gap-2 sm:col-span-2"><input v-model="form.allSkills" type="checkbox" /> {{ $t("Use every available skill") }}</label>
                <label v-if="!form.allSkills" class="sm:col-span-2"><span class="label">{{ $t("Allowed skills (one key per line)") }}</span><textarea v-model="form.skills" class="input font-mono" rows="3" placeholder="data_overview" /><span class="hint">{{ $t("An empty list turns skills off for this assistant.") }}</span></label>
                <template v-if="!isAdmin">
                <label><span class="label">{{ $t("Colour") }}</span><span class="flex gap-2"><input v-model="form.accent" type="color" class="h-10 w-12 rounded border border-line" :aria-label="$t('Colour picker')" /><input v-model="form.accent" class="input font-mono" maxlength="7" /></span></label>
                <label><span class="label">{{ $t("Button position") }}</span><select v-model="form.position" class="input"><option value="right">{{ $t("Right") }}</option><option value="left">{{ $t("Left") }}</option></select></label>
                <label v-if="audience !== 'public'"><span class="label">{{ $t("Session length (days)") }}</span><input v-model.number="form.session_days" class="input" type="number" min="1" max="90" /></label>
                </template>
              </div>
            </details>
          </fieldset>
          <p v-if="error" role="alert" class="rounded-lg bg-bad-soft px-3 py-2 text-sm text-bad">{{ error }}</p>
          <div v-if="editable" class="flex justify-end border-t border-line pt-4">
            <button class="btn-primary" type="submit" :disabled="!!pending || loading"><span v-if="pending === 'save'" class="spinner" /> {{ $t("Save") }}</button>
          </div>
        </form>

        <details v-if="widget" class="card card-pad space-y-4">
          <summary class="cursor-pointer text-sm font-semibold">{{ $t("Limit this assistant's tools (advanced)") }}</summary>
          <div class="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 class="section-title">{{ $t("Tools this assistant may use") }}</h2>
              <p class="text-sm text-subtle">{{ $t("Each endpoint is a tool. Choose which ones this chat may call; the others stay available to your own AI clients.") }}</p>
            </div>
            <button v-if="editable" type="button" class="btn-secondary btn-sm" @click="editingEndpoints = !editingEndpoints">
              <AppIcon :name="editingEndpoints ? 'x' : 'plus'" :size="14" />
              {{ $t(editingEndpoints ? "Close advanced editor" : "Combined endpoint editor") }}</button>
          </div>

          <fieldset :disabled="!editable || !!pending" class="space-y-3">
            <div class="flex flex-wrap gap-4 text-sm">
              <label class="flex items-center gap-2"><input v-model="toolMode" type="radio" value="all" /> {{ $t("Every tool, also endpoints added later") }}</label>
              <label class="flex items-center gap-2"><input v-model="toolMode" type="radio" value="some" /> {{ $t("Only the ones I pick") }}</label>
            </div>

            <p v-if="!toolRows.length" class="rounded-lg bg-muted p-3 text-sm text-subtle">
              {{ $t("No endpoints yet. Register one, test the connection and activate the app; its tools then appear here.") }}</p>
            <ul v-else class="divide-y divide-line rounded-lg border border-line">
              <li v-for="row in [...appTools, ...builtIn]" :key="row.name" class="flex items-center gap-3 px-3 py-2">
                <input :id="`tool-${row.name}`" type="checkbox" class="h-4 w-4"
                       :checked="toolMode === 'all' || picked.includes(row.name)" :disabled="toolMode === 'all'"
                       @change="toggle(row.name, ($event.target as HTMLInputElement).checked)" />
                <label :for="`tool-${row.name}`" class="min-w-0 flex-1">
                  <span class="block truncate text-sm font-medium">{{ row.title }}</span>
                  <span class="block truncate font-mono text-xs text-subtle">{{ row.name }}</span>
                </label>
                <span v-if="row.kind !== 'app'" class="badge-neutral">{{ $t("Built-in") }}</span>
                <span v-if="!row.enabled" class="badge-neutral" :title="$t('Switched off in the Tools tab for every client')">{{ $t("Off for the app") }}</span>
                <span v-else-if="!row.live" class="badge-neutral" :title="row.note ?? ''">{{ $t("Not live") }}</span>
              </li>
            </ul>
            <p v-if="toolMode === 'some'" class="hint">{{ $t("New endpoints are not added here by themselves; tick them after you register them.") }}</p>
          </fieldset>
          <div v-if="editable" class="flex justify-end border-t border-line pt-4">
            <button type="button" class="btn-primary" :disabled="!!pending || !toolsChanged" @click="saveTools">
              <span v-if="pending === 'tools'" class="spinner" /> {{ $t("Save tool choice") }}</button>
          </div>
        </details>

        <div v-if="widget?.snippet" class="card card-pad space-y-3">
          <h2 class="section-title">{{ $t("Add it to a website") }}</h2>
          <p class="text-sm text-subtle">{{ $t("Paste this before") }} <code class="code">&lt;/body&gt;</code> {{ $t("on a site listed above. Nothing else is needed on that site.") }}</p>
          <CodeBlock :code="widget.snippet" max-height="8rem" />
          <div v-if="editable" class="flex flex-wrap items-center justify-between gap-2 text-xs text-subtle">
            <span>{{ $t("Copied to a site you did not list? Browsers block it there, but you can also change its id.") }}</span>
            <button type="button" class="btn-ghost btn-sm" :disabled="!!pending"
                    @click="rotate">
              {{ $t(confirming === "rotate" ? "Click again: the old snippet stops working" : "Change id") }}</button>
          </div>
        </div>
      </div>

      <aside v-if="editable && audience !== 'public'" class="card card-pad space-y-3 self-start">
        <div class="flex items-center justify-between gap-2">
          <h2 class="section-title">{{ $t("Signed-in users") }}</h2>
          <span class="badge-neutral">{{ users.length }}</span>
        </div>
        <p class="text-xs text-subtle">{{ $t("Their {name} access tokens are stored encrypted; passwords are never kept.", { name: app.name }) }}</p>
        <ul v-if="users.length" class="divide-y divide-line text-sm">
          <li v-for="user in users" :key="user.id" class="flex items-center justify-between gap-2 py-2">
            <div class="min-w-0">
              <p class="flex items-center gap-2 truncate font-medium">{{ user.name || $t("Unnamed user") }}
                <span v-if="user.role === 'admin'" class="badge-neutral">{{ $t("Admin") }}</span></p>
              <p class="text-xs text-subtle" :title="dateTime(user.expires_at)">
                {{ user.last_used_at ? $t("Used {time}", { time: timeAgo(user.last_used_at) }) : $t("Signed in {time}", { time: timeAgo(user.created_at) }) }}</p>
            </div>
            <button type="button" class="btn-ghost btn-sm text-bad" :disabled="!!pending"
                    @click="revokeUser(user.id)">
              {{ $t(confirming === `user:${user.id}` ? "Confirm" : "Sign out") }}</button>
          </li>
        </ul>
        <p v-else class="text-sm text-subtle">{{ $t("Nobody has signed in yet.") }}</p>
        <button v-if="users.length" type="button" class="btn-ghost btn-sm w-full text-bad" :disabled="!!pending"
                @click="revokeAll">
          {{ $t(confirming === "all" ? "Click again to sign everyone out" : "Sign everyone out") }}</button>
      </aside>
    </section>

    <CustomApiPanel v-if="editingEndpoints && editable" :app="app" :editable="editable" advanced-only @saved="endpointsSaved" />
    </div>
  </div>
</template>
