<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { Shield, Trash2, UserPlus } from "lucide-vue-next";
import { apiClient, extractErrorMessage } from "@/services/api";
import { useWorkspaceStore } from "@/stores/workspace";
import { useToastStore } from "@/stores/toast";
import type { AuditLog, WorkspaceMember } from "@/types/api";
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue";
import { formatLocalDate, formatLocalDateTime } from "@/utils/date";

const workspaceStore = useWorkspaceStore();
const toastStore = useToastStore();

const members = ref<WorkspaceMember[]>([]);
const auditLogs = ref<AuditLog[]>([]);
const inviteEmail = ref("");
const inviteRole = ref<"admin" | "developer" | "viewer">("developer");
const removeTarget = ref<WorkspaceMember | null>(null);

async function loadTeam() {
  const ws = workspaceStore.activeWorkspace;
  if (!ws) return;
  try {
    const { data } = await apiClient.get<WorkspaceMember[]>(`/workspaces/${ws.id}/members`);
    members.value = data;
    if (ws.role === "owner" || ws.role === "admin") {
      const logRes = await apiClient.get<AuditLog[]>(`/workspaces/${ws.id}/audit-logs`);
      auditLogs.value = logRes.data;
    } else {
      auditLogs.value = [];
    }
  } catch (err) {
    toastStore.error("Failed to load team", extractErrorMessage(err));
  }
}

async function addMember() {
  const ws = workspaceStore.activeWorkspace;
  if (!ws || !inviteEmail.value.trim()) return;
  try {
    await apiClient.post(`/workspaces/${ws.id}/members`, {
      email: inviteEmail.value.trim(),
      role: inviteRole.value,
    });
    inviteEmail.value = "";
    toastStore.success("Member added");
    await loadTeam();
  } catch (err) {
    toastStore.error("Could not add member", extractErrorMessage(err));
  }
}

async function changeRole(member: WorkspaceMember, role: string) {
  const ws = workspaceStore.activeWorkspace;
  if (!ws) return;
  try {
    await apiClient.patch(`/workspaces/${ws.id}/members/${member.user_id}`, { role });
    toastStore.success("Role updated");
    await loadTeam();
  } catch (err) {
    toastStore.error("Failed to update role", extractErrorMessage(err));
  }
}

async function confirmRemove() {
  const ws = workspaceStore.activeWorkspace;
  if (!ws || !removeTarget.value) return;
  try {
    await apiClient.delete(`/workspaces/${ws.id}/members/${removeTarget.value.user_id}`);
    toastStore.success("Member removed");
    await loadTeam();
  } catch (err) {
    toastStore.error("Failed to remove member", extractErrorMessage(err));
  } finally {
    removeTarget.value = null;
  }
}

watch(() => workspaceStore.activeWorkspace?.id, loadTeam);
onMounted(loadTeam);
</script>

<template>
  <div class="space-y-6">
    <div>
      <h1 class="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">Team & RBAC</h1>
      <p class="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
        Manage workspace access roles (Owner, Admin, Developer, Viewer) and view audit logs.
      </p>
    </div>

    <form class="glass-card flex flex-wrap items-end gap-3 rounded-2xl p-5" @submit.prevent="addMember">
      <div class="min-w-[240px] flex-1">
        <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Existing User Email</label>
        <input
          v-model="inviteEmail"
          type="email"
          required
          placeholder="teammate@company.com"
          class="hf-input mt-1.5 w-full rounded-xl px-3.5 py-2 text-sm"
        />
      </div>
      <div>
        <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Role</label>
        <select v-model="inviteRole" class="hf-input mt-1.5 rounded-xl px-3.5 py-2 text-sm">
          <option value="viewer">Viewer</option>
          <option value="developer">Developer</option>
          <option value="admin">Admin</option>
        </select>
      </div>
      <button
        type="submit"
        class="hf-btn-primary inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold"
      >
        <UserPlus class="h-4 w-4" /> Add Member
      </button>
    </form>

    <div class="glass-card overflow-hidden rounded-2xl p-4">
      <table class="w-full text-left text-xs">
        <thead>
          <tr class="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
            <th class="pb-3 font-medium">Name</th>
            <th class="pb-3 font-medium">Email</th>
            <th class="pb-3 font-medium">Role</th>
            <th class="pb-3 font-medium">Joined</th>
            <th class="pb-3 text-right font-medium">Actions</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-200/80 dark:divide-slate-800/60">
          <tr v-for="m in members" :key="m.id">
            <td class="py-3 font-semibold text-slate-900 dark:text-white">{{ m.full_name }}</td>
            <td class="py-3 text-slate-600 dark:text-slate-300">{{ m.email }}</td>
            <td class="py-3">
              <span v-if="m.role === 'owner'" class="font-semibold text-blue-600 dark:text-cyan-300">Owner</span>
              <select
                v-else
                :value="m.role"
                class="hf-input rounded-lg px-2 py-1 text-xs"
                @change="changeRole(m, ($event.target as HTMLSelectElement).value)"
              >
                <option value="viewer">viewer</option>
                <option value="developer">developer</option>
                <option value="admin">admin</option>
              </select>
            </td>
            <td class="py-3 text-slate-500 dark:text-slate-400">{{ formatLocalDate(m.created_at) }}</td>
            <td class="py-3 text-right">
              <button
                v-if="m.role !== 'owner'"
                type="button"
                class="rounded-lg border border-rose-500/30 p-1.5 text-rose-600 hover:bg-rose-500/15 dark:text-rose-400"
                @click="removeTarget = m"
              >
                <Trash2 class="h-3.5 w-3.5" />
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="auditLogs.length" class="glass-card rounded-2xl p-5">
      <div class="flex items-center gap-2">
        <Shield class="h-4 w-4 text-blue-600 dark:text-cyan-400" />
        <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Security & Administrative Audit Log</h2>
      </div>
      <div class="mt-4 max-h-80 space-y-2 overflow-y-auto text-xs">
        <div
          v-for="log in auditLogs"
          :key="log.id"
          class="hf-surface flex items-center justify-between rounded-xl px-3.5 py-2.5"
        >
          <div>
            <span class="font-mono font-semibold text-blue-600 dark:text-cyan-300">{{ log.action }}</span>
            <span class="ml-2 text-slate-500 dark:text-slate-400">{{ log.resource_type }} {{ log.resource_id || "" }}</span>
          </div>
          <span class="text-slate-500">{{ formatLocalDateTime(log.created_at) }}</span>
        </div>
      </div>
    </div>

    <ConfirmDialog
      :open="Boolean(removeTarget)"
      title="Remove Workspace Member?"
      :description="`Remove ${removeTarget?.email} from this workspace?`"
      confirm-label="Remove"
      destructive
      @cancel="removeTarget = null"
      @confirm="confirmRemove"
    />
  </div>
</template>
