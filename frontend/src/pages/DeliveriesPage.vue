<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { Eye, RefreshCw, RotateCcw } from "lucide-vue-next";
import { apiClient, extractErrorMessage } from "@/services/api";
import { useWorkspaceStore } from "@/stores/workspace";
import { useToastStore } from "@/stores/toast";
import type { Delivery, DeliveryDetail } from "@/types/api";
import StatusBadge from "@/components/ui/StatusBadge.vue";
import EmptyState from "@/components/ui/EmptyState.vue";
import PaginationBar from "@/components/ui/PaginationBar.vue";
import JsonViewer from "@/components/ui/JsonViewer.vue";
import { formatLocalDateTime } from "@/utils/date";

const workspaceStore = useWorkspaceStore();
const toastStore = useToastStore();

const deliveries = ref<Delivery[]>([]);
const selected = ref<DeliveryDetail | null>(null);
const loading = ref(false);
const statusFilter = ref("");
const page = ref(1);
const pages = ref(1);
const total = ref(0);

async function loadDeliveries() {
  const ws = workspaceStore.activeWorkspace;
  if (!ws) return;
  loading.value = true;
  try {
    const params: Record<string, unknown> = {
      workspace_id: ws.id,
      page: page.value,
      page_size: 15,
    };
    if (statusFilter.value) params.status = statusFilter.value;
    const { data } = await apiClient.get("/deliveries", { params });
    deliveries.value = data.items;
    total.value = data.total;
    pages.value = data.pages;
  } catch (err) {
    toastStore.error("Failed to load deliveries", extractErrorMessage(err));
  } finally {
    loading.value = false;
  }
}

async function openDetail(id: string) {
  try {
    const { data } = await apiClient.get<DeliveryDetail>(`/deliveries/${id}`);
    selected.value = data;
  } catch (err) {
    toastStore.error("Failed to load delivery details", extractErrorMessage(err));
  }
}

async function retryDelivery(id: string) {
  try {
    const { data } = await apiClient.post<DeliveryDetail>(`/deliveries/${id}/retry`);
    selected.value = data;
    toastStore.success("Manual retry dispatched");
    await loadDeliveries();
  } catch (err) {
    toastStore.error("Retry failed", extractErrorMessage(err));
  }
}

watch(() => workspaceStore.activeWorkspace?.id, () => {
  page.value = 1;
  loadDeliveries();
});
onMounted(loadDeliveries);
</script>

