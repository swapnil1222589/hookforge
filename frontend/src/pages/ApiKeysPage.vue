<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { Copy, KeyRound, Plus, Trash2 } from "lucide-vue-next";
import { apiClient, extractErrorMessage } from "@/services/api";
import { useWorkspaceStore } from "@/stores/workspace";
import { useToastStore } from "@/stores/toast";
import type { ApiKey, ApiKeyCreateResponse } from "@/types/api";
import StatusBadge from "@/components/ui/StatusBadge.vue";
import EmptyState from "@/components/ui/EmptyState.vue";
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue";
import { formatLocalDate } from "@/utils/date";

const workspaceStore = useWorkspaceStore();
const toastStore = useToastStore();

const keys = ref<ApiKey[]>([]);
const loading = ref(false);
const showCreate = ref(false);
const keyName = ref("");
const keyRole = ref<"admin" | "developer" | "viewer">("developer");
const revealedKey = ref<string | null>(null);
const revokeTarget = ref<ApiKey | null>(null);

async function loadKeys() {
  const ws = workspaceStore.activeWorkspace;
  if (!ws) return;
  loading.value = true;
  try {
    const { data } = await apiClient.get<ApiKey[]>(`/workspaces/${ws.id}/api-keys`);
    keys.value = data;
  } catch (err) {
    toastStore.error("Failed to load API keys", extractErrorMessage(err));
  } finally {
    loading.value = false;
  }
}

async function createKey() {
  const ws = workspaceStore.activeWorkspace;
  if (!ws) return;
  try {
    const { data } = await apiClient.post<ApiKeyCreateResponse>(`/workspaces/${ws.id}/api-keys`, {
      name: keyName.value,
      role: keyRole.value,
    });
    revealedKey.value = data.plaintext_key;
    keyName.value = "";
    showCreate.value = false;
    toastStore.success("API key created");
    await loadKeys();
  } catch (err) {
    toastStore.error("Failed to create API key", extractErrorMessage(err));
  }
}

async function confirmRevoke() {
  const ws = workspaceStore.activeWorkspace;
  if (!ws || !revokeTarget.value) return;
  try {
    await apiClient.delete(`/workspaces/${ws.id}/api-keys/${revokeTarget.value.id}`);
    toastStore.success("API key revoked");
    await loadKeys();
  } catch (err) {
    toastStore.error("Revoke failed", extractErrorMessage(err));
  } finally {
    revokeTarget.value = null;
  }
}

async function copyKey(val: string) {
  await navigator.clipboard.writeText(val);
  toastStore.info("Copied API key");
}

watch(() => workspaceStore.activeWorkspace?.id, loadKeys);
onMounted(loadKeys);
</script>

<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">API Keys</h1>
        <p class="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
          Manage workspace-scoped programmatic credentials via
          <code class="text-blue-600 dark:text-cyan-300">X-API-Key</code>.
        </p>
      </div>
      <button
        type="button"
        class="hf-btn-primary inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold"
        @click="showCreate = true"
      >
        <Plus class="h-4 w-4" /> Create API Key
      </button>
    </div>

    <div v-if="revealedKey" class="glass-card rounded-2xl border-cyan-500/40 p-5">
      <p class="text-xs font-semibold text-amber-600 dark:text-amber-300">
        Save this API key now—it will not be shown again.
      </p>
      <div class="mt-2 flex items-center gap-2">
        <code class="flex-1 break-all rounded-lg bg-slate-950 p-2.5 font-mono text-xs text-cyan-300">
          {{ revealedKey }}
        </code>
        <button
          type="button"
          class="rounded-lg bg-slate-800 px-3 py-2 text-xs text-white hover:bg-slate-700"
          @click="copyKey(revealedKey)"
        >
          <Copy class="h-4 w-4" />
        </button>
      </div>
    </div>

    <EmptyState
      v-if="!loading && keys.length === 0"
      title="No API keys created"
      description="Issue scoped API keys for CI/CD pipelines or backend services."
    />

    <div v-else class="glass-card overflow-hidden rounded-2xl p-4">
      <table class="w-full text-left text-xs">
        <thead>
          <tr class="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
            <th class="pb-3 font-medium">Name</th>
            <th class="pb-3 font-medium">Prefix</th>
            <th class="pb-3 font-medium">Role</th>
            <th class="pb-3 font-medium">Status</th>
            <th class="pb-3 font-medium">Created</th>
            <th class="pb-3 text-right font-medium">Revoke</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-200/80 dark:divide-slate-800/60">
          <tr v-for="k in keys" :key="k.id">
            <td class="py-3 font-semibold text-slate-900 dark:text-white">
              <KeyRound class="mr-1.5 inline h-3.5 w-3.5 text-blue-600 dark:text-cyan-400" />{{ k.name }}
            </td>
            <td class="py-3 font-mono text-slate-600 dark:text-slate-300">{{ k.key_prefix }}...</td>
            <td class="py-3 capitalize text-slate-700 dark:text-slate-300">{{ k.role }}</td>
            <td class="py-3"><StatusBadge :status="k.revoked_at ? 'revoked' : 'active'" /></td>
            <td class="py-3 text-slate-500 dark:text-slate-400">{{ formatLocalDate(k.created_at) }}</td>
            <td class="py-3 text-right">
              <button
                v-if="!k.revoked_at"
                type="button"
                class="rounded-lg border border-rose-500/30 p-1.5 text-rose-600 hover:bg-rose-500/15 dark:text-rose-400"
                @click="revokeTarget = k"
              >
                <Trash2 class="h-3.5 w-3.5" />
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <Teleport to="body">
      <div
        v-if="showCreate"
        class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-4 backdrop-blur-sm"
      >
        <form class="hf-modal w-full max-w-md rounded-2xl p-6" @submit.prevent="createKey">
          <h3 class="text-lg font-semibold text-slate-900 dark:text-white">Create API Key</h3>
          <div class="mt-4 space-y-4">
            <div>
              <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Key Name</label>
              <input
                v-model="keyName"
                type="text"
                required
                minlength="2"
                placeholder="GitHub Actions Deploy"
                class="hf-input mt-1 w-full rounded-xl px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Role</label>
              <select v-model="keyRole" class="hf-input mt-1 w-full rounded-xl px-3.5 py-2 text-sm">
                <option value="viewer">Viewer (Read-only)</option>
                <option value="developer">Developer (Endpoints, Replay, Retries)</option>
                <option value="admin">Admin (Full workspace management)</option>
              </select>
            </div>
          </div>
          <div class="mt-6 flex justify-end gap-3">
            <button
              type="button"
              class="hf-btn-secondary rounded-xl px-4 py-2 text-sm font-medium"
              @click="showCreate = false"
            >
              Cancel
            </button>
            <button
              type="submit"
              class="hf-btn-primary rounded-xl px-4 py-2 text-sm font-semibold"
            >
              Generate Key
            </button>
          </div>
        </form>
      </div>
    </Teleport>

    <ConfirmDialog
      :open="Boolean(revokeTarget)"
      title="Revoke API Key?"
      :description="`Immediately revoke '${revokeTarget?.name}'. Services using this key will receive HTTP 401.`"
      confirm-label="Revoke"
      destructive
      @cancel="revokeTarget = null"
      @confirm="confirmRevoke"
    />
  </div>
</template>
