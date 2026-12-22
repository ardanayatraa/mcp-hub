<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";

import CopyButton from "@/components/CopyButton.vue";
import EmbedPreview from "@/components/EmbedPreview.vue";
import CustomApiPanel from "@/components/CustomApiPanel.vue";
import AssistantApiManager from "@/components/AssistantApiManager.vue";
import ToggleSwitch from "@/components/ToggleSwitch.vue";
import { hub, type AppDetail, type EmbedAudience, type EmbedUser, type EmbedWidget, type ToolSwitchRow } from "@/services/hub";
import type { AssistantAudience } from "@/utils/assistantApi";
import { locale, t } from "@/i18n";
import { useToast } from "@/stores/toast";
import { dateTime, errorMessage, timeAgo } from "@/utils/format";
import { fromSpec } from "@/utils/customApiSpec";

const props = defineProps<{ app: AppDetail; editable: boolean }>();
const emit = defineEmits<{ (event: "saved"): void }>();
const toast = useToast();
const route = useRoute();
// Two embeds per app: one for visitors, one for everyone who signs in. Administrators sign in to the same Login
// embed and get the admin settings when the app reports their role.
const sections = [
  { key: "public", icon: "globe", label: "Public", hint: "Visitors, no sign-in" },
  { key: "customer", icon: "lock", label: "Login", hint: "Everyone who signs in" },
  { key: "admin", icon: "shield", label: "Admin settings", hint: "Inside the Login chat", indent: true },
] as const;
const swatches = ["#2563eb", "#7c3aed", "#db2777", "#ea580c", "#16a34a", "#0f172a"];

const initial = route.query.audience;
const audience = ref<EmbedAudience>(initial === "public" || initial === "admin" ? initial : "customer");
const isAdmin = computed(() => audience.value === "admin");
// Endpoints for visitors are managed with the customer ones (marked "Everyone").
const managerAudience = computed<AssistantAudience>(() => (audience.value === "admin" ? "admin" : "customer"));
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
// The welcome message and starting prompts are set once for the app, in Chat; the preview shows them.
const chat = ref<{ welcome: string; suggestions: string[] }>({ welcome: "", suggestions: [] });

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
    const [members, chatSettings] = await Promise.all([
      props.editable && target !== "public" ? hub.embedUsers(props.app.id, "customer") : Promise.resolve([] as EmbedUser[]),
      hub.chat(props.app.id).catch(() => null),
    ]);
    if (target !== audience.value) return;
    chat.value = { welcome: chatSettings?.welcome_message || "", suggestions: chatSettings?.suggestions || [] };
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
      : "Let visitors in: make the API public or mark endpoints as \"Everyone\".",
    customer: "Choose how users sign in, in the API settings below.",
    admin: "Fill in the admin identity endpoint and allowed roles below.",
  }[audience.value];
  return [
    { done: appTools.value.length > 0, text: "Add at least one endpoint.", action: "endpoints" },
    { done: !!(value.ready.access_configured ?? value.ready.user_sign_in), text: access, action: "endpoints" },
    { done: value.ready.app_active, text: "Test and activate the app (buttons at the top).", action: "" },
    { done: value.ready.chat_enabled, text: "Turn the chat on in the Chat tab.", action: "chat" },
    ...(isAdmin.value ? [] : [{ done: value.allowed_origins.length > 0, text: "List the websites that may show it.", action: "" }]),
    { done: value.enabled, text: isAdmin.value ? "Switch the admin settings on and save." : "Switch the embedded chat on and save.", action: "" },
  ];
});
const allDone = computed(() => steps.value.every((step) => step.done));
const nextIndex = computed(() => steps.value.findIndex((step) => !step.done));
const doneCount = computed(() => steps.value.filter((step) => step.done).length);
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

// The on switch takes effect at once; the other settings wait for Save.
async function switchOn(on: boolean) {
  if (loading.value || !widget.value) return;
  pending.value = "enabled";
  try {
    const saved = await hub.updateEmbed(props.app.id, { enabled: on }, audience.value);
    widget.value = saved;
    form.value.enabled = saved.enabled;
    toast.ok(on ? (isAdmin.value ? "Admin settings on" : "Embedded chat on") : (isAdmin.value ? "Admin settings off" : "Embedded chat off"));
  } catch (exc) {
    form.value.enabled = !on;
    toast.error(errorMessage(exc));
  } finally {
    pending.value = "";
  }
}

