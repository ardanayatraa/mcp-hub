<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRoute } from "vue-router";

import ClientKeysPanel from "@/components/ClientKeysPanel.vue";
import AccessProfilesPanel from "@/components/AccessProfilesPanel.vue";
import LoadingSkeleton from "@/components/LoadingSkeleton.vue";
import ModalDialog from "@/components/ModalDialog.vue";
import PageHeader from "@/components/PageHeader.vue";
import TabBar from "@/components/TabBar.vue";
import { hub, type AdminUserRow, type AppSummary } from "@/services/hub";
import { numberLocale, t } from "@/i18n";
import { useSession } from "@/stores/session";
import { useToast } from "@/stores/toast";
import { errorMessage } from "@/utils/format";
import { EMBED_ONLY } from "@/utils/features";

const route = useRoute();
const session = useSession();
const toast = useToast();
const tab = ref(EMBED_ONLY || (route.query.tab === "team" && session.isHubAdmin) ? "team" : "keys");
const apps = ref<AppSummary[]>([]);
const profilesRevision = ref(0);
const appsLoaded = ref(false);
const appsError = ref("");
const users = ref<AdminUserRow[]>([]);
const usersLoaded = ref(false);
const mailerReady = ref(false);
const busy = ref(false);
const oneTimeLink = ref("");
const oneTimeInviteId = ref("");
const oneTimeExpiry = ref<string | null>(null);

const userForm = ref({ open: false, role: "hub_admin", app_ids: [] as string[], invite_expiry: "1_day" });
const editingUser = ref<AdminUserRow | null>(null);
const renewingUser = ref<AdminUserRow | null>(null);
// A one-use link root hands to an administrator who forgot their password.
const resetLink = ref<{ email: string; url: string; expires: string } | null>(null);

async function createResetLink(user: AdminUserRow) {
  busy.value = true;
  try {
    const result = await hub.passwordResetLink(user.id);
    resetLink.value = { email: user.email ?? "", url: result.reset_url, expires: result.expires_at };
  } catch (exc) {
    toast.error(errorMessage(exc));
  } finally {
    busy.value = false;
  }
}

async function copyResetLink() {
  try {
    await navigator.clipboard.writeText(resetLink.value?.url ?? "");
    toast.ok(t("Reset link copied"));
  } catch {
    toast.error(t("Copy failed. Select and copy the link below."));
  }
}
const renewalExpiry = ref("1_day");

async function load() {
  const [appResult, userResult, systemResult] = await Promise.allSettled([
    hub.apps(), session.isHubAdmin ? hub.users() : Promise.resolve([]),
    session.isHubAdmin ? hub.system() : Promise.resolve(null),
  ]);
  if (appResult.status === "fulfilled") {
    apps.value = appResult.value;
    appsError.value = "";
  } else {
    appsError.value = errorMessage(appResult.reason);
  }
  if (userResult.status === "fulfilled") users.value = userResult.value;
  else toast.error(errorMessage(userResult.reason));
  if (systemResult.status === "fulfilled") mailerReady.value = systemResult.value?.security.email_delivery_ready === true;
  else toast.error(errorMessage(systemResult.reason));
  appsLoaded.value = true;
  usersLoaded.value = true;
}
onMounted(load);

async function resetMfa(user: AdminUserRow) {
  if (!window.confirm(t("Reset two-factor sign-in for {email}? They are signed out and set it up again at their next sign-in.", { email: user.email }))) return;
  busy.value = true;
  try {
    await hub.updateUser(user.id, { reset_mfa: true });
    editingUser.value = null;
    toast.ok(t("Two-factor sign-in reset"));
    await load();
  } catch (exc) {
    toast.error(errorMessage(exc));
  } finally {
    busy.value = false;
  }
}

async function resendInvite() {
  const user = renewingUser.value;
  if (!user) return;
  busy.value = true;
  try {
    const result = await hub.resendInvite(user.id, renewalExpiry.value);
    oneTimeLink.value = result.activation_url;
    oneTimeInviteId.value = user.id;
    oneTimeExpiry.value = result.activation_expires_at;
    renewingUser.value = null;
    toast.ok(t("New activation link ready"));
    await load();
  } catch (exc) {
    toast.error(errorMessage(exc));
  } finally {
    busy.value = false;
  }
}

