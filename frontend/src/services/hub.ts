// Typed client for the admin API. Every call goes through api() for CSRF and error handling.
import { api } from "@/services/api";

export type JsonSchema = {
  type?: string | string[];
  properties?: Record<string, JsonSchema>;
  required?: string[];
  items?: JsonSchema;
  enum?: string[];
  minimum?: number;
  maximum?: number;
  minLength?: number;
  maxLength?: number;
  maxItems?: number;
  description?: string;
  title?: string;
  additionalProperties?: boolean;
};

export interface Health { status: string; latency_ms: number | null; error_category: string | null; checked_at?: string; created_at?: string; hint?: string | null }

export interface AppSummary {
  id: string;
  app_id: string;
  app_key: string;
  name: string;
  environment: string;
  base_url: string;
  manifest_path: string;
  health_path: string;
  auth_type: string;
  connector_type: "http_contract" | "data_push" | "source_managed" | "custom_api";
  /** The endpoint list of a custom API connection; null for every other type. */
  custom_spec?: Record<string, unknown> | null;
  source_sync_error?: { code: string; message: string };
  status: "draft" | "active" | "paused" | "archived";
  tls_verify: boolean;
  timeout_ms: number;
  secret_configured: boolean;
  secret_updated_at: string | null;
  failure_count: number;
  circuit_open: boolean;
  health: Health | null;
  contract: { version: string; synced_at: string } | null;
  sources_total: number;
  sources_enabled: number;
  tools_published: number;
  tools_total: number;
  created_at: string;
  delegation_secret?: string;
}

/** The answer of a test request sent to a custom API, with what the Hub detected in it. */
export interface CustomApiProbe {
  status: number;
  elapsed_ms: number;
  json: boolean;
  needs_user_sign_in: boolean;
  user_rejected?: boolean;
  result_path?: string | null;
  fields?: Record<string, string>;
  count?: number;
  sensitive?: string[];
  sample?: Record<string, unknown>[];
}

/** public: the embed for visitors. customer: the sign-in embed. admin: settings for administrators inside it. */
export type EmbedAudience = "public" | "customer" | "admin";

export interface EmbedWidget {
  audience: EmbedAudience;
  instructions: string;
  allowed_skills: string[] | null;
  allow_actions: boolean;
  public_id: string;
  enabled: boolean;
  allowed_origins: string[];
  title: string;
  accent: string;
  position: "left" | "right";
  session_days: number;
  /** null for the admin settings, which have no page of their own. */
  page_url: string | null;
  snippet: string | null;
  ready: { user_sign_in: boolean; public_chat?: boolean; admin_sign_in?: boolean; access_configured?: boolean; chat_enabled: boolean; app_active: boolean };
  signed_in_users: number;
  /** MCP names of the tools the embedded chat may use; null means every tool the app offers. */
  allowed_tools: string[] | null;
  updated_at: string;
}

export interface EmbedListed extends EmbedWidget { connector_id: string; app_name: string; app_key: string; environment: string }

/** One user signed in to the app through the embedded chat. The name comes from the app. */
export interface EmbedUser { id: string; name: string | null; role?: "customer" | "admin"; created_at: string; last_used_at: string | null; expires_at: string }

export interface AppDetail extends AppSummary {
  health_history: Health[];
  contracts: { version: string; hash: string; created_at: string; modules: string[] }[];
}

export interface FieldRow { field_path: string; classification: string; baseline: string; source: string; locked: boolean; type: string | null }

export interface Endpoint {
  key: string;
  kind: "read" | "write";
  operation: string;
  method: string;
  path_template: string;
  requires_user_context: boolean;
  public_aggregate: boolean;
  safe_query: boolean;
  tenant_field: string | null;
  input_schema: JsonSchema;
  output_schema: JsonSchema;
  max_items: number | null;
  dataset: boolean;
}

export interface DataSource {
  id: string;
  app_id: string;
  app_key: string;
  app_name: string;
  environment: string;
  connector_id: string | null;
  module_key: string;
  name: string;
  description: string;
  supported_operations: string[];
  enableable_operations: string[];
  operations_enabled: string[];
  enabled: boolean;
  report_endpoint: string | null;
  report_endpoint_effective: string | null;
  report_endpoint_auto: string | null;
  last_synced_at: string;
  tools: number;
  fields: FieldRow[];
  endpoints: Endpoint[];
}

