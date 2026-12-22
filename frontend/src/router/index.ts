import { createRouter, createWebHistory } from "vue-router";

import { useSession } from "@/stores/session";
import { EMBED_ONLY } from "@/utils/features";

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior: () => ({ top: 0 }),
  routes: [
    { path: "/login", component: () => import("@/views/LoginView.vue"), meta: { public: true } },
    { path: "/activate", component: () => import("@/views/ActivateView.vue"), meta: { public: true } },
    { path: "/reset-password", component: () => import("@/views/ResetPasswordView.vue"), meta: { public: true } },
    { path: "/", component: () => import("@/views/OverviewView.vue") },
    { path: "/monitoring", component: () => import("@/views/MonitoringView.vue") },
    { path: "/apps", component: () => import("@/views/AppsView.vue") },
    { path: "/apps/new", component: () => import("@/views/AppConnectView.vue"), meta: { write: true } },
    { path: "/apps/:id", component: () => import("@/views/AppDetailView.vue") },
    { path: "/chat-agent", component: () => import("@/views/ChatAgentView.vue") },
    { path: "/tools", component: () => import("@/views/ToolsView.vue") },
    { path: "/tools/new", component: () => import("@/views/ToolCreateView.vue"), meta: { write: true } },
    { path: "/tools/import", component: () => import("@/views/OpenApiImportView.vue"), meta: { write: true } },
    { path: "/tools/report", component: () => import("@/views/ReportPlaygroundView.vue"), meta: { write: true } },
    { path: "/tools/:id", component: () => import("@/views/ToolDetailView.vue") },
    { path: "/access", component: () => import("@/views/AccessView.vue") },
    { path: "/providers", component: () => import("@/views/ProvidersView.vue") },
    { path: "/activity", component: () => import("@/views/ActivityView.vue") },
    { path: "/settings", component: () => import("@/views/SettingsView.vue"), meta: { superAdmin: true } },
    { path: "/assistant", component: () => import("@/views/AssistantView.vue") },
    { path: "/docs/guide", component: () => import("@/views/UserGuideView.vue") },
    { path: "/docs/laravel", component: () => import("@/views/LaravelGuideView.vue") },
    { path: "/docs/embed", component: () => import("@/views/EmbedGuideView.vue") },
    { path: "/docs", redirect: () => (EMBED_ONLY ? "/docs/embed" : "/docs/guide") },
    // Earlier page addresses.
    { path: "/connectors/new", redirect: "/apps/new" },
    { path: "/connectors", redirect: "/apps" },
    { path: "/modules", redirect: "/apps" },
    { path: "/audit", redirect: "/activity" },
    { path: "/security", redirect: "/access" },
    { path: "/operations", redirect: "/settings" },
    { path: "/:pathMatch(.*)*", redirect: "/" },
  ],
});

router.beforeEach(async (to) => {
  const session = useSession();
  if (!session.ready) await session.restore();
  if (!to.meta.public && !session.user) return { path: "/login", query: to.path !== "/" ? { next: to.fullPath } : {} };
  if (to.path === "/login" && session.user) return "/";
  if (to.meta.superAdmin && !session.isHubAdmin) return "/";
  if (to.meta.write && session.user?.role === "auditor") return "/";
  if (EMBED_ONLY) {
    if (to.path === "/docs/guide" || to.path === "/docs/laravel") return { path: "/docs/embed", hash: to.hash };
    if (to.path.startsWith("/tools") || to.path === "/assistant") return "/apps";
    if (to.path === "/access") {
      if (!session.isHubAdmin) return "/apps";
      if (to.query.tab !== "team") return { path: "/access", query: { tab: "team" } };
    }
    if (to.path.startsWith("/apps/") && ["keys", "tools", "try", "memory", "history"].includes(String(to.query.tab))) {
      return { path: to.path, query: { ...to.query, tab: "connection" }, hash: to.hash };
    }
    // The endpoint list lives in the Embed tab.
    if (to.path.startsWith("/apps/") && to.query.tab === "endpoints") return { path: to.path, query: { ...to.query, tab: "embed" }, hash: to.hash };
  }
  return true;
});

export default router;
