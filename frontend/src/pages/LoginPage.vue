<script setup lang="ts">
import { ref } from "vue";
import { RouterLink, useRouter } from "vue-router";
import { ArrowRight, KeyRound, Moon, Sun, Webhook } from "lucide-vue-next";
import { useAuthStore } from "@/stores/auth";
import { useWorkspaceStore } from "@/stores/workspace";
import { useToastStore } from "@/stores/toast";
import { useTheme } from "@/composables/useTheme";
import { apiClient, extractErrorMessage } from "@/services/api";

const router = useRouter();
const authStore = useAuthStore();
const workspaceStore = useWorkspaceStore();
const toastStore = useToastStore();
const { theme, toggleTheme } = useTheme();

const email = ref("");
const password = ref("");
const errorMsg = ref("");
const showReset = ref(false);
const resetEmail = ref("");
const resetToken = ref("");
const newPassword = ref("");
const resetStep = ref<"request" | "confirm">("request");

async function handleLogin() {
  errorMsg.value = "";
  try {
    await authStore.login(email.value, password.value);
    await workspaceStore.loadWorkspaces();
    toastStore.success("Welcome back", `Signed in as ${authStore.user?.email}`);
    router.push("/");
  } catch (err) {
    errorMsg.value = extractErrorMessage(err);
  }
}

async function handleResetRequest() {
  try {
    const { data } = await apiClient.post("/auth/password-reset/request", {
      email: resetEmail.value,
    });
    if (data.debug_reset_token) {
      resetToken.value = data.debug_reset_token;
    }
    resetStep.value = "confirm";
    toastStore.info("Reset token issued", data.message);
  } catch (err) {
    toastStore.error("Reset request failed", extractErrorMessage(err));
  }
}

async function handleResetConfirm() {
  try {
    await apiClient.post("/auth/password-reset/confirm", {
      token: resetToken.value,
      new_password: newPassword.value,
    });
    toastStore.success("Password updated", "You can now sign in with your new password.");
    showReset.value = false;
    resetStep.value = "request";
  } catch (err) {
    toastStore.error("Password reset failed", extractErrorMessage(err));
  }
}
</script>

<template>
  <div class="bg-mesh relative flex min-h-screen items-center justify-center p-4">
    <button
      type="button"
      class="hf-btn-secondary fixed top-4 right-4 rounded-xl p-2.5"
      aria-label="Toggle theme"
      @click="toggleTheme"
    >
      <Sun v-if="theme === 'dark'" class="h-4 w-4 text-amber-400" />
      <Moon v-else class="h-4 w-4 text-blue-600" />
    </button>

    <div class="glass-card w-full max-w-md rounded-3xl p-8">
      <div class="flex items-center gap-3.5">
        <div
          class="flex h-11 w-11 items-center justify-center rounded-2xl bg-gradient-to-br from-blue-600 via-cyan-500 to-violet-600 shadow-lg shadow-cyan-500/25"
        >
          <Webhook class="h-6 w-6 text-white" />
        </div>
        <div>
          <h1 class="text-xl font-bold text-slate-900 dark:text-white">Sign in to HookForge</h1>
          <p class="text-xs font-medium text-blue-600 dark:text-cyan-400">
            Receive. Inspect. Verify. Retry. Replay.
          </p>
        </div>
      </div>

      <form v-if="!showReset" class="mt-7 space-y-4" @submit.prevent="handleLogin">
        <div
          v-if="errorMsg"
          class="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-700 dark:text-rose-200"
        >
          {{ errorMsg }}
        </div>

        <div>
          <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Work Email</label>
          <input
            v-model="email"
            type="email"
            required
            autocomplete="email"
            placeholder="dev@company.com"
            class="hf-input mt-1.5 w-full rounded-xl px-3.5 py-2.5 text-sm"
          />
        </div>

        <div>
          <div class="flex items-center justify-between">
            <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Password</label>
            <button
              type="button"
              class="text-xs font-medium text-blue-600 hover:underline dark:text-cyan-400"
              @click="showReset = true"
            >
              Forgot password?
            </button>
          </div>
          <input
            v-model="password"
            type="password"
            required
            autocomplete="current-password"
            placeholder="••••••••••••"
            class="hf-input mt-1.5 w-full rounded-xl px-3.5 py-2.5 text-sm"
          />
        </div>

        <button
          type="submit"
          :disabled="authStore.loading"
          class="hf-btn-primary flex w-full items-center justify-center gap-2 rounded-xl py-2.5 text-sm font-semibold disabled:opacity-50"
        >
          {{ authStore.loading ? "Signing in..." : "Sign in" }}
          <ArrowRight class="h-4 w-4" />
        </button>

        <p class="pt-2 text-center text-xs text-slate-500 dark:text-slate-400">
          New to HookForge?
          <RouterLink to="/register" class="font-semibold text-blue-600 hover:underline dark:text-cyan-400">
            Create an account
          </RouterLink>
        </p>
      </form>

      <!-- Password Reset Flow -->
      <div v-else class="mt-7 space-y-4">
        <div class="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
          <KeyRound class="h-4 w-4 text-blue-600 dark:text-cyan-400" />
          Reset Password
        </div>

        <form v-if="resetStep === 'request'" class="space-y-4" @submit.prevent="handleResetRequest">
          <div>
            <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Account Email</label>
            <input
              v-model="resetEmail"
              type="email"
              required
              class="hf-input mt-1.5 w-full rounded-xl px-3.5 py-2.5 text-sm"
            />
          </div>
          <button
            type="submit"
            class="hf-btn-primary w-full rounded-xl py-2.5 text-sm font-semibold"
          >
            Request Reset Token
          </button>
        </form>

        <form v-else class="space-y-4" @submit.prevent="handleResetConfirm">
          <div>
            <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Reset Token</label>
            <input
              v-model="resetToken"
              type="text"
              required
              class="hf-input mt-1.5 w-full rounded-xl px-3.5 py-2 font-mono text-xs"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">New Password</label>
            <input
              v-model="newPassword"
              type="password"
              required
              minlength="8"
              class="hf-input mt-1.5 w-full rounded-xl px-3.5 py-2.5 text-sm"
            />
          </div>
          <button
            type="submit"
            class="hf-btn-primary w-full rounded-xl py-2.5 text-sm font-semibold"
          >
            Confirm New Password
          </button>
        </form>

        <button
          type="button"
          class="w-full text-center text-xs text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
          @click="showReset = false"
        >
          Back to sign in
        </button>
      </div>
    </div>
  </div>
</template>