export interface ReportSpec {
  filters?: { field: string; op: string; value?: unknown }[];
  group_by?: string[];
  time_bucket?: { field: string; interval: string } | null;
  metrics?: { fn: string; field?: string }[];
  sort?: { by: string; direction: string } | null;
  limit?: number;
  columns?: string[];
  allow_filters?: boolean;
}

export interface Tool {
  id: string;
  tool_key: string;
  mcp_name: string;
  title: string | null;
  display_title: string;
  description: string;
  template: string;
  operation: string;
  version: string;
  status: "draft" | "published" | "disabled" | "archived";
  stale: boolean;
  tested: boolean;
  source_managed: boolean;
  connector_id: string;
  app_id: string;
  app_key: string;
  app_name: string;
  environment: string;
  module_key: string;
  module_name: string;
  method: string;
  path_template: string;
  input_schema: JsonSchema;
  output_schema: JsonSchema;
  allow_fields: string[];
  report: ReportSpec | null;
  timeout_ms: number;
  max_payload_bytes: number;
  requires_user_context: boolean;
  risk: string;
  last_test: { passed: boolean; mode: string; error_code: string | null; created_at: string; current: boolean } | null;
  mcp_tool: Record<string, unknown> | null;
  created_at: string;
  updated_at: string | null;
  /** Calls over the last days; only on the tool's own page. */
  usage?: ToolUsage;
}

export interface Template { key: string; label: string; operation: string; summary: string }

export interface BuiltinTool { name: string; title: string; description: string; inputSchema: JsonSchema; requires: "memory" | null }

export interface McpTool {
  name: string;
  title?: string;
  description?: string;
  inputSchema: JsonSchema;
  annotations?: { readOnlyHint?: boolean; destructiveHint?: boolean };
}

export interface SkillArgument { name: string; description: string; required: boolean }

export interface Skill {
  id: string;
  key: string;
  title: string;
  description: string;
  instructions: string;
  arguments: SkillArgument[];
  tools: string[];
  enabled: boolean;
  connector_id: string | null;
  app_id: string;
  app_key: string | null;
  app_name: string | null;
  environment: string | null;
  unavailable_tools: string[];
  created_at: string;
  updated_at: string;
}

export type SkillDraft = Pick<Skill, "key" | "title" | "description" | "instructions" | "arguments" | "tools" | "enabled">;

export interface McpPrompt { name: string; title?: string; description?: string; arguments?: SkillArgument[] }

export interface AgentView {
  app: { connector_id: string; app_key: string; name: string; environment: string; status: string };
  key: { id: string | null; name: string; write: boolean; allowed_tools: string[] | null };
  instructions: string;
  memory_enabled: boolean;
  tools: McpTool[];
  prompts: McpPrompt[];
  sync_error: { code: string; message: string } | null;
}

export interface GeneratedTool { id: string; tool_key: string; mcp_name: string; template: string; title: string; module_name: string; status: string; note: string | null }

export interface GeneratedTools {
  /** "source_managed": the app decides its tools and they were re-read from it. */
  mode: "generated" | "source_managed";
  created: GeneratedTool[];
  /** Drafts finished, tools re-tested after a contract change, or tools the app allowed again. */
  repaired: GeneratedTool[];
  skipped: { tool_key: string; reason: string }[];
  unchanged: number;
  published: number;
}

export interface ToolSwitchRow {
  name: string;
  title: string;
  /** hub: list_data_sources and run_report · memory: the memory tools · app: the app's own tools */
  kind: "hub" | "memory" | "app";
  group: string;
  template: string;
  status: string;
  write: boolean;
  /** A full read/write key would see it right now, before switches. */
  live: boolean;
  note: string | null;
  enabled: boolean;
  tool_id?: string;
}

export interface ToolSwitches { tools: ToolSwitchRow[]; total: number; off: number; reaching_ai: number }

export interface ModelProvider {
  id: string;
  key: string;
  name: string;
  base_url: string;
  protocol: "openai" | "anthropic";
  /** bearer: Authorization header · header: a named header such as api-key · none: local servers */
  auth_style: "bearer" | "header" | "none";
  auth_header: string;
  api_key_set: boolean;
  api_key_hint: string;
  headers: Record<string, string>;
  token_param: "max_tokens" | "max_completion_tokens" | "none";
  tool_schema: "full" | "basic";
  streaming: boolean;
  default_model: string;
  models: string[];
  enabled: boolean;
  status: "untested" | "ok" | "error";
  status_message: string;
  checked_at: string | null;
  used_by: string[];
  ready: boolean;
}