async function saveUser() {
  busy.value = true;
  const wasEditing = !!editingUser.value;
  try {
    if (editingUser.value) {
      const { id, role, is_active, app_ids } = editingUser.value;
      await hub.updateUser(id, { role, is_active, app_ids: role === "hub_admin" ? [] : app_ids });
      editingUser.value = null;
    } else {
      const form = userForm.value;
      const result = await hub.createUser({ role: form.role, app_ids: form.role === "hub_admin" ? [] : form.app_ids,
        invite_expiry: form.invite_expiry });
      oneTimeLink.value = result.activation_url;
      oneTimeInviteId.value = result.id;
      oneTimeExpiry.value = result.activation_expires_at;
      userForm.value = { open: false, role: "hub_admin", app_ids: [], invite_expiry: "1_day" };
    }
    toast.ok(t(wasEditing ? "Team updated" : "Activation link ready"));
    await load();
  } catch (exc) {
    toast.error(errorMessage(exc));
  } finally {
    busy.value = false;
  }
}

async function copyLink() {
  try {
    await navigator.clipboard.writeText(oneTimeLink.value);
    toast.ok(t("Activation link copied"));
  } catch {
    toast.error(t("Copy failed. Select and copy the link below."));
  }
}

const roles = [
  ["hub_admin", "Hub admin", "All apps and settings. Can add members; only root can change existing access."],
  ["app_admin", "App admin", "Manage assigned apps, tools and keys"],
  ["auditor", "Auditor", "Read-only access to assigned apps"],
] as const;
const appName = (appId: string) => apps.value.find((app) => app.app_id === appId)?.name ?? appId;
const expiryLabel = (iso: string | null) => iso ? t("Expires {time}", { time: new Date(iso).toLocaleString(numberLocale()) }) : t("Never expires");
</script>

