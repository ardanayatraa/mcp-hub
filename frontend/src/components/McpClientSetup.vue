<script setup lang="ts">
import { computed } from "vue";

import claudeLogo from "@/assets/clients/claude.svg";
import cursorLightLogo from "@/assets/clients/cursor-light.svg";
import cursorDarkLogo from "@/assets/clients/cursor-dark.svg";
import vscodeLogo from "@/assets/clients/vscode.svg";
import CodeBlock from "@/components/CodeBlock.vue";
import type { AppSummary } from "@/services/hub";
import { MCP_CLIENTS, mcpClientConfig, mcpSetupNames, type McpClient } from "@/utils/mcpSetup";

const props = withDefaults(defineProps<{ url: string; app?: AppSummary; token?: string; canCreate?: boolean }>(), { canCreate: false });
const client = defineModel<McpClient>({ default: "claude" });
const emit = defineEmits<{ createKey: [] }>();
const logos: Record<McpClient, string> = { claude: claudeLogo, "claude-code": claudeLogo, cursor: cursorLightLogo, vscode: vscodeLogo };
const selected = computed(() => MCP_CLIENTS.find((item) => item.id === client.value)!);
const names = computed(() => mcpSetupNames(props.app?.app_key, props.app?.environment));
const config = computed(() => client.value === "claude" ? "" : mcpClientConfig(client.value, props.url, props.app?.app_key, props.app?.environment));
const requiresUser = computed(() => props.app?.connector_type === "custom_api" && !!props.app.custom_spec?.user_auth);
const header = computed(() => `Bearer ${props.token || "<your MCP Hub client key>"}`);
const testPrompt = computed(() => `Use ${names.value.server} to list the data sources available to this app. Do not change any data.`);
const file = computed(() => client.value === "cursor" ? ".cursor/mcp.json" : client.value === "vscode" ? "~/.copilot/mcp-config.json" : ".mcp.json");
</script>

