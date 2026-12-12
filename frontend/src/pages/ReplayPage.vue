<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { RefreshCw } from "lucide-vue-next";
import { apiClient, extractErrorMessage } from "@/services/api";
import { useWorkspaceStore } from "@/stores/workspace";
import { useToastStore } from "@/stores/toast";
import type { DeliveryDetail, Endpoint, WebhookEvent, WebhookEventDetail } from "@/types/api";
import StatusBadge from "@/components/ui/StatusBadge.vue";
import JsonViewer from "@/components/ui/JsonViewer.vue";
import EmptyState from "@/components/ui/EmptyState.vue";
import { formatLocalDateTime } from "@/utils/date";

const workspaceStore = useWorkspaceStore();
const toastStore = useToastStore();

const events = ref<WebhookEvent[]>([]);
const endpoints = ref<Endpoint[]>([]);
const selectedId = ref("");
const detail = ref<WebhookEventDetail | null>(null);
const replays = ref<DeliveryDetail[]>([]);
const targetEndpointId = ref("");
const loading = ref(false);
const replaying = ref(false);

async function loadData() {
  const ws = workspaceStore.activeWorkspace;
  if (!ws) return;
  loading.value = true;
  try {
    const [evRes, epRes] = await Promise.all([
      apiClient.get("/events", {
        params: { workspace_id: ws.id, signature_valid: true, page: 1, page_size: 50 },
      }),
      apiClient.get("/endpoints", { params: { workspace_id: ws.id, page: 1, page_size: 100 } }),
    ]);
    events.value = evRes.data.items;
    endpoints.value = epRes.data.items;
    if (events.value.length > 0 && !selectedId.value) {
      await selectEvent(events.value[0].id);
    }
  } catch (err) {
    toastStore.error("Failed to load replay console", extractErrorMessage(err));
  } finally {
    loading.value = false;
  }
}

async function selectEvent(eventId: string) {
  selectedId.value = eventId;
  try {
    const [evRes, repRes] = await Promise.all([
      apiClient.get<WebhookEventDetail>(`/events/${eventId}`),
      apiClient.get<DeliveryDetail[]>(`/events/${eventId}/replays`),
    ]);
    detail.value = evRes.data;
    replays.value = repRes.data;
    targetEndpointId.value = evRes.data.endpoint_id;
  } catch (err) {
    toastStore.error("Failed to inspect event", extractErrorMessage(err));
  }
}

async function runReplay() {
  if (!detail.value || !targetEndpointId.value) return;
  replaying.value = true;
  try {
    await apiClient.post(`/events/${detail.value.id}/replay`, {
      destination_endpoint_id: targetEndpointId.value,
    });
    toastStore.success("Event replayed", "New replay delivery recorded.");
    await selectEvent(detail.value.id);
  } catch (err) {
    toastStore.error("Replay failed", extractErrorMessage(err));
  } finally {
    replaying.value = false;
  }
}

watch(() => workspaceStore.activeWorkspace?.id, () => {
  selectedId.value = "";
  detail.value = null;
  loadData();
});
onMounted(loadData);
</script>