const dirty = computed(() => {
  const value = widget.value;
  if (!value) return false;
  const { enabled: _enabled, ...now } = form.value;
  const saved = { title: value.title, accent: value.accent, position: value.position, session_days: value.session_days,
                  origins: value.allowed_origins.join("\n"), instructions: value.instructions, allow_actions: value.allow_actions,
                  skills: (value.allowed_skills ?? []).join("\n"), allSkills: value.allowed_skills === null };
  return JSON.stringify(now) !== JSON.stringify(saved);
});

// What the live preview shows, in the dashboard's language.
const preview = computed(() => {
  const id = locale.value === "id";
  const subtitle = audience.value === "public" ? (id ? "Chat publik" : "Public chat")
    : isAdmin.value ? (id ? "Masuk sebagai Admin" : "Signed in as Admin") : (id ? "Masuk sebagai Andi" : "Signed in as Andi");
  return {
    subtitle,
    welcome: chat.value.welcome || (id ? "Halo! Ada yang bisa aku bantu?" : "Hi! How can I help?"),
    placeholder: id ? "Ketik pesan…" : "Type a message…",
    sample: isAdmin.value
      ? { question: id ? "Stok apa yang hampir habis?" : "Which items are low on stock?", step: id ? "Dibaca: Produk" : "Read: Products",
          answer: id ? "Ada 2 produk yang stoknya tinggal sedikit: Kaos Hitam (3) dan Hoodie Abu (2). Mau aku tambah stoknya?" : "Two items are running low: Black Tee (3) and Grey Hoodie (2). Want me to restock them?" }
      : audience.value === "public"
        ? { question: id ? "Ada kaos warna apa saja?" : "What colours do the tees come in?", step: id ? "Dibaca: Produk" : "Read: Products",
            answer: id ? "Kaos kami tersedia dalam hitam, putih, dan navy, mulai dari Rp89.000." : "Our tees come in black, white and navy, from $9." }
        : { question: id ? "Pesanan saya sudah sampai mana?" : "Where is my order?", step: id ? "Dibaca: Pesanan" : "Read: Orders",
            answer: id ? "Pesanan INV-1024 sedang dikirim dan diperkirakan tiba besok." : "Order INV-1024 is on its way and should arrive tomorrow." },
  };
});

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
  <div class="space-y-6" :aria-busy="loading">
    <section v-if="widget && !allDone && nextIndex >= 0" class="card p-4 sm:p-5" :aria-label="$t('Setup')">
      <div class="flex flex-wrap items-center gap-3">
        <span class="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-brand text-sm font-semibold text-brand-ink">{{ nextIndex + 1 }}</span>
        <div class="min-w-0 flex-1">
          <p class="text-xs text-subtle">{{ $t("Setup · step {n} of {total}", { n: nextIndex + 1, total: steps.length }) }}</p>
          <p class="text-sm font-medium">{{ $t(steps[nextIndex].text) }}</p>
        </div>
        <button v-if="steps[nextIndex].action === 'endpoints' && editable" type="button" class="btn-secondary btn-sm" @click="focusApi">
          {{ $t("Open API settings") }}</button>
        <RouterLink v-else-if="steps[nextIndex].action === 'chat'" :to="{ path: `/apps/${app.id}`, query: { tab: 'chat' } }" class="btn-secondary btn-sm">
          {{ $t("Open Chat") }}</RouterLink>
      </div>
      <div class="mt-4 flex gap-1" role="progressbar" :aria-valuenow="doneCount" aria-valuemin="0" :aria-valuemax="steps.length"
           :aria-label="$t('Setup progress')">
        <span v-for="(step, index) in steps" :key="index" class="h-1.5 flex-1 rounded-full"
              :class="step.done ? 'bg-ok' : index === nextIndex ? 'bg-ink/70' : 'bg-muted'" />
      </div>
      <details class="group mt-3">
        <summary class="inline-flex cursor-pointer list-none items-center gap-1 text-xs text-subtle hover:text-ink">
          <AppIcon name="chevron-right" :size="14" class="transition-transform group-open:rotate-90" /> {{ $t("All steps") }}</summary>
        <ol class="mt-2 space-y-1.5 pl-5 text-sm">
          <li v-for="(step, index) in steps" :key="index" class="flex items-start gap-2">
            <span class="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full text-xs"
                  :class="step.done ? 'bg-ok-soft text-ok' : 'bg-muted text-subtle'">
              <AppIcon v-if="step.done" name="check" :size="12" /><template v-else>{{ index + 1 }}</template></span>
            <span :class="step.done ? 'text-subtle line-through' : ''">{{ $t(step.text) }}</span>
          </li>
        </ol>
      </details>
    </section>

    <!-- Share: which embed on the left, its script and a live preview in the middle, its settings on the right. -->
    <section class="card overflow-hidden">
      <header class="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
        <div>
          <h2 class="text-base font-semibold tracking-tight">{{ $t("Share your chat") }}</h2>
          <p class="text-sm text-subtle">{{ $t("Public for visitors, Login for signed-in users.") }}</p>
        </div>
        <RouterLink v-if="widget?.enabled" :to="{ path: '/chat-agent', query: { app: app.id, audience: isAdmin ? 'customer' : audience } }" class="btn-secondary btn-sm">
          <AppIcon name="chat" :size="14" /> {{ $t("Try in Chat Agent") }}</RouterLink>
      </header>

      <div class="grid xl:grid-cols-[13rem_minmax(0,1fr)_22rem]">
        <nav class="border-b border-line p-3 xl:border-b-0 xl:border-r" :aria-label="$t('Embed')">
          <div class="flex gap-1 overflow-x-auto xl:sticky xl:top-20 xl:flex-col">
          <button v-for="item in sections" :key="item.key" type="button" :aria-current="audience === item.key ? 'page' : undefined"
                  :disabled="!!pending || loading || apiBusy"
                  class="flex shrink-0 items-start gap-2.5 rounded-lg px-3 py-2 text-left text-sm transition"
                  :class="[audience === item.key ? 'bg-muted font-medium text-ink' : 'text-subtle hover:bg-muted/60 hover:text-ink', 'indent' in item ? 'xl:ml-4' : '']"
                  @click="audience = item.key">
            <AppIcon :name="item.icon" :size="16" class="mt-0.5 shrink-0" />
            <span class="min-w-0"><span class="block">{{ $t(item.label) }}</span>
              <span class="hidden text-xs font-normal text-subtle xl:block">{{ $t(item.hint) }}</span></span>
          </button>
          </div>
        </nav>

        <div class="flex min-w-0 flex-col border-b border-line xl:border-b-0 xl:border-r">
          <div class="space-y-4 border-b border-line p-5">
            <div class="flex items-start justify-between gap-4">
              <div>
                <p class="text-sm font-medium">{{ $t(isAdmin ? "Admin settings on" : audience === "public" ? "Publicly available" : "Embedded chat on") }}</p>
                <p class="text-xs text-subtle">{{ isAdmin
                  ? $t("Admins get their own instructions and actions inside the Login chat.")
                  : audience === "public" ? $t("Anyone on your listed sites can chat. It reads public data only.")
                  : $t("Users sign in with their {name} account and see only their own data.", { name: app.name }) }}</p>
              </div>
              <ToggleSwitch v-model="form.enabled" :disabled="!editable || !!pending || loading || (!form.enabled && blocking)"
                            :label="isAdmin ? 'Admin settings on' : 'Embedded chat on'" @update:model-value="switchOn" />
            </div>
            <p v-if="blocking && !form.enabled" class="rounded-lg border border-warn/40 bg-warn-soft px-3 py-2 text-xs">
              {{ $t("Finish the setup steps above first.") }}</p>
            <div v-if="widget?.snippet">
              <p class="mb-1.5 text-sm font-medium">{{ $t("Chat bubble script") }}</p>
              <div class="flex items-center gap-2 rounded-lg border border-line bg-muted/40 py-1.5 pl-3 pr-1.5">
                <code class="min-w-0 flex-1 truncate font-mono text-xs text-subtle" :title="widget.snippet">{{ widget.snippet }}</code>
                <CopyButton :text="widget.snippet" />
              </div>
              <p class="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-xs text-subtle">
                <span>{{ $t("Paste it before </body> on your site.") }}{{ audience === "customer" ? " " + $t("Add data-token to skip the sign-in form.") : "" }}</span>
                <button v-if="editable" type="button" class="btn-ghost btn-sm" :disabled="!!pending" @click="rotate">
                  {{ $t(confirming === "rotate" ? "Click again: the old snippet stops working" : "Change id") }}</button>
              </p>
            </div>
            <p v-else-if="isAdmin" class="flex items-center gap-2 rounded-lg bg-muted/60 px-3 py-2 text-xs text-subtle">
              <AppIcon name="info" :size="14" /> {{ $t("No script of its own: administrators use the Login chat's script.") }}</p>
          </div>
          <div class="relative grid flex-1 place-items-center bg-muted/50 px-6 py-8 [background-image:radial-gradient(rgb(148_163_184/.25)_1px,transparent_1px)] [background-size:16px_16px]">
            <span class="absolute left-4 top-3 text-xs font-medium uppercase tracking-wide text-subtle">{{ $t("Live preview") }}</span>
            <EmbedPreview :title="form.title || app.name" :accent="form.accent" :position="form.position" :subtitle="preview.subtitle"
                          :welcome="preview.welcome" :suggestions="chat.suggestions" :placeholder="preview.placeholder" :sample="preview.sample" />
          </div>
        </div>

        <form class="flex min-w-0 flex-col" @submit.prevent="save">
          <fieldset :disabled="!editable || !!pending || loading" class="flex-1 divide-y divide-line">
            <template v-if="!isAdmin">
              <label class="block space-y-2 p-5">
                <span class="block text-sm font-medium">{{ $t("Title") }}</span>
                <input v-model="form.title" class="input" maxlength="80" />
              </label>
              <div class="space-y-2 p-5">
                <p class="text-sm font-medium">{{ $t("Colour") }}</p>
                <div class="flex flex-wrap items-center gap-2">
                  <button v-for="swatch in swatches" :key="swatch" type="button" class="h-7 w-7 rounded-full border border-ink/20 ring-offset-2 ring-offset-surface transition"
                          :class="form.accent.toLowerCase() === swatch ? 'ring-2 ring-ink' : 'hover:scale-110'" :style="{ background: swatch }"
                          :aria-label="swatch" :aria-pressed="form.accent.toLowerCase() === swatch" @click="form.accent = swatch" />
                  <label class="relative h-7 w-7 cursor-pointer overflow-hidden rounded-full border border-dashed border-line" :title="$t('Colour picker')">
                    <input v-model="form.accent" type="color" class="absolute inset-0 h-full w-full cursor-pointer opacity-0" :aria-label="$t('Colour picker')" />
                    <AppIcon name="plus" :size="14" class="m-auto mt-1.5 text-subtle" /></label>
                  <input v-model="form.accent" class="input h-8 w-24 font-mono text-xs" maxlength="7" :aria-label="$t('Colour')" />
                </div>
              </div>
              <div class="space-y-2 p-5">
                <p class="text-sm font-medium">{{ $t("Button position") }}</p>
                <div class="segmented" role="group" :aria-label="$t('Button position')">
                  <button v-for="side in (['left', 'right'] as const)" :key="side" type="button" class="segmented-item" :aria-pressed="form.position === side"
                          @click="form.position = side">{{ $t(side === "left" ? "Left" : "Right") }}</button>
                </div>
              </div>
              <div class="space-y-1.5 p-5">
                <div class="flex items-center justify-between gap-2">
                  <p class="text-sm font-medium">{{ $t("Welcome and starting prompts") }}</p>
                  <RouterLink :to="{ path: `/apps/${app.id}`, query: { tab: 'chat' } }" class="text-xs font-medium text-brand hover:underline">{{ $t("Edit in Chat") }}</RouterLink>
                </div>
                <p class="text-xs text-subtle">{{ chat.suggestions.length ? $t("{n} starting prompts", { n: chat.suggestions.length }) : $t("No starting prompts yet.") }}
                  · {{ $t("Shared by every chat of this app.") }}</p>
              </div>
              <label class="block space-y-2 p-5">
                <span class="block text-sm font-medium">{{ $t("Websites that may show it") }}</span>
                <span class="block text-xs text-subtle">{{ $t("One per line. Other sites cannot show the chat.") }}</span>
                <textarea v-model="form.origins" class="input font-mono text-xs" rows="3" placeholder="https://www.example.com" />
              </label>
              <label v-if="audience !== 'public'" class="flex items-center justify-between gap-4 p-5">
                <span><span class="block text-sm font-medium">{{ $t("Session length (days)") }}</span>
                  <span class="block text-xs text-subtle">{{ $t("How long a sign-in lasts.") }}</span></span>
                <input v-model.number="form.session_days" class="input w-20" type="number" min="1" max="90" />
              </label>
            </template>
            <label class="block space-y-2 p-5">
              <span class="block text-sm font-medium">{{ $t("Instructions for this assistant") }}</span>
              <span class="block text-xs text-subtle">{{ $t(isAdmin ? "Only for administrators, on top of the app's instructions in Chat." : "On top of the app's instructions in Chat.") }}</span>
              <textarea v-model="form.instructions" class="input" rows="4" maxlength="4000" />
            </label>
            <div class="space-y-3 p-5">
              <label class="flex items-center justify-between gap-4">
                <span><span class="block text-sm font-medium">{{ $t("Use every available skill") }}</span>
                  <span class="block text-xs text-subtle">{{ $t("Turn off to choose which skills this chat offers.") }}</span></span>
                <ToggleSwitch v-model="form.allSkills" label="Use every available skill" />
              </label>
              <label v-if="!form.allSkills" class="block"><span class="label">{{ $t("Allowed skills (one key per line)") }}</span>
                <textarea v-model="form.skills" class="input font-mono" rows="3" placeholder="data_overview" />
                <span class="hint">{{ $t("An empty list turns skills off for this assistant.") }}</span></label>
            </div>
            <label v-if="isAdmin" class="flex items-center justify-between gap-4 p-5">
              <span><span class="block text-sm font-medium">{{ $t("Enable confirmed data actions") }}</span>
                <span class="block text-xs text-subtle">POST, PUT, PATCH, DELETE · {{ $t("Each one asks the administrator to confirm.") }}</span></span>
              <ToggleSwitch v-model="form.allow_actions" label="Enable confirmed data actions" />
            </label>
          </fieldset>
          <p v-if="error" role="alert" class="mx-5 mb-3 rounded-lg bg-bad-soft px-3 py-2 text-sm text-bad">{{ error }}</p>
          <div v-if="editable" class="sticky bottom-0 flex items-center justify-between gap-3 border-t border-line bg-surface px-5 py-3">
            <span class="text-xs text-subtle">{{ dirty ? $t("Unsaved changes") : $t("All changes saved") }}</span>
            <button class="btn-primary" type="submit" :disabled="!!pending || loading || !dirty"><span v-if="pending === 'save'" class="spinner" /> {{ $t("Save") }}</button>
          </div>
        </form>
      </div>
    </section>

    <KeepAlive><AssistantApiManager v-if="app.connector_type === 'custom_api'" :key="managerAudience" :app="app" :editable="editable" :audience="managerAudience" @saved="endpointsSaved" @advanced="editingEndpoints = true" @busy="apiBusy = $event" /></KeepAlive>

    <section class="grid gap-6 lg:grid-cols-3">
      <div class="space-y-6 lg:col-span-2">
        <div class="card card-pad flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 class="section-title">{{ $t("AI model for this Embed") }}</h2>
            <p class="mt-1 max-w-xl text-sm text-subtle">{{ $t("Set in the Chat tab.") }}</p>
          </div>
          <div class="flex flex-wrap gap-2">
            <RouterLink :to="{ path: `/apps/${app.id}`, query: { tab: 'chat' } }" class="btn-secondary">{{ $t("Choose model") }}</RouterLink>
            <RouterLink to="/providers" class="btn-secondary">{{ $t("Manage AI providers") }}</RouterLink>
          </div>
        </div>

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
      </div>

      <aside v-if="editable && audience !== 'public'" class="card card-pad space-y-3 self-start">
        <div class="flex items-center justify-between gap-2">
          <h2 class="section-title">{{ $t("Signed-in users") }}</h2>
          <span class="badge-neutral">{{ users.length }}</span>
        </div>
        <p class="text-xs text-subtle">{{ $t("Tokens are stored encrypted; passwords never.") }}</p>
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
</template>