export interface BuiltinProvider {
  key: string;
  name: string;
  ready: boolean;
  configured_by: string;
  used_by: string[];
  /** Claude only: where the key comes from. A key saved in the Hub wins over the environment. */
  key_source?: "hub" | "environment" | null;
  api_key_hint?: string;
}

export interface ProviderPreset {
  key: string;
  name: string;
  base_url: string;
  hint: string;
  protocol?: ModelProvider["protocol"];
  auth_style?: ModelProvider["auth_style"];
  auth_header?: string;
  token_param?: ModelProvider["token_param"];
  tool_schema?: ModelProvider["tool_schema"];
  headers?: Record<string, string>;
}

export type ProviderDraft = Partial<Pick<ModelProvider, "key" | "name" | "base_url" | "protocol" | "auth_style" | "auth_header" | "headers"
  | "token_param" | "tool_schema" | "streaming" | "default_model" | "enabled">> & { api_key?: string; clear_api_key?: boolean };

export interface ModelCatalog {
  provider: string;
  models: { id: string; label: string; hint?: string }[];
  /** live: fetched now · cache: fetched in the last few hours · builtin: the recommended Claude models */
  source: "live" | "cache" | "builtin";
  fetched_at: string | null;
  default_model: string;
  error: string | null;
}

export interface ChatSettings {
  enabled: boolean;
  /** "anthropic", "openai_compatible" (the gateway in the Hub's environment) or a provider key. */
  provider: string;
  model: string;
  effort: "low" | "medium" | "high";
  instructions: string;
  welcome_message: string;
  suggestions: string[];
  max_steps: number;
  daily_limit: number;
  /** Model gateway: "provider/model" or "provider/*"; empty means every ready model. */
  gateway_models: string[];
  /** Input plus output tokens per calendar month through the gateway; 0 means no budget. */
  monthly_token_limit: number;
  /** Administrators' chats may run Python in the code sandbox. Super admins only. */
  code_execution: boolean;
  /** Whether this Hub runs the sandbox container (SANDBOX_SOCKET is set). */
  sandbox_available: boolean;
  gateway_usage: GatewayUsage;
  /** Claude retries a declined request on a fallback model, server-side. */
  fallbacks: boolean;
  updated_at: string | null;
  options: {
    providers: { id: string; label: string; kind: "anthropic" | "openai_compatible" | "anthropic_compatible"; ready: boolean; models: string[]; default_model: string }[];
    models: { id: string; label: string; hint: string }[];
    efforts: ChatSettings["effort"][];
    max_steps: [number, number];
    daily_limit: [number, number];
    monthly_token_limit: [number, number];
  };
}

export interface GatewayUsage {
  period: string;
  calls: number;
  errors: number;
  prompt_tokens: number;
  completion_tokens: number;
  models: { model: string; calls: number; errors: number; tokens: number }[];
}

export interface GatewayModel { id: string; provider: string; name: string }

/** The console assistant: whether the Hub found its repository, and the models it may answer with. */
export interface AssistantOptions {
  available: boolean;
  providers: ChatSettings["options"]["providers"];
  default: { provider: string; model: string } | null;
}

/** A repository read while answering: read_file, search_repo or list_files, with the path or the searched text. */
export interface AssistantToolEvent { id: string; name: string; title: string; detail: string; status: "running" | "done" | "error" }

export type ChatSettingsUpdate = Partial<Omit<ChatSettings, "fallbacks" | "updated_at" | "options" | "gateway_usage" | "sandbox_available">>;

export interface ChatToolEvent {
  id: string;
  name: string;
  title: string;
  status: "running" | "done" | "error";
  write?: boolean;
  error?: { code: string; message: string };
  /** Try it only: what the tool returned (data, summary, chart, meta), at most 50 rows. */
  result?: Record<string, any>;
}

export interface ChatProposal { tool: string; title: string; operation: string | null; data: unknown; trace_id: string }

