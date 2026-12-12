import { defineStore } from "pinia";
import { computed, ref } from "vue";
import {
  apiClient,
  clearStoredTokens,
  getStoredTokens,
  setStoredTokens,
} from "@/services/api";
import type { TokenResponse, User } from "@/types/api";

export const useAuthStore = defineStore("auth", () => {
  const user = ref<User | null>(null);
  const loading = ref(false);
  const initialized = ref(false);

  const isAuthenticated = computed(() => Boolean(user.value && getStoredTokens().accessToken));

  async function initialize(): Promise<void> {
    if (initialized.value) return;
    const { accessToken } = getStoredTokens();
    if (accessToken) {
      try {
        await fetchProfile();
      } catch {
        clearStoredTokens();
        user.value = null;
      }
    }
    initialized.value = true;
  }

  async function register(email: string, fullName: string, password: string): Promise<void> {
    loading.value = true;
    try {
      const { data } = await apiClient.post<TokenResponse>("/auth/register", {
        email,
        full_name: fullName,
        password,
      });
      setStoredTokens(data.access_token, data.refresh_token);
      user.value = data.user;
      initialized.value = true;
    } finally {
      loading.value = false;
    }
  }

  async function login(email: string, password: string): Promise<void> {
    loading.value = true;
    try {
      const { data } = await apiClient.post<TokenResponse>("/auth/login", {
        email,
        password,
      });
      setStoredTokens(data.access_token, data.refresh_token);
      user.value = data.user;
      initialized.value = true;
    } finally {
      loading.value = false;
    }
  }

  async function fetchProfile(): Promise<void> {
    const { data } = await apiClient.get<User>("/auth/me");
    user.value = data;
  }

  async function updateProfile(fullName: string): Promise<void> {
    const { data } = await apiClient.patch<User>("/auth/me", { full_name: fullName });
    user.value = data;
  }

  async function logout(): Promise<void> {
    const { refreshToken } = getStoredTokens();
    try {
      if (getStoredTokens().accessToken) {
        await apiClient.post("/auth/logout", { refresh_token: refreshToken });
      }
    } catch {
      // Clear local state regardless of network result
    } finally {
      clearStoredTokens();
      user.value = null;
    }
  }

  return {
    user,
    loading,
    initialized,
    isAuthenticated,
    initialize,
    register,
    login,
    fetchProfile,
    updateProfile,
    logout,
  };
});