<template>
  <div class="space-y-6">
    <div>
      <h1 class="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
        Event Replay Console
      </h1>
      <p class="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
        Select any verified event, inspect its original payload, replay to any workspace endpoint, and compare attempts.
      </p>
    </div>

    <EmptyState
      v-if="!loading && events.length === 0"
      title="No verified events available for replay"
      description="Only signature-verified events can be replayed. Ingest a valid signed webhook first."
    />

    <div v-else class="grid gap-6 lg:grid-cols-3">
      <!-- Event Selector List -->
      <div class="glass-card rounded-2xl p-4">
        <h2 class="text-xs font-semibold tracking-wider text-slate-500 uppercase dark:text-slate-400">
          Verified Events
        </h2>
        <div class="mt-3 max-h-[540px] space-y-2 overflow-y-auto pr-1">
          <button
            v-for="ev in events"
            :key="ev.id"
            type="button"
            :class="
              selectedId === ev.id
                ? 'border-cyan-500/50 bg-cyan-500/12'
                : 'border-slate-200 bg-slate-50 hover:bg-slate-100 dark:border-slate-800/80 dark:bg-slate-900/50 dark:hover:bg-slate-800/60'
            "
            class="w-full rounded-xl border p-3 text-left transition"
            @click="selectEvent(ev.id)"
          >
            <div class="flex items-center justify-between gap-2">
              <span class="truncate text-xs font-semibold text-slate-900 dark:text-white">{{ ev.event_type }}</span>
              <StatusBadge :status="ev.delivery_status" />
            </div>
            <p class="mt-1 font-mono text-[11px] text-slate-500 dark:text-slate-400">{{ ev.public_id }}</p>
          </button>
        </div>
      </div>

      <!-- Replay Controls & Comparison -->
      <div v-if="detail" class="space-y-5 lg:col-span-2">
        <div class="glass-card rounded-2xl p-5">
          <div class="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h3 class="text-base font-bold text-slate-900 dark:text-white">{{ detail.event_type }}</h3>
              <p class="font-mono text-xs text-slate-500 dark:text-slate-400">{{ detail.public_id }}</p>
            </div>
            <div class="flex flex-wrap items-center gap-2">
              <select v-model="targetEndpointId" class="hf-input rounded-xl px-3 py-2 text-xs">
                <option v-for="ep in endpoints" :key="ep.id" :value="ep.id">
                  {{ ep.name }}
                </option>
              </select>
              <button
                type="button"
                :disabled="replaying"
                class="hf-btn-primary inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold"
                @click="runReplay"
              >
                <RefreshCw :class="{ 'animate-spin': replaying }" class="h-3.5 w-3.5" />
                Trigger Replay
              </button>
            </div>
          </div>

          <div class="mt-4">
            <JsonViewer title="Original Event Payload" :data="detail.payload_json" :raw-fallback="detail.raw_body" />
          </div>
        </div>

        <div class="grid gap-4 md:grid-cols-2">
          <div class="glass-card rounded-2xl p-5">
            <h4 class="text-xs font-semibold tracking-wider text-slate-500 uppercase dark:text-slate-400">
              Original Deliveries
            </h4>
            <div
              v-if="detail.deliveries.filter((d) => !d.is_replay).length === 0"
              class="py-6 text-xs text-slate-500 dark:text-slate-400"
            >
              No initial delivery recorded.
            </div>
            <div
              v-for="d in detail.deliveries.filter((x) => !x.is_replay)"
              :key="d.id"
              class="hf-surface mt-3 rounded-xl p-3 text-xs"
            >
              <div class="flex items-center justify-between">
                <StatusBadge :status="d.status" />
                <span class="font-mono text-slate-600 dark:text-slate-400">HTTP {{ d.last_http_status ?? "ERR" }}</span>
              </div>
              <p class="mt-1.5 truncate font-mono text-[11px] text-slate-500 dark:text-slate-400">
                {{ d.destination_url }}
              </p>
            </div>
          </div>

          <div class="glass-card rounded-2xl p-5">
            <h4 class="text-xs font-semibold tracking-wider text-violet-700 uppercase dark:text-violet-300">
              Replay History ({{ replays.length }})
            </h4>
            <div v-if="replays.length === 0" class="py-6 text-xs text-slate-500 dark:text-slate-400">
              No replays executed yet for this event.
            </div>
            <div
              v-for="rep in replays"
              :key="rep.id"
              class="mt-3 rounded-xl border border-violet-500/25 bg-violet-500/10 p-3 text-xs"
            >
              <div class="flex items-center justify-between">
                <StatusBadge :status="rep.status" />
                <span class="font-mono text-slate-700 dark:text-slate-300">HTTP {{ rep.last_http_status ?? "ERR" }}</span>
              </div>
              <p class="mt-1.5 truncate font-mono text-[11px] text-slate-600 dark:text-slate-400">
                {{ rep.destination_url }}
              </p>
              <p class="mt-1 text-[11px] text-slate-500">{{ formatLocalDateTime(rep.created_at) }}</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