<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
          Deliveries & Retries
        </h1>
        <p class="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
          Monitor outgoing HTTP attempts, response durations, retry schedules, and dead-lettered jobs.
        </p>
      </div>
      <div class="flex items-center gap-3">
        <select
          v-model="statusFilter"
          class="hf-input rounded-xl px-3 py-2 text-xs"
          @change="page = 1; loadDeliveries()"
        >
          <option value="">All Statuses</option>
          <option value="succeeded">Succeeded</option>
          <option value="retrying">Retrying</option>
          <option value="failed">Failed</option>
          <option value="dead_letter">Dead Letter</option>
        </select>
        <button
          type="button"
          class="hf-btn-secondary inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-medium"
          @click="loadDeliveries"
        >
          <RefreshCw :class="{ 'animate-spin': loading }" class="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>
    </div>

    <div v-if="loading" class="glass-card rounded-2xl p-8 text-center text-sm text-slate-500 dark:text-slate-400">
      Loading deliveries...
    </div>

    <EmptyState
      v-else-if="deliveries.length === 0"
      title="No outgoing deliveries yet"
      description="Configure a destination URL on any webhook endpoint to forward verified events asynchronously."
    />

    <div v-else class="glass-card overflow-hidden rounded-2xl p-4">
      <div class="overflow-x-auto">
        <table class="w-full text-left text-xs">
          <thead>
            <tr class="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
              <th class="pb-3 font-medium">Destination</th>
              <th class="pb-3 font-medium">Status</th>
              <th class="pb-3 font-medium">HTTP</th>
              <th class="pb-3 font-medium">Attempts</th>
              <th class="pb-3 font-medium">Type</th>
              <th class="pb-3 font-medium">Updated</th>
              <th class="pb-3 text-right font-medium">Actions</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-200/80 dark:divide-slate-800/60">
            <tr v-for="d in deliveries" :key="d.id" class="hf-row-hover transition">
              <td class="max-w-xs truncate py-3 pr-4 font-mono text-slate-800 dark:text-slate-200">
                {{ d.destination_url }}
              </td>
              <td class="py-3 pr-4"><StatusBadge :status="d.status" /></td>
              <td class="py-3 pr-4 font-mono text-slate-700 dark:text-slate-300">{{ d.last_http_status ?? "—" }}</td>
              <td class="py-3 pr-4 font-mono text-slate-700 dark:text-slate-300">
                {{ d.attempt_count }} / {{ d.max_attempts }}
              </td>
              <td class="py-3 pr-4">
                <span
                  :class="d.is_replay ? 'text-violet-600 dark:text-violet-300' : 'text-slate-500 dark:text-slate-400'"
                  class="text-xs font-semibold"
                >
                  {{ d.is_replay ? "Replay" : "Initial" }}
                </span>
              </td>
              <td class="py-3 pr-4 text-slate-500 dark:text-slate-400">{{ formatLocalDateTime(d.updated_at) }}</td>
              <td class="py-3 text-right">
                <div class="inline-flex items-center gap-2">
                  <button
                    v-if="d.status !== 'succeeded'"
                    type="button"
                    class="inline-flex items-center gap-1 rounded-lg border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 font-medium text-amber-700 hover:bg-amber-500/20 dark:text-amber-300"
                    @click="retryDelivery(d.id)"
                  >
                    <RotateCcw class="h-3 w-3" /> Retry
                  </button>
                  <button
                    type="button"
                    class="hf-btn-secondary inline-flex items-center gap-1 rounded-lg px-2.5 py-1"
                    @click="openDetail(d.id)"
                  >
                    <Eye class="h-3 w-3" /> Attempts
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <PaginationBar :page="page" :pages="pages" :total="total" @change="(p) => { page = p; loadDeliveries(); }" />
    </div>

    <!-- Attempt History Modal -->
    <Teleport to="body">
      <div
        v-if="selected"
        class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm"
      >
        <div class="hf-modal max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-2xl p-6">
          <div class="flex items-start justify-between border-b border-slate-200 pb-4 dark:border-slate-800">
            <div>
              <div class="flex items-center gap-2">
                <h3 class="text-lg font-bold text-slate-900 dark:text-white">Delivery Attempts</h3>
                <StatusBadge :status="selected.status" />
              </div>
              <p class="mt-1 font-mono text-xs text-slate-500 dark:text-slate-400">{{ selected.destination_url }}</p>
            </div>
            <div class="flex items-center gap-3">
              <button
                v-if="selected.status !== 'succeeded'"
                type="button"
                class="inline-flex items-center gap-1 rounded-xl bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-500"
                @click="retryDelivery(selected.id)"
              >
                <RotateCcw class="h-3.5 w-3.5" /> Retry Now
              </button>
              <button
                type="button"
                class="hf-btn-secondary rounded-lg px-2.5 py-1 text-xs"
                @click="selected = null"
              >
                Close
              </button>
            </div>
          </div>

          <div class="mt-5 space-y-4">
            <div
              v-for="att in selected.attempts"
              :key="att.id"
              class="hf-surface rounded-xl p-4 text-xs"
            >
              <div class="flex items-center justify-between">
                <span class="font-semibold text-slate-900 dark:text-white">
                  Attempt #{{ att.attempt_number }} —
                  <span :class="att.success ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'">
                    HTTP {{ att.response_status ?? "ERR" }}
                  </span>
                </span>
                <span class="font-mono text-slate-500 dark:text-slate-400">
                  {{ att.duration_ms }} ms · {{ formatLocalDateTime(att.attempted_at) }}
                </span>
              </div>
              <p v-if="att.error_message" class="mt-1.5 text-rose-600 dark:text-rose-300">{{ att.error_message }}</p>
              <div v-if="att.response_body" class="mt-3">
                <JsonViewer title="Response Body" :data="null" :raw-fallback="att.response_body" />
              </div>
            </div>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>
