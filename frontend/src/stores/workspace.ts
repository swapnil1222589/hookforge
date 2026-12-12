import { defineStore } from "pinia";
import { computed, ref } from "vue";
import { apiClient } from "@/services/api";
import type { Workspace } from "@/types/api";

const WORKSPACE_STORAGE_KEY = "hookforge_active_workspace_id";

export const useWorkspaceStore = defineStore("workspace", () => {
  const workspaces = ref<Workspace[]>([]);
  const activeWorkspaceId = ref<string | null>(localStorage.getItem(WORKSPACE_STORAGE_KEY));
  const loading = ref(false);

  const activeWorkspace = computed(
    () => workspaces.value.find((w) => w.id === activeWorkspaceId.value) ?? workspaces.value[0] ?? null,
  );

  async function loadWorkspaces(): Promise<void> {
    loading.value = true;
    try {
      const { data } = await apiClient.get<Workspace[]>("/workspaces");
      workspaces.value = data;
      if (data.length > 0 && !data.some((w) => w.id === activeWorkspaceId.value)) {
        selectWorkspace(data[0].id);
      }
    } finally {
      loading.value = false;
    }
  }

  function selectWorkspace(id: string): void {
    activeWorkspaceId.value = id;
    localStorage.setItem(WORKSPACE_STORAGE_KEY, id);
  }

  async function createWorkspace(name: string, retentionDays = 30): Promise<Workspace> {
    const { data } = await apiClient.post<Workspace>("/workspaces", {
      name,
      retention_days: retentionDays,
    });
    workspaces.value.push(data);
    selectWorkspace(data.id);
    return data;
  }

  function clear(): void {
    workspaces.value = [];
    activeWorkspaceId.value = null;
    localStorage.removeItem(WORKSPACE_STORAGE_KEY);
  }

  return {
    workspaces,
    activeWorkspaceId,
    activeWorkspace,
    loading,
    loadWorkspaces,
    selectWorkspace,
    createWorkspace,
    clear,
  };
});
