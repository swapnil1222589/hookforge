import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useAuthStore } from "@/stores/auth";
import { apiClient, getStoredTokens } from "@/services/api";

vi.mock("@/services/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/api")>();
  return {
    ...actual,
    apiClient: {
      post: vi.fn(),
      get: vi.fn(),
      patch: vi.fn(),
      delete: vi.fn(),
    },
  };
});

describe("Auth Store & API Integration", () => {
  beforeEach(() => {
    localStorage.clear();
    setActivePinia(createPinia());
    vi.clearAllMocks();
  });

  it("stores tokens and user on login and clears them on logout", async () => {
    const auth = useAuthStore();
    vi.mocked(apiClient.post).mockResolvedValueOnce({
      data: {
        access_token: "acc_123",
        refresh_token: "ref_456",
        token_type: "bearer",
        expires_in: 900,
        user: {
          id: "u1",
          email: "dev@hookforge.dev",
          full_name: "Dev User",
          is_active: true,
          is_verified: false,
          created_at: "2026-12-12T00:00:00Z",
        },
      },
    });

    await auth.login("dev@hookforge.dev", "StrongPass123!");
    expect(auth.isAuthenticated).toBe(true);
    expect(auth.user?.email).toBe("dev@hookforge.dev");
    expect(getStoredTokens().accessToken).toBe("acc_123");

    vi.mocked(apiClient.post).mockResolvedValueOnce({ data: { message: "ok" } });
    await auth.logout();
    expect(auth.isAuthenticated).toBe(false);
    expect(getStoredTokens().accessToken).toBeNull();
  });
});