<template>
  <div class="card card-pad space-y-5">
    <div>
      <h2 class="section-title">Connect AI</h2>
      <p class="mt-1 text-sm text-subtle">Use {{ app?.name ?? "your app" }}'s tools in your AI assistant. Choose a client for its setup instructions.</p>
    </div>

    <div v-if="app?.connector_type === 'custom_api'" class="rounded-lg border border-line bg-muted/40 p-3">
      <p class="text-sm font-medium">Custom AI model for Embed</p>
      <p class="mt-1 text-sm text-subtle">To run your embedded chat with your own OpenAI-compatible or Anthropic-compatible server, choose its provider and model in Chat.</p>
      <RouterLink :to="{ path: `/apps/${app.id}`, query: { tab: 'chat' } }" class="btn-secondary mt-3">Set up a custom model <AppIcon name="chevron-right" :size="16" /></RouterLink>
    </div>

    <div class="grid grid-cols-2 gap-2 lg:grid-cols-4" role="group" aria-label="Choose your AI client">
      <button v-for="item in MCP_CLIENTS" :key="item.id" type="button" :aria-pressed="client === item.id"
              class="cursor-pointer rounded-lg border p-3 text-left transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand"
              :class="client === item.id ? 'border-brand bg-brand-soft' : 'border-line hover:bg-muted'" @click="client = item.id">
        <span class="mb-3 flex items-center justify-between gap-2" aria-hidden="true">
          <span class="block h-8 w-8 shrink-0">
            <img :src="logos[item.id]" alt="" width="32" height="32" class="h-8 w-8 object-contain" :class="{ 'cursor-logo-light': item.id === 'cursor' }" />
            <img v-if="item.id === 'cursor'" :src="cursorDarkLogo" alt="" width="32" height="32" class="cursor-logo-dark h-8 w-8 object-contain" />
          </span>
          <AppIcon v-if="client === item.id" name="check" :size="18" class="text-brand" />
        </span>
        <span class="block text-sm font-medium">Setup for {{ item.name }}</span>
        <span class="mt-1 block text-xs text-subtle">{{ item.detail }}</span>
      </button>
    </div>

    <div v-if="requiresUser" class="rounded-lg border border-warn/40 bg-warn-soft p-3 text-sm" role="note">
      <p class="font-medium">This app requires each user to sign in.</p>
      <p class="mt-1">A client key connects the AI to the Hub, but does not carry a store owner's sign-in. This app's API tools cannot run through these client-key setups yet.</p>
      <RouterLink :to="{ path: `/apps/${app!.id}`, query: { tab: 'embed' } }" class="btn-secondary mt-3">Use Embed for signed-in users <AppIcon name="chevron-right" :size="16" /></RouterLink>
    </div>
    <p v-else-if="app && app.status !== 'active'" class="rounded-lg border border-warn/40 bg-warn-soft p-3 text-sm">Activate this app before using its tools from an AI client.</p>
    <p v-if="client === 'claude'" class="rounded-lg border border-line bg-muted p-3 text-sm">Claude's Request headers feature is in beta and available only to some accounts. Check for it in the custom connector dialog first. If it is missing, choose Claude Code above. The Hub currently uses client keys, so Claude's OAuth sign-in options will not connect it.</p>

    <div class="space-y-2">
      <h3 class="text-sm font-medium">1. {{ token ? 'Use your new client key' : 'Get a client key' }}</h3>
      <p class="text-sm text-subtle">{{ token ? 'Copy the key above for the selected client.' : 'Use a key you saved earlier, or create one below. Existing keys cannot be shown again.' }} Use a Hub client key here; the API key you entered when adding the app is a different credential.</p>
      <button v-if="!token && canCreate" type="button" class="btn-primary" @click="emit('createKey')">
        <AppIcon name="key" :size="16" /> Create key for {{ selected.name }}
      </button>
    </div>

    <div v-if="client === 'claude'" class="space-y-3">
      <h3 class="text-sm font-medium">2. Add a custom connector in Claude</h3>
      <p class="text-sm text-subtle">Open Customize → Connectors → Add custom connector in Claude web or Desktop. For a team, an owner adds it in Organization settings → Connectors.</p>
      <dl class="space-y-3 text-sm">
        <div><dt class="label">Name</dt><dd class="code">{{ names.server }}</dd></div>
        <div><dt class="label">MCP server URL</dt><dd class="flex min-w-0 items-center gap-2"><code class="code min-w-0 flex-1 break-all py-2">{{ url }}</code><CopyButton :text="url" /></dd></div>
        <div><dt class="label">Authentication</dt><dd>No sign-in</dd><dd class="hint">The request header below supplies your client key.</dd></div>
        <div><dt class="label">Request header name</dt><dd class="code">Authorization</dd></div>
        <div><dt class="label">Request header value</dt><dd><CodeBlock :code="header" max-height="6rem" /></dd><dd v-if="!token" class="hint">Replace the placeholder with your client key. Keep the Bearer prefix and its space.</dd></div>
      </dl>
      <p class="text-sm text-subtle">Mark the header Required, save the connector, then enable it in your chat.</p>
      <p class="text-xs text-subtle">On a shared Claude connector, everyone with access uses the same key. Choose an access profile and tool limits for that audience.</p>
    </div>

    <div v-else class="space-y-3">
      <h3 class="text-sm font-medium">2. Set your client key on your computer</h3>
      <p class="text-sm text-subtle">Set this environment variable to your Hub client key on the computer running {{ selected.name }}. Fully quit and reopen the client afterwards.</p>
      <div class="flex items-center gap-2"><code class="code min-w-0 flex-1 break-all py-2">{{ names.variable }}</code><CopyButton :text="names.variable" /></div>
      <details class="text-sm text-subtle">
        <summary class="cursor-pointer font-medium text-ink">How to set it on Windows</summary>
        <p class="mt-2">Search Start for “Edit environment variables for your account”. Under User variables, choose New. Use the name above and paste your client key as its value. Save, then restart {{ selected.name }}.</p>
      </details>
      <p class="text-xs text-subtle">On macOS or Linux, set it in the environment used to launch the client. For a remote session, set it on the remote host.</p>

      <h3 class="pt-2 text-sm font-medium">3. Add the configuration</h3>
      <p v-if="client === 'claude-code'" class="text-sm text-subtle">Create or open <code class="code">{{ file }}</code> in your project root. Open Claude Code in that project, approve the server, then check it with <code class="code">/mcp</code>.</p>
      <p v-else-if="client === 'cursor'" class="text-sm text-subtle">Create or open <code class="code">{{ file }}</code> in your project. Open Cursor's MCP settings and enable this server.</p>
      <p v-else class="text-sm text-subtle">Select GitHub Copilot in VS Code. Open <code class="code">{{ file }}</code> in your home directory and add this server. This is the Copilot Global configuration; if COPILOT_HOME is set, use its mcp-config.json instead.</p>
      <CodeBlock :code="config" max-height="20rem" />
      <p class="text-xs text-subtle">If the file already has servers, merge this entry into mcpServers. The template reads your key from the environment so the key stays out of the JSON file.</p>
    </div>

    <div class="space-y-2 border-t border-line pt-4">
      <h3 class="text-sm font-medium">{{ client === 'claude' ? '3' : '4' }}. Check the connection</h3>
      <p class="text-sm text-subtle">Enable the server's tools in your chat and try this request. Check that the response includes a tool call from this Hub.</p>
      <CodeBlock :code="testPrompt" max-height="8rem" />
      <p class="text-xs text-subtle">No tools? Check that the app is active, its tools are published, and the key's access profile allows them. If authentication fails, check that the key has not expired or been revoked.</p>
      <a :href="selected.docs" target="_blank" rel="noopener noreferrer" class="inline-block text-sm text-brand underline">{{ selected.name }} setup documentation <span aria-hidden="true">↗</span></a>
    </div>
  </div>
</template>

<style scoped>
.cursor-logo-dark { display: none; }
:global(:root[data-theme="dark"] .cursor-logo-light) { display: none; }
:global(:root[data-theme="dark"] .cursor-logo-dark) { display: block; }
@media (prefers-color-scheme: dark) {
  :global(:root:not([data-theme="light"]) .cursor-logo-light) { display: none; }
  :global(:root:not([data-theme="light"]) .cursor-logo-dark) { display: block; }
}
</style>