export interface MemorySettings {
  enabled: boolean;
  retention_days: number;
  max_notes: number;
  max_profile_keys: number;
  retention_choices: number[];
  users: number;
  notes: number;
  profile_entries: number;
  tools: string[];
}

export interface TestResult {
  passed: boolean;
  mode: string;
  trace_id: string;
  duration_ms: number;
  error_code: string | null;
  error_message: string | null;
  preview: Record<string, any> | null;
  checks?: Record<string, boolean>;
  request?: { method: string; path: string; fields: string[]; sent: boolean } | null;
}

export interface ClientKey {
  id: string;
  name: string;
  app_id: string;
  app_key: string | null;
  app_name: string | null;
  environment: string | null;
  write: boolean;
  allowed_tools: string[] | null;
  profile_id: string | null;
  profile_name: string | null;
  expires_at: string | null;
  status: "active" | "expired" | "revoked" | "blocked";
  last_used_at: string | null;
  created_at: string;
  token?: string;
}

export interface McpAccessProfile {
  id: string;
  app_id: string;
  name: string;
  enabled: boolean;
  modules: string[];
  tools: string[];
  revision: number;
  bound_keys: number;
  created_at: string;
}

export interface AdminUserRow {
  id: string; email: string | null; role: string; is_root: boolean; auth_method: string; pending_activation: boolean;
  mfa_enabled: boolean; is_active: boolean; app_ids: string[]; created_at: string;
  /** While MFA is required, the time by which this admin must set it up; null once set up. */
  mfa_enroll_until: string | null;
  activation_expires_at: string | null;
}

export interface AdminInvitation extends AdminUserRow {
  activation_url: string;
}

/** A readable name for a tool key: what it does, where it lives, and a link to its page. */
export interface ToolCard {
  tool_id: string | null;
  title: string;
  /** list, count, get, report, create, update, delete, read, hub or memory */
  kind: string;
  app_name: string | null;
  module_name: string | null;
  mcp_name: string;
  status: string;
}

export interface CapabilityApp {
  connector_id: string;
  name: string;
  app_key: string;
  status: string;
  mode: string;
  sources_on: number;
  tools_total: number;
  tools_live: number;
  switched_off: number;
  /** Live tools per kind: list, count, get, read, report, create, update, delete. */
  kinds: Record<string, number>;
  skills: number;
  memory: boolean;
  chat: boolean;
  chat_model: string | null;
}

export interface Capabilities {
  version: string;
  protocol: { endpoint: string; transport: string; methods: string[]; auth: string; user_context: string; app_auth: string; chat: string; sdk: string };
  summary: {
    apps: number; apps_active: number; data_sources_on: number; tools_total: number; tools_live: number;
    by_kind: Record<string, number>; skills: number; memory_apps: number; chat_apps: number; switched_off: number;
    client_keys: number; write_keys: number;
  };
  report: { filters: string[]; metrics: string[]; intervals: string[]; max_group_by: number; max_metrics: number;
            max_filters: number; max_rows: number; max_records_read: number; timeout_seconds: number };
  limits: { tool_calls: string; page_size: number; chat_messages: string; payload_bytes: number };
  apps: CapabilityApp[];
  /** Calls in the last 7 days, by tool key (app tools) or name (Hub tools). */
  usage: Record<string, number>;
}

export interface ToolUsage {
  days: number;
  calls: number;
  success: number;
  denied: number;
  failed: number;
  success_rate: number | null;
  p95_ms: number | null;
  avg_ms: number | null;
  last_used_at: string | null;
  series: { day: string; calls: number; failed: number }[];
}

export interface AuditRow {
  trace_id: string;
  action: string;
  actor_ref: string;
  app_key: string | null;
  module_key: string | null;
  tool_key: string | null;
  environment: string | null;
  result: string;
  error_code: string | null;
  duration_ms: number | null;
  retry_count: number;
  created_at: string;
  /** Set for events about a tool. */
  tool?: ToolCard | null;
  /** Who chatted through an embedded assistant. */
  chat?: "owner" | "member" | "visitor" | null;
}

export interface CallPoint { start: string; calls: number; failed: number }

