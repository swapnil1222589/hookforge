<script setup lang="ts">
import { ref } from "vue";
import { RouterLink, useRouter } from "vue-router";
import { ArrowRight, Moon, Sun, Webhook } from "lucide-vue-next";
import { useAuthStore } from "@/stores/auth";
import { useWorkspaceStore } from "@/stores/workspace";
import { useToastStore } from "@/stores/toast";
import { useTheme } from "@/composables/useTheme";
import { extractErrorMessage } from "@/services/api";

const router = useRouter();
const authStore = useAuthStore();
const workspaceStore = useWorkspaceStore();
const toastStore = useToastStore();
const { theme, toggleTheme } = useTheme();

const fullName = ref("");
const email = ref("");
const password = ref("");
const errorMsg = ref("");

async function handleRegister() {
  errorMsg.value = "";
  if (password.value.length < 8) {
    errorMsg.value = "Password must be at least 8 characters.";
    return;
  }
  try {
    await authStore.register(email.value, fullName.value, password.value);
    await workspaceStore.loadWorkspaces();
    toastStore.success("Account created", "Your default workspace is ready.");
    router.push("/");
  } catch (err) {
    errorMsg.value = extractErrorMessage(err);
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
          <h1 class="text-xl font-bold text-slate-900 dark:text-white">Create HookForge Account</h1>
          <p class="text-xs font-medium text-blue-600 dark:text-cyan-400">
            Open-source webhook reliability platform
          </p>
        </div>
      </div>

      <form class="mt-7 space-y-4" @submit.prevent="handleRegister">
        <div
          v-if="errorMsg"
          class="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-700 dark:text-rose-200"
        >
          {{ errorMsg }}
        </div>

        <div>
          <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Full Name</label>
          <input
            v-model="fullName"
            type="text"
            required
            minlength="2"
            placeholder="Alex Rivera"
            class="hf-input mt-1.5 w-full rounded-xl px-3.5 py-2.5 text-sm"
          />
        </div>

        <div>
          <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Work Email</label>
          <input
            v-model="email"
            type="email"
            required
            placeholder="alex@company.com"
            class="hf-input mt-1.5 w-full rounded-xl px-3.5 py-2.5 text-sm"
          />
        </div>

        <div>
          <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">
            Password (8+ characters)
          </label>
          <input
            v-model="password"
            type="password"
            required
            minlength="8"
            placeholder="••••••••••••"
            class="hf-input mt-1.5 w-full rounded-xl px-3.5 py-2.5 text-sm"
          />
        </div>

        <button
          type="submit"
          :disabled="authStore.loading"
          class="hf-btn-primary flex w-full items-center justify-center gap-2 rounded-xl py-2.5 text-sm font-semibold disabled:opacity-50"
        >
          {{ authStore.loading ? "Creating account..." : "Create Account" }}
          <ArrowRight class="h-4 w-4" />
        </button>

        <p class="pt-2 text-center text-xs text-slate-500 dark:text-slate-400">
          Already have an account?
          <RouterLink to="/login" class="font-semibold text-blue-600 hover:underline dark:text-cyan-400">
            Sign in
          </RouterLink>
        </p>
      </form>
    </div>
  </div>
</template>
