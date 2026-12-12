import { mount, flushPromises } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { createRouter, createMemoryHistory } from "vue-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import RegisterPage from "@/pages/RegisterPage.vue";
import EventsPage from "@/pages/EventsPage.vue";
import { useWorkspaceStore } from "@/stores/workspace";
import { apiClient } from "@/services/api";

vi.mock("@/services/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/api")>();
  return {
    ...actual,
    apiClient: {
      get: vi.fn(),
      post: vi.fn(),
      patch: vi.fn(),
      delete: vi.fn(),
    },
  };
});

describe("Pages: Form Validation & Event Viewer", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    vi.clearAllMocks();
  });

  it("validates short passwords on RegisterPage before calling API", async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: "/register", component: RegisterPage }, { path: "/login", component: { template: "<div/>" } }],
    });
    await router.push("/register");
    await router.isReady();

    const wrapper = mount(RegisterPage, {
      global: { plugins: [router] },
    });
    await wrapper.find('input[type="text"]').setValue("Alex");
    await wrapper.find('input[type="email"]').setValue("alex@hookforge.dev");
    await wrapper.find('input[type="password"]').setValue("short");
    await wrapper.find("form").trigger("submit.prevent");

    expect(wrapper.text()).toContain("Password must be at least 8 characters.");
    expect(apiClient.post).not.toHaveBeenCalled();
  });

  it("loads and inspects events in EventsPage", async () => {
    const wsStore = useWorkspaceStore();
    wsStore.workspaces = [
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
    wsStore.selectWorkspace("ws-1");

    vi.mocked(apiClient.get).mockImplementation(async (url: string) => {
      if (url === "/events") {
        return {
          data: {
            items: [
              {
                id: "ev-1",
                public_id: "evt_abc123",
                workspace_id: "ws-1",
                endpoint_id: "ep-1",
                event_type: "charge.succeeded",
                payload_size_bytes: 42,
                signature_valid: true,
                signature_error: null,
                processing_status: "delivered",
                delivery_status: "delivered",
                retry_count: 0,
                replay_of_event_id: null,
                source_ip: "127.0.0.1",
                received_at: "2026-12-12T01:00:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 15,
            pages: 1,
          },
        };
      }
      if (url === "/endpoints") {
        return {
          data: { items: [{ id: "ep-1", name: "Stripe Hook", destination_url: "https://ex.com" }], total: 1, page: 1, page_size: 100, pages: 1 },
        };
      }
      if (url === "/events/ev-1") {
        return {
          data: {
            id: "ev-1",
            public_id: "evt_abc123",
            workspace_id: "ws-1",
            endpoint_id: "ep-1",
            event_type: "charge.succeeded",
            payload_size_bytes: 42,
            signature_valid: true,
            signature_error: null,
            processing_status: "delivered",
            delivery_status: "delivered",
            retry_count: 0,
            replay_of_event_id: null,
            source_ip: "127.0.0.1",
            received_at: "2026-12-12T01:00:00Z",
            raw_body: '{"event":"charge.succeeded","amount":1200}',
            payload_json: { event: "charge.succeeded", amount: 1200 },
            headers: { "content-type": "application/json", authorization: "[REDACTED]" },
            deliveries: [],
          },
        };
      }
      return { data: {} };
    });

    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: "/events", component: EventsPage }],
    });
    await router.push("/events");
    await router.isReady();

    const wrapper = mount(EventsPage, {
      global: { plugins: [router], stubs: { Teleport: true } },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("charge.succeeded");
    expect(wrapper.text()).toContain("evt_abc123");

    await wrapper.find("tbody tr").trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("Payload JSON");
    expect(wrapper.text()).toContain("[REDACTED]");
  });
});