export interface Overview {
  apps_total: number;
  connectors_active: number;
  connectors_failing: number;
  modules_enabled: number;
  tools_published: number;
  tools_draft: number;
  keys_active: number;
  executions: number;
  success: number;
  denied: number;
  failure: number;
  success_rate: number | null;
  latency_p95_ms: number;
  retries: number;
  top_tools: { tool_key: string; calls: number; tool?: ToolCard | null }[];
  /** Missing from Hub servers older than this admin UI. */
  series?: CallPoint[];
  recent: AuditRow[];
  checklist: { app_connected: boolean; source_enabled: boolean; tool_published: boolean; key_created: boolean; embed_enabled?: boolean };
}

/** live: traffic in the last few minutes · on: ready · off: cannot be used · warn: health check failing. */
export type MonitorState = "live" | "on" | "off" | "warn";
export type GateKey = "key" | "privacy" | "permissions" | "limits";
export interface MonitorCounts { requests: number; failed: number; last_seen_at: string | null }
export interface MonitorClient extends MonitorCounts {
  id: string;
  /** key: an app server's client key · embed: the app's chat widget (signed-in users) · guest: its public chat. */
  kind: "key" | "unknown" | "preview" | "embed" | "guest";
  name: string;
  /** The connector id of the client's app. */
  app: string | null;
  app_name: string | null;
  state: MonitorState;
  reason: string | null;
  blocked: number;
  can_write: boolean;
  profile: string | null;
  last_used_at: string | null;
}
export interface MonitorApp extends MonitorCounts {
  id: string;
  name: string;
  app_key: string;
  environment: string;
  state: MonitorState;
  reason: string | null;
  status: string;
  health: { status: string; latency_ms: number | null; checked_at: string | null } | null;
  tools: number;
  sources: number;
  chat: boolean;
}
export interface MonitorModel extends MonitorCounts { key: string; name: string; state: MonitorState; reason: string | null }
export interface MonitorEvent {
  id: string;
  at: string;
  kind: "tool" | "chat" | "model" | "skill";
  label: string;
  client: string;
  app: string | null;
  model: string | null;
  destination: "app" | "model" | "hub";
  /** null when it succeeded; a gate when a check refused it; app, model or hub when it failed there. */
  stopped_at: GateKey | "app" | "model" | "hub" | null;
  result: string;
  error_code: string | null;
  duration_ms: number | null;
  trace_id: string;
}
export interface MonitoringBoard {
  as_of: string;
  window: string;
  window_seconds: number;
  live_seconds: number;
  totals: { requests: number; passed: number; blocked: number; failed: number; per_minute: number };
  gates: { key: GateKey; stopped: number; codes: { code: string; count: number }[] }[];
  clients: MonitorClient[];
  apps: MonitorApp[];
  models: MonitorModel[];
  hub: { answered: number };
  events: MonitorEvent[];
  /** Requests per bar of bucket_seconds, oldest first, covering the window. */
  bucket_seconds: number;
  timeline: MonitorBucket[];
  /** Response times of the requests that got past the checks. */
  response: { average_ms: number | null; p95_ms: number | null; measured: number };
  /** The most common reasons requests were refused or failed. */
  issues: { code: string; stage: GateKey | "app" | "model" | "hub"; count: number }[];
}
export interface MonitorBucket { at: string; passed: number; blocked: number; failed: number }

export interface SystemInfo {
  version: string;
  environment: string;
  mcp_url: string;
  /** Which encryption key opens this Hub's backups: a one-way label, never the key. Missing on older Hubs. */
  backup_key_fingerprint?: string;
  limits: Record<string, number>;
  security: Record<string, boolean>;
}

type SettingSource = { source: "hub" | "environment"; updated_at: string | null };
export interface HubLimit extends SettingSource { value: number; environment: number; min: number; max: number }
/** Runtime settings the admin UI changes; "environment" means the .env value is in effect. */
export interface HubSettings {
  limits: Record<string, HubLimit>;
  mfa_required: SettingSource & { value: boolean; environment: boolean };
  egress_allowed_hosts: SettingSource & { value: string[]; environment: string[]; cidrs: string[] };
  smtp: SettingSource & { host: string; port: number; username: string; from: string; tls_mode: string; password_set: boolean; ready: boolean };
  environment_only: Record<string, unknown>;
  production: boolean;
}
export interface SmtpDraft { host: string; port: number; username: string; password: string; from: string; tls_mode: string }

