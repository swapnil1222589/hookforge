<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { apiClient, extractErrorMessage } from "@/services/api";
import { useAuthStore } from "@/stores/auth";
import { useWorkspaceStore } from "@/stores/workspace";
import { useToastStore } from "@/stores/toast";

const authStore = useAuthStore();
const workspaceStore = useWorkspaceStore();
const toastStore = useToastStore();

const fullName = ref(authStore.user?.full_name || "");
const wsName = ref("");
const retentionDays = ref(30);

function syncFields() {
  fullName.value = authStore.user?.full_name || "";
  const ws = workspaceStore.activeWorkspace;
  if (ws) {
    wsName.value = ws.name;
    retentionDays.value = ws.retention_days;
  }
}

async function saveProfile() {
  try {
    await authStore.updateProfile(fullName.value);
    toastStore.success("Profile updated");
  } catch (err) {
    toastStore.error("Failed to update profile", extractErrorMessage(err));
  }
}

async function saveWorkspace() {
  const ws = workspaceStore.activeWorkspace;
  if (!ws) return;
  try {
    await apiClient.patch(`/workspaces/${ws.id}`, {
      name: wsName.value,
      retention_days: retentionDays.value,
    });
    await workspaceStore.loadWorkspaces();
    toastStore.success("Workspace settings updated");
  } catch (err) {
    toastStore.error("Failed to update workspace", extractErrorMessage(err));
  }
}

async function purgeExpired() {
  const ws = workspaceStore.activeWorkspace;
  if (!ws) return;
  try {
    const { data } = await apiClient.post("/events/retention/purge", null, {
      params: { workspace_id: ws.id },
    });
    toastStore.info("Retention purge complete", data.message);
  } catch (err) {
    toastStore.error("Purge failed", extractErrorMessage(err));
  }
}

watch(() => workspaceStore.activeWorkspace?.id, syncFields);
watch(() => authStore.user?.full_name, syncFields);
onMounted(syncFields);
</script>

<template>
  <div class="max-w-3xl space-y-6">
    <div>
      <h1 class="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">Settings</h1>
      <p class="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
        Manage your user profile and workspace retention policies.
      </p>
    </div>

    <form class="glass-card space-y-4 rounded-2xl p-6" @submit.prevent="saveProfile">
      <h2 class="text-sm font-semibold text-slate-900 dark:text-white">User Profile</h2>
      <div>
        <label class="block text-xs font-medium text-slate-500 dark:text-slate-400">Email</label>
        <input
          :value="authStore.user?.email"
          disabled
          class="hf-input mt-1 w-full rounded-xl px-3.5 py-2 text-sm opacity-65"
        />
      </div>
      <div>
        <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Full Name</label>
        <input
          v-model="fullName"
          type="text"
          required
          minlength="2"
          class="hf-input mt-1 w-full rounded-xl px-3.5 py-2 text-sm"
        />
      </div>
      <button type="submit" class="hf-btn-primary rounded-xl px-4 py-2 text-xs font-semibold">
        Save Profile
      </button>
    </form>

    <form
      v-if="workspaceStore.activeWorkspace"
      class="glass-card space-y-4 rounded-2xl p-6"
      @submit.prevent="saveWorkspace"
    >
      <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Workspace & Event Retention</h2>
      <div>
        <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Workspace Name</label>
        <input
          v-model="wsName"
          type="text"
          required
          minlength="2"
          class="hf-input mt-1 w-full rounded-xl px-3.5 py-2 text-sm"
        />
      </div>
      <div>
        <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">
          Event Retention (Days)
        </label>
        <input
          v-model.number="retentionDays"
          type="number"
          min="1"
          max="3650"
          class="hf-input mt-1 w-40 rounded-xl px-3.5 py-2 text-sm"
        />
      </div>
      <div class="flex flex-wrap gap-3">
        <button type="submit" class="hf-btn-primary rounded-xl px-4 py-2 text-xs font-semibold">
          Save Workspace
        </button>
        <button
          type="button"
          class="hf-btn-secondary rounded-xl px-4 py-2 text-xs font-medium"
          @click="purgeExpired"
        >
          Purge Expired Events Now
        </button>
      </div>
    </form>
  </div>
</template>