<template>
  <PageHeader :title="EMBED_ONLY ? 'Team' : 'Access'" :subtitle="EMBED_ONLY ? 'People who manage this Hub.' : 'Client keys let AI clients call tools for one app. Team members manage the Hub.'">
    <template v-if="tab === 'team'" #actions>
      <button class="btn-primary" type="button" :disabled="!mailerReady" @click="userForm.open = true"><AppIcon name="plus" :size="16" /> {{ $t("Add team member") }}</button>
    </template>
  </PageHeader>
  <TabBar v-if="!EMBED_ONLY && session.isHubAdmin" v-model="tab" :tabs="[{ key: 'keys', label: 'Connect AI' }, { key: 'team', label: 'Team' }]" />

  <div v-if="tab === 'keys'" class="space-y-8">
    <ClientKeysPanel :key="profilesRevision" :apps="apps" :apps-loaded="appsLoaded" :apps-error="appsError" />
    <AccessProfilesPanel v-if="appsLoaded && !appsError" :apps="apps" @changed="profilesRevision++" />
  </div>

  <section v-else>
    <div v-if="oneTimeLink" class="card card-pad mb-4 space-y-2">
      <p class="text-sm font-semibold">{{ $t("Activation link · Invite {id}", { id: oneTimeInviteId.slice(0, 8) }) }}</p>
      <p class="text-xs text-subtle">{{ $t("Share this link privately with the team member. {expiry}. It is shown once and is used once. They verify their email, set a password, then sign in with email and password.", { expiry: expiryLabel(oneTimeExpiry) }) }}</p>
      <input class="input w-full" :value="oneTimeLink" readonly :aria-label="$t('Activation link')" @focus="($event.target as HTMLInputElement).select()" />
      <div class="flex gap-2"><button class="btn-primary btn-sm" type="button" @click="copyLink">{{ $t("Copy link") }}</button><button class="btn-secondary btn-sm" type="button" @click="oneTimeLink = ''">{{ $t("Done") }}</button></div>
    </div>
    <p v-if="!mailerReady" class="mb-4 flex flex-wrap items-center gap-2 rounded-lg bg-muted px-3 py-2 text-xs text-subtle">
      <AppIcon name="info" :size="14" /> {{ $t("Email delivery needs SMTP settings before you can invite a new admin.") }}
      <RouterLink v-if="session.isHubAdmin" to="/settings" class="link">{{ $t("Open settings") }}</RouterLink></p>
    <LoadingSkeleton v-if="!usersLoaded" label="Loading team" />
    <div v-else class="card overflow-x-auto">
      <table class="tbl">
        <thead><tr><th>{{ $t("Email") }}</th><th>{{ $t("Role") }}</th><th>{{ $t("Apps") }}</th><th>MFA</th><th>{{ $t("Status") }}</th><th /></tr></thead>
        <tbody>
          <tr v-for="user in users" :key="user.id">
            <td class="font-medium">{{ user.email || $t("Invite {id} · awaiting email", { id: user.id.slice(0, 8) }) }}<span v-if="user.id === session.user?.id" class="badge-brand ml-2">{{ $t("you") }}</span></td>
            <td class="text-xs">{{ user.is_root ? $t("Root") : $t(roles.find((role) => role[0] === user.role)?.[1] ?? user.role) }}</td>
            <td class="text-xs text-subtle">{{ ["super_admin", "hub_admin"].includes(user.role) ? $t("All apps") : user.app_ids.map(appName).join(", ") || $t("None assigned") }}</td>
            <td><span :class="user.mfa_enabled ? 'badge-ok' : 'badge-neutral'">{{ $t(user.pending_activation ? "Activation code" : user.auth_method === "password" ? "Password" : user.mfa_enabled ? "Authenticator" : "Off") }}</span></td>
            <td><span :class="user.is_active && !user.pending_activation ? 'badge-ok' : 'badge-neutral'">{{ $t(!user.is_active ? "Disabled" : user.pending_activation ? "Pending" : "Active") }}</span><p v-if="user.pending_activation && user.is_active" class="mt-1 text-xs text-subtle">{{ expiryLabel(user.activation_expires_at) }}</p></td>
            <td class="text-right whitespace-nowrap"><button v-if="session.isRoot && user.pending_activation && user.is_active" class="btn-ghost btn-sm" type="button" :disabled="busy || !mailerReady" @click="renewingUser = user">{{ $t("New link") }}</button><button v-if="session.isRoot && !user.is_root && user.is_active && !user.pending_activation" class="btn-ghost btn-sm" type="button" :disabled="busy" @click="createResetLink(user)">{{ $t("Reset password") }}</button><button v-if="session.isRoot && !user.is_root" class="btn-ghost btn-sm" type="button" @click="editingUser = { ...user, app_ids: [...user.app_ids] }">{{ $t("Edit") }}</button></td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>

  <ModalDialog v-if="userForm.open || editingUser" :title="editingUser ? $t('Edit {name}', { name: editingUser.email || $t('invite {id}', { id: editingUser.id.slice(0, 8) }) }) : 'Add team member'" @close="userForm.open = false; editingUser = null">
    <form id="user-form" class="space-y-4" @submit.prevent="saveUser">
      <template v-if="!editingUser">
        <p class="text-sm text-subtle">{{ $t("Choose the member's role and app access. After saving, share the activation link privately. They will verify their email once and set a password for future sign-ins.") }}</p>
        <label class="block"><span class="label">{{ $t("Activation link expires after") }}</span>
          <select v-model="userForm.invite_expiry" class="input"><option value="1_day">{{ $t("1 day") }}</option><option value="1_week">{{ $t("1 week") }}</option><option value="1_month">{{ $t("1 month") }}</option><option value="never">{{ $t("Never") }}</option></select>
        </label>
        <p v-if="userForm.invite_expiry === 'never'" class="text-xs text-subtle">{{ $t("The link stays valid until it is used, the account is disabled, or root replaces it.") }}</p>
      </template>
      <fieldset class="space-y-2">
        <legend class="label">{{ $t("Role") }}</legend>
        <label v-for="[value, label, help] in roles" :key="value" class="flex items-start gap-3 rounded-lg border border-line p-2.5">
          <input v-if="editingUser" v-model="editingUser.role" type="radio" :value="value" class="mt-0.5" />
          <input v-else v-model="userForm.role" type="radio" :value="value" class="mt-0.5" />
          <span><span class="text-sm font-medium">{{ $t(label) }}</span><span class="block text-xs text-subtle">{{ $t(help) }}</span></span>
        </label>
      </fieldset>
      <fieldset v-if="(editingUser ? editingUser.role : userForm.role) !== 'hub_admin'" class="space-y-1.5">
        <legend class="label">{{ $t("Apps") }}</legend>
        <label v-for="app in apps" :key="app.app_id" class="flex items-center gap-2 text-sm">
          <input v-if="editingUser" v-model="editingUser.app_ids" type="checkbox" :value="app.app_id" />
          <input v-else v-model="userForm.app_ids" type="checkbox" :value="app.app_id" />
          {{ app.name }} <span class="text-xs text-subtle">{{ app.environment }}</span>
        </label>
      </fieldset>
      <label v-if="editingUser" class="flex items-center gap-2 text-sm"><input v-model="editingUser.is_active" type="checkbox" /> {{ $t("Account active") }}</label>
      <div v-if="editingUser && editingUser.auth_method === 'totp' && editingUser.id !== session.user?.id" class="flex items-center justify-between gap-3 rounded-lg border border-line p-2.5">
        <span class="text-sm">{{ $t("Two-factor sign-in") }}<span class="block text-xs text-subtle">{{ $t(editingUser.mfa_enabled
          ? "Set up. Reset it when they lose their authenticator."
          : "Not set up yet. Resetting gives them a new window to set it up.") }}</span></span>
        <button class="btn-secondary btn-sm" type="button" :disabled="busy" @click="resetMfa(editingUser)">{{ $t("Reset") }}</button>
      </div>
    </form>
    <template #footer>
      <button class="btn-secondary" type="button" @click="userForm.open = false; editingUser = null">{{ $t("Cancel") }}</button>
      <button class="btn-primary" type="submit" form="user-form" :disabled="busy">{{ $t("Save") }}</button>
    </template>
  </ModalDialog>

  <ModalDialog v-if="resetLink" title="Password reset link" @close="resetLink = null">
    <div class="space-y-3 text-sm">
      <p class="text-subtle">{{ $t("Send this link to {email}. It works once, until {time}, and signs them out everywhere. Earlier reset links for this account stop working.", { email: resetLink.email, time: new Date(resetLink.expires).toLocaleString(numberLocale()) }) }}</p>
      <input class="input w-full font-mono text-xs" :value="resetLink.url" readonly :aria-label="$t('Reset link')" @focus="($event.target as HTMLInputElement).select()" />
    </div>
    <template #footer>
      <button class="btn-secondary" type="button" @click="resetLink = null">{{ $t("Done") }}</button>
      <button class="btn-primary" type="button" @click="copyResetLink">{{ $t("Copy link") }}</button>
    </template>
  </ModalDialog>

  <ModalDialog v-if="renewingUser" title="Create a new activation link" @close="renewingUser = null">
    <p class="mb-3 text-sm text-subtle">{{ $t("The current link will stop working when you create a new one.") }}</p>
    <label class="block"><span class="label">{{ $t("New link expires after") }}</span>
      <select v-model="renewalExpiry" class="input"><option value="1_day">{{ $t("1 day") }}</option><option value="1_week">{{ $t("1 week") }}</option><option value="1_month">{{ $t("1 month") }}</option><option value="never">{{ $t("Never") }}</option></select>
    </label>
    <template #footer>
      <button class="btn-secondary" type="button" @click="renewingUser = null">{{ $t("Cancel") }}</button>
      <button class="btn-primary" type="button" :disabled="busy" @click="resendInvite">{{ $t("Create link") }}</button>
    </template>
  </ModalDialog>
</template>