/** A sealed backup: everything is encrypted with the Hub's key except these labels. */
export interface SealedBackup {
  format: "mcp-hub-backup-v2";
  created_at: string;
  hub_version: string;
  encryption: string;
  key_fingerprint: string;
  ciphertext: string;
}

export interface ConnectorEnrollment {
  id: string;
  connector_id: string;
  status: "pending" | "claimed" | "verifying" | "failed" | "active" | "expired" | "revoked";
  source_url: string;
  expires_at: string;
  management_expires_at: string;
  created_at: string;
  replacement_id: string | null;
  code?: string;
}

export interface OpenApiCandidate {
  id: string;
  method: string;
  path: string;
  eligible: boolean;
  reason: string | null;
  module_key: string | null;
  template: string | null;
  payload: Record<string, unknown> | null;
  input_fields?: string[];
  output_fields?: string[];
  excluded_output_fields?: number;
  auth_requirements?: string[];
  requires_user_context?: boolean;
}
export interface OpenApiPreview { fingerprint: string; candidates: OpenApiCandidate[] }
export interface OpenApiSource { connector_id: string; document?: string; source_url?: string; format: "json" | "yaml" }
export interface OpenApiImport { fingerprint: string; created: {id: string; tool_key: string; status: string}[] }

const json = (body: unknown) => ({ body: JSON.stringify(body) });
const post = <T>(path: string, body?: unknown) => api<T>(path, { method: "POST", ...(body === undefined ? {} : json(body)) });
const patch = <T>(path: string, body: unknown) => api<T>(path, { method: "PATCH", ...json(body) });
const remove = <T>(path: string) => api<T>(path, { method: "DELETE" });

