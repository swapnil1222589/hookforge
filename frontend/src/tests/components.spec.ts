import { mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { createMemoryHistory, createRouter } from "vue-router";
import { beforeEach, describe, expect, it } from "vitest";
import StatusBadge from "@/components/ui/StatusBadge.vue";
import JsonViewer from "@/components/ui/JsonViewer.vue";
import DashboardLayout from "@/layouts/DashboardLayout.vue";
import { useAuthStore } from "@/stores/auth";
import { useWorkspaceStore } from "@/stores/workspace";
import { parseUtcDate } from "@/utils/date";

describe("UI Components", () => {
  beforeEach(() => {
    localStorage.clear();
    setActivePinia(createPinia());
  });

  it("renders StatusBadge with semantic styling", () => {
    const ok = mount(StatusBadge, { props: { status: "delivered" } });
    expect(ok.text()).toContain("delivered");
    expect(ok.classes().join(" ")).toContain("emerald");

    const err = mount(StatusBadge, { props: { status: "dead_letter" } });
    expect(err.text()).toContain("dead letter");
    expect(err.classes().join(" ")).toContain("rose");
  });

  it("renders pretty JSON in JsonViewer and falls back to raw body", () => {
    const jsonView = mount(JsonViewer, {
      props: { data: { event: "invoice.paid", amount: 2500 }, title: "Payload" },
    });
    expect(jsonView.text()).toContain('"event": "invoice.paid"');
    expect(jsonView.text()).toContain("Payload");

    const rawView = mount(JsonViewer, {
      props: { data: null, rawFallback: "{malformed", title: "Raw" },
    });
    expect(rawView.text()).toContain("{malformed");
  });

  it("opens clickable profile dropdown and toggles light/dark theme in DashboardLayout", async () => {
    const auth = useAuthStore();
    auth.user = {
      id: "u1",
      email: "dev@hookforge.dev",
      full_name: "Alex Rivera",
      is_active: true,
      is_verified: true,
      created_at: "2026-12-12T00:00:00Z",
    };
    const ws = useWorkspaceStore();
    ws.workspaces = [
      {
        id: "ws-1",
        name: "Prod",
        slug: "prod",
        owner_id: "u1",
        retention_days: 30,
        role: "owner",
        created_at: "2026-12-12T00:00:00Z",
        updated_at: "2026-12-12T00:00:00Z",
      },
    ];
    ws.selectWorkspace("ws-1");

    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: "/", component: { template: "<div/>" } },
        { path: "/endpoints", component: { template: "<div/>" } },
        { path: "/events", component: { template: "<div/>" } },
        { path: "/deliveries", component: { template: "<div/>" } },
        { path: "/replay", component: { template: "<div/>" } },
        { path: "/analytics", component: { template: "<div/>" } },
        { path: "/api-keys", component: { template: "<div/>" } },
        { path: "/team", component: { template: "<div/>" } },
        { path: "/settings", component: { template: "<div/>" } },
        { path: "/docs", component: { template: "<div/>" } },
        { path: "/login", component: { template: "<div/>" } },
      ],
    });
    await router.push("/");
    await router.isReady();

    const wrapper = mount(DashboardLayout, {
      global: { plugins: [router], stubs: { Teleport: true } },
    });

    // Click profile button to open dropdown menu
    const profileBtn = wrapper.find('button[aria-haspopup="menu"]');
    expect(profileBtn.exists()).toBe(true);
    await profileBtn.trigger("click");
    expect(wrapper.text()).toContain("Profile & Workspace Settings");
    expect(wrapper.text()).toContain("dev@hookforge.dev");

    // Toggle theme to light mode
    const themeBtn = wrapper.find('button[aria-label="Toggle theme"]');
    await themeBtn.trigger("click");
    expect(document.documentElement.classList.contains("light")).toBe(true);
  });

  it("parses naive ISO timestamps as UTC", () => {
    const naive = parseUtcDate("2026-12-12T05:52:38");
    const explicit = parseUtcDate("2026-12-12T05:52:38Z");
    expect(naive.getTime()).toBe(explicit.getTime());
  });
});
