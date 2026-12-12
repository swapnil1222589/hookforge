import { createRouter, createWebHistory } from "vue-router";
import { useAuthStore } from "@/stores/auth";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/login", name: "login", component: () => import("@/pages/LoginPage.vue"), meta: { public: true } },
    { path: "/register", name: "register", component: () => import("@/pages/RegisterPage.vue"), meta: { public: true } },
    { path: "/", name: "overview", component: () => import("@/pages/OverviewPage.vue") },
    { path: "/endpoints", name: "endpoints", component: () => import("@/pages/EndpointsPage.vue") },
    { path: "/events", name: "events", component: () => import("@/pages/EventsPage.vue") },
    { path: "/deliveries", name: "deliveries", component: () => import("@/pages/DeliveriesPage.vue") },
    { path: "/replay", name: "replay", component: () => import("@/pages/ReplayPage.vue") },
    { path: "/analytics", name: "analytics", component: () => import("@/pages/AnalyticsPage.vue") },
    { path: "/api-keys", name: "api-keys", component: () => import("@/pages/ApiKeysPage.vue") },
    { path: "/team", name: "team", component: () => import("@/pages/TeamPage.vue") },
    { path: "/settings", name: "settings", component: () => import("@/pages/SettingsPage.vue") },
    { path: "/docs", name: "docs", component: () => import("@/pages/DocsPage.vue") },
  ],
});

router.beforeEach(async (to) => {
  const auth = useAuthStore();
  if (!auth.initialized) {
    await auth.initialize();
  }
  if (!to.meta.public && !auth.isAuthenticated) {
    return { path: "/login" };
  }
  if (to.meta.public && auth.isAuthenticated) {
    return { path: "/" };
  }
  return true;
});

export default router;