export const hub = {
  overview: (period: string) => api<Overview>(`/dashboard?period=${period}`),
  monitoring: (window: string, signal?: AbortSignal) => api<MonitoringBoard>(`/monitoring?window=${encodeURIComponent(window)}`, { signal }),
  system: () => api<SystemInfo>("/system"),

  apps: () => api<AppSummary[]>("/connectors"),
  app: (id: string) => api<AppDetail>(`/connectors/${id}`),
  createApp: (body: Record<string, unknown>) => post<AppSummary>("/connectors", body),
  createEnrollment: (body: {name: string; app_key: string; environment: string; base_url: string}) =>
    post<ConnectorEnrollment>("/connector-enrollments", body),
  enrollment: (id: string) => api<ConnectorEnrollment>("/connector-enrollments/" + encodeURIComponent(id)),
  enrollments: (connectorId: string) => api<ConnectorEnrollment[]>(`/connector-enrollments?connector_id=${encodeURIComponent(connectorId)}`),
  renewEnrollment: (id: string) => post<ConnectorEnrollment>(`/connector-enrollments/${encodeURIComponent(id)}/renew`),
  replaceEnrollment: (id: string) => post<ConnectorEnrollment>(`/connector-enrollments/${encodeURIComponent(id)}/replace`),
  revokeEnrollment: (id: string) => post<ConnectorEnrollment>("/connector-enrollments/" + encodeURIComponent(id) + "/revoke"),
  updateApp: (id: string, body: Record<string, unknown>) => patch<AppSummary>(`/connectors/${id}`, body),
  deleteApp: (id: string) => remove(`/connectors/${id}`),
  probeCustomApi: (id: string, body: unknown) => post<CustomApiProbe>(`/connectors/${id}/custom-api/probe`, body),
  signInCustomApi: (id: string, body: unknown) => post<EmbedUser>(`/connectors/${id}/custom-api/sign-in`, body),
  saveCustomApi: (id: string, body: unknown) => api<AppSummary>(`/connectors/${id}/custom-api`, { method: "PUT", ...json(body) }),
  embed: (id: string, audience: EmbedAudience = "customer") => api<EmbedWidget>(`/connectors/${id}/embed?audience=${audience}`),
  updateEmbed: (id: string, body: Partial<EmbedWidget>, audience: EmbedAudience = "customer") => api<EmbedWidget>(`/connectors/${id}/embed?audience=${audience}`, { method: "PUT", ...json(body) }),
  rotateEmbed: (id: string, audience: EmbedAudience = "customer") => post<EmbedWidget>(`/connectors/${id}/embed/rotate?audience=${audience}`),
  embedUsers: (id: string, audience: EmbedAudience = "customer") => api<EmbedUser[]>(`/connectors/${id}/embed/users?audience=${audience}`),
  revokeEmbedUser: (id: string, linkId: string, audience: EmbedAudience = "customer") => remove<{ revoked: number }>(`/connectors/${id}/embed/users/${linkId}?audience=${audience}`),
  revokeEmbedUsers: (id: string, audience: EmbedAudience = "customer") => remove<{ revoked: number }>(`/connectors/${id}/embed/users?audience=${audience}`),
  embedPreview: (id: string, linkId: string, audience: EmbedAudience = "customer") => post<{ token: string; expires_in: number }>(`/connectors/${id}/embed/preview?audience=${audience}`, { link_id: linkId }),
  embedWidgets: () => api<EmbedListed[]>("/embed/widgets"),
  testApp: (id: string) => post<Health>(`/connectors/${id}/test`),
  syncApp: (id: string) => post<{ modules: { id: string; module_key: string; name: string; change: string; enabled: boolean }[] }>(`/connectors/${id}/discover`),
  appAction: (id: string, action: "activate" | "pause" | "archive") => post<AppSummary>(`/connectors/${id}/${action}`),
  rotateSecret: (id: string, body: { secret?: string; delegation_secret?: string }) => post(`/connectors/${id}/rotate`, body),

  sources: (connectorId?: string) => api<DataSource[]>(`/modules${connectorId ? `?connector_id=${connectorId}` : ""}`),
  updateSource: (id: string, body: Record<string, unknown>) => patch<DataSource>(`/modules/${id}/settings`, body),

  tools: () => api<Tool[]>("/tools"),
  tool: (id: string) => api<Tool>(`/tools/${id}`),
  templates: () => api<Template[]>("/tools/templates"),
  builtins: () => api<BuiltinTool[]>("/tools/builtins"),
  capabilities: () => api<Capabilities>("/tools/capabilities"),
  createTool: (body: Record<string, unknown>) => post<Tool>("/tools", body),
  previewOpenApi: (body: OpenApiSource) => post<OpenApiPreview>("/tools/openapi/preview", body),
  importOpenApi: (body: OpenApiSource & {fingerprint: string; selected: string[]}) => post<OpenApiImport>("/tools/openapi/import", body),
  updateTool: (id: string, body: Record<string, unknown>) => patch<Tool>(`/tools/${id}`, body),
  deleteTool: (id: string) => remove(`/tools/${id}`),
  testTool: (id: string, body: Record<string, unknown>) => post<TestResult>(`/tools/${id}/test`, body),
  publishTool: (id: string) => post<Tool>(`/tools/${id}/publish`),
  disableTool: (id: string) => post<Tool>(`/tools/${id}/disable`),
  testBuiltin: (name: string, body: Record<string, unknown>) => post<TestResult>(`/tools/builtins/${name}/test`, body),
  generateTools: (body: { connector_id: string; publish: boolean }) => post<GeneratedTools>("/tools/generate", body),
  agentView: (connectorId: string, options: { keyId?: string; write?: boolean }) => api<AgentView>(
    `/tools/agent-view?${new URLSearchParams({ connector_id: connectorId, ...(options.keyId ? { key_id: options.keyId } : {}),
                                               write: String(Boolean(options.write)) }).toString()}`),

  skills: (connectorId?: string) => api<Skill[]>(`/skills${connectorId ? `?connector_id=${encodeURIComponent(connectorId)}` : ""}`),
  skillTemplates: () => api<SkillDraft[]>("/skills/templates"),
  createSkill: (body: SkillDraft & { connector_id: string }) => post<Skill>("/skills", body),
  updateSkill: (id: string, body: Partial<SkillDraft>) => patch<Skill>(`/skills/${id}`, body),
  deleteSkill: (id: string) => remove(`/skills/${id}`),
  previewSkill: (body: { connector_id: string; skill: SkillDraft; arguments: Record<string, string> }) =>
    post<{ text: string }>("/skills/preview", body),

  memory: (connectorId: string) => api<MemorySettings>(`/connectors/${connectorId}/memory`),
  updateMemory: (connectorId: string, body: Partial<Pick<MemorySettings, "enabled" | "retention_days" | "max_notes">>) =>
    patch<MemorySettings>(`/connectors/${connectorId}/memory`, body),
  purgeMemory: (connectorId: string) => remove<{ removed: number }>(`/connectors/${connectorId}/memory`),

  toolSwitches: (connectorId: string) => api<ToolSwitches>(`/connectors/${connectorId}/tool-switches`),
  updateToolSwitches: (connectorId: string, tools: Record<string, boolean>) =>
    api<ToolSwitches>(`/connectors/${connectorId}/tool-switches`, { method: "PUT", body: JSON.stringify({ tools }) }),
  providers: () => api<{ builtin: BuiltinProvider[]; providers: ModelProvider[] }>("/model-providers"),
  assistant: () => api<AssistantOptions>("/assistant"),
  providerPresets: () => api<ProviderPreset[]>("/model-providers/presets"),
  createProvider: (body: ProviderDraft) => post<ModelProvider>("/model-providers", body),
  updateProvider: (id: string, body: ProviderDraft) => patch<ModelProvider>(`/model-providers/${id}`, body),
  testProvider: (id: string) => post<ModelProvider>(`/model-providers/${id}/test`),
  providerModels: (key: string, refresh = false) =>
    api<ModelCatalog>(`/model-providers/${encodeURIComponent(key)}/models${refresh ? "?refresh=true" : ""}`,
      refresh ? { cache: "no-store" } : {}),
  deleteProvider: (id: string) => remove(`/model-providers/${id}`),
  saveClaudeKey: (apiKey: string) =>
    api<BuiltinProvider>("/model-providers/anthropic/key", { method: "PUT", ...json({ api_key: apiKey }) }),
  clearClaudeKey: () => remove<BuiltinProvider>("/model-providers/anthropic/key"),
  chat: (connectorId: string) => api<ChatSettings>(`/connectors/${connectorId}/chat`),
  updateChat: (connectorId: string, body: ChatSettingsUpdate) => patch<ChatSettings>(`/connectors/${connectorId}/chat`, body),
  gatewayModels: (connectorId: string) => api<{ models: GatewayModel[] }>(`/connectors/${connectorId}/chat/gateway-models`),

  keys: (appId?: string) => api<ClientKey[]>(`/service-identities${appId ? `?app_id=${encodeURIComponent(appId)}` : ""}`),
  profiles: (appId: string) => api<McpAccessProfile[]>(`/mcp-profiles?app_id=${encodeURIComponent(appId)}`),
  createProfile: (body: Record<string, unknown>) => post<McpAccessProfile>("/mcp-profiles", body),
  updateProfile: (id: string, body: Record<string, unknown>) => patch<McpAccessProfile>(`/mcp-profiles/${id}`, body),
  createKey: (body: Record<string, unknown>) => post<ClientKey>("/service-identities", body),
  updateKey: (id: string, body: Record<string, unknown>) => patch<ClientKey>(`/service-identities/${id}`, body),
  revokeKey: (id: string) => post(`/service-identities/${id}/revoke`),

  users: () => api<AdminUserRow[]>("/users"),
  createUser: (body: Record<string, unknown>) => post<AdminInvitation>("/users", body),
  updateUser: (id: string, body: Record<string, unknown>) => patch<AdminUserRow>(`/users/${id}`, body),
  passwordResetLink: (id: string) => post<{ reset_url: string; expires_at: string }>(`/users/${id}/password-reset`),
  changePassword: (current_password: string, new_password: string) => post<{ changed: boolean }>("/auth/password", { current_password, new_password }),
  completePasswordReset: (token: string, password: string) => post<{ reset: boolean }>("/auth/password-reset", { token, password }),
  resendInvite: (id: string, invite_expiry: string) =>
    post<{ activation_url: string; activation_expires_at: string | null }>(`/users/${id}/resend-invite`, { invite_expiry }),

  activity: (query: URLSearchParams) => api<AuditRow[]>(`/executions?${query.toString()}`),
  hubSettings: () => api<HubSettings>("/hub-settings"),
  updateHubSettings: (body: Record<string, unknown>) => patch<HubSettings>("/hub-settings", body),
  testEmail: () => post<{ sent_to: string }>("/hub-settings/test-email"),
  exportBackup: () => post<SealedBackup>("/operations/export"),
  importBackup: (document: unknown) => post<Record<string, number>>("/operations/import", document),
  purge: () => post<{ removed: Record<string, number> }>("/operations/purge"),
};
