<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { Eye, RefreshCw, Search, ShieldAlert, ShieldCheck } from "lucide-vue-next";
import { apiClient, extractErrorMessage } from "@/services/api";
import { useWorkspaceStore } from "@/stores/workspace";
import { useToastStore } from "@/stores/toast";
import type { Endpoint, WebhookEvent, WebhookEventDetail } from "@/types/api";
import StatusBadge from "@/components/ui/StatusBadge.vue";
import JsonViewer from "@/components/ui/JsonViewer.vue";
import EmptyState from "@/components/ui/EmptyState.vue";
import PaginationBar from "@/components/ui/PaginationBar.vue";
import { formatLocalDateTime } from "@/utils/date";

const route = useRoute();
const workspaceStore = useWorkspaceStore();
const toastStore = useToastStore();

const events = ref<WebhookEvent[]>([]);
const endpoints = ref<Endpoint[]>([]);
const selectedEvent = ref<WebhookEventDetail | null>(null);
const loading = ref(false);
const page = ref(1);
const pages = ref(1);
const total = ref(0);

const search = ref(typeof route.query.search === "string" ? route.query.search : "");
const endpointFilter = ref("");
const statusFilter = ref("");
const sigFilter = ref("");

const replayTargetEndpointId = ref("");
const replaying = ref(false);

async function loadEvents() {
  const ws = workspaceStore.activeWorkspace;
  if (!ws) return;
  loading.value = true;
  try {
    const params: Record<string, unknown> = {
      workspace_id: ws.id,
      page: page.value,
      page_size: 15,
    };
    if (search.value.trim()) params.search = search.value.trim();
    if (endpointFilter.value) params.endpoint_id = endpointFilter.value;
    if (statusFilter.value) params.delivery_status = statusFilter.value;
    if (sigFilter.value !== "") params.signature_valid = sigFilter.value === "true";

    const [evRes, epRes] = await Promise.all([
      apiClient.get("/events", { params }),
      apiClient.get("/endpoints", { params: { workspace_id: ws.id, page: 1, page_size: 100 } }),
    ]);
    events.value = evRes.data.items;
    total.value = evRes.data.total;
    pages.value = evRes.data.pages;
    endpoints.value = epRes.data.items;
  } catch (err) {
    toastStore.error("Failed to load events", extractErrorMessage(err));
  } finally {
    loading.value = false;
  }
}

async function inspectEvent(ev: WebhookEvent) {
  try {
    const { data } = await apiClient.get<WebhookEventDetail>(`/events/${ev.id}`);
    selectedEvent.value = data;
    replayTargetEndpointId.value = data.endpoint_id;
  } catch (err) {
    toastStore.error("Failed to load event details", extractErrorMessage(err));
  }
}

async function triggerReplay() {
  if (!selectedEvent.value) return;
  replaying.value = true;
  try {
    await apiClient.post(`/events/${selectedEvent.value.id}/replay`, {
      destination_endpoint_id: replayTargetEndpointId.value || null,
    });
    toastStore.success("Replay queued", "A new delivery record has been created.");
    await inspectEvent(selectedEvent.value);
    await loadEvents();
  } catch (err) {
    toastStore.error("Replay failed", extractErrorMessage(err));
  } finally {
    replaying.value = false;
  }
}

watch(() => workspaceStore.activeWorkspace?.id, () => {
  page.value = 1;
  loadEvents();
});
onMounted(loadEvents);
</script>

<template>
  <div class="space-y-6">
    <div>
      <h1 class="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">Webhook Events</h1>
      <p class="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
        Inspect raw payloads, sanitized headers, signature validation, and replay history.
      </p>
    </div>

    <!-- Filters -->
    <div class="glass-card grid gap-3 rounded-2xl p-4 sm:grid-cols-2 lg:grid-cols-5">
      <div class="relative lg:col-span-2">
        <Search class="absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
        <input
          v-model="search"
          type="search"
          placeholder="Search event ID, type, payload..."
          class="hf-input w-full rounded-xl py-2 pr-3 pl-9 text-xs"
          @keyup.enter="page = 1; loadEvents()"
        />
      </div>
      <select
        v-model="endpointFilter"
        class="hf-input rounded-xl px-3 py-2 text-xs"
        @change="page = 1; loadEvents()"
      >
        <option value="">All Endpoints</option>
        <option v-for="ep in endpoints" :key="ep.id" :value="ep.id">{{ ep.name }}</option>
      </select>
      <select
        v-model="statusFilter"
        class="hf-input rounded-xl px-3 py-2 text-xs"
        @change="page = 1; loadEvents()"
      >
        <option value="">All Delivery Statuses</option>
        <option value="delivered">Delivered</option>
        <option value="retrying">Retrying</option>
        <option value="failed">Failed</option>
        <option value="dead_letter">Dead Letter</option>
        <option value="skipped">Skipped</option>
      </select>
      <select
        v-model="sigFilter"
        class="hf-input rounded-xl px-3 py-2 text-xs"
        @change="page = 1; loadEvents()"
      >
        <option value="">All Signatures</option>
        <option value="true">Valid Signature</option>
        <option value="false">Rejected Signature</option>
      </select>
    </div>

    <div v-if="loading" class="glass-card rounded-2xl p-8 text-center text-sm text-slate-500 dark:text-slate-400">
      Loading events...
    </div>

    <EmptyState
      v-else-if="events.length === 0"
      title="No matching webhook events"
      description="Try adjusting your filters or send a signed webhook event to one of your endpoints."
    />

    <div v-else class="glass-card overflow-hidden rounded-2xl p-4">
      <div class="overflow-x-auto">
        <table class="w-full text-left text-xs">
          <thead>
            <tr class="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
              <th class="pb-3 font-medium">Event Type / ID</th>
              <th class="pb-3 font-medium">Signature</th>
              <th class="pb-3 font-medium">Processing</th>
              <th class="pb-3 font-medium">Delivery</th>
              <th class="pb-3 font-medium">Size</th>
              <th class="pb-3 font-medium">Received</th>
              <th class="pb-3 text-right font-medium">Inspect</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-200/80 dark:divide-slate-800/60">
            <tr
              v-for="ev in events"
              :key="ev.id"
              class="hf-row-hover cursor-pointer transition"
              @click="inspectEvent(ev)"
            >
              <td class="py-3 pr-4">
                <p class="font-semibold text-slate-900 dark:text-slate-100">{{ ev.event_type }}</p>
                <p class="font-mono text-[11px] text-slate-500 dark:text-slate-400">{{ ev.public_id }}</p>
              </td>
              <td class="py-3 pr-4">
                <span
                  :class="ev.signature_valid ? 'text-emerald-600 dark:text-emerald-300' : 'text-rose-600 dark:text-rose-300'"
                  class="inline-flex items-center gap-1 font-semibold"
                >
                  <ShieldCheck v-if="ev.signature_valid" class="h-3.5 w-3.5" />
                  <ShieldAlert v-else class="h-3.5 w-3.5" />
                  {{ ev.signature_valid ? "Verified" : "Rejected" }}
                </span>
              </td>
              <td class="py-3 pr-4"><StatusBadge :status="ev.processing_status" /></td>
              <td class="py-3 pr-4"><StatusBadge :status="ev.delivery_status" /></td>
              <td class="py-3 pr-4 font-mono text-slate-600 dark:text-slate-400">{{ ev.payload_size_bytes }} B</td>
              <td class="py-3 pr-4 text-slate-500 dark:text-slate-400">{{ formatLocalDateTime(ev.received_at) }}</td>
              <td class="py-3 text-right">
                <button
                  type="button"
                  class="hf-btn-secondary inline-flex items-center gap-1 rounded-lg px-2.5 py-1"
                >
                  <Eye class="h-3.5 w-3.5" /> Inspect
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <PaginationBar :page="page" :pages="pages" :total="total" @change="(p) => { page = p; loadEvents(); }" />
    </div>

    <!-- Event Inspector Modal -->
    <Teleport to="body">
      <div
        v-if="selectedEvent"
        class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm"
      >
        <div class="hf-modal max-h-[90vh] w-full max-w-4xl overflow-y-auto rounded-2xl p-6">
          <div class="flex flex-wrap items-start justify-between gap-4 border-b border-slate-200 pb-4 dark:border-slate-800">
            <div>
              <div class="flex flex-wrap items-center gap-2.5">
                <h3 class="text-lg font-bold text-slate-900 dark:text-white">{{ selectedEvent.event_type }}</h3>
                <StatusBadge :status="selectedEvent.signature_valid ? 'verified' : 'rejected'" />
                <StatusBadge :status="selectedEvent.delivery_status" />
              </div>
              <p class="mt-1 font-mono text-xs text-slate-500 dark:text-slate-400">
                {{ selectedEvent.public_id }} · {{ formatLocalDateTime(selectedEvent.received_at) }}
              </p>
              <p v-if="selectedEvent.signature_error" class="mt-1 text-xs text-rose-600 dark:text-rose-300">
                Signature Error: {{ selectedEvent.signature_error }}
              </p>
            </div>
            <button
              type="button"
              class="hf-btn-secondary rounded-lg px-2.5 py-1 text-xs"
              @click="selectedEvent = null"
            >
              Close
            </button>
          </div>

          <div class="mt-5 grid gap-5 lg:grid-cols-2">
            <JsonViewer
              title="Payload JSON"
              :data="selectedEvent.payload_json"
              :raw-fallback="selectedEvent.raw_body"
            />
            <JsonViewer title="Captured Headers (Sanitized)" :data="selectedEvent.headers" />
          </div>

          <!-- Replay Bar -->
          <div
            v-if="selectedEvent.signature_valid"
            class="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-cyan-500/30 bg-cyan-500/10 p-4"
          >
            <div>
              <p class="text-xs font-semibold text-cyan-800 dark:text-cyan-200">Replay This Event</p>
              <p class="text-[11px] text-slate-600 dark:text-slate-400">
                Creates a new delivery record referencing this original event.
              </p>
            </div>
            <div class="flex flex-wrap items-center gap-2">
              <select
                v-model="replayTargetEndpointId"
                class="hf-input rounded-xl px-3 py-1.5 text-xs"
              >
                <option v-for="ep in endpoints" :key="ep.id" :value="ep.id">
                  {{ ep.name }} {{ ep.destination_url ? "" : "(no destination)" }}
                </option>
              </select>
              <button
                type="button"
                :disabled="replaying"
                class="hf-btn-primary inline-flex items-center gap-1.5 rounded-xl px-4 py-1.5 text-xs font-semibold"
                @click="triggerReplay"
              >
                <RefreshCw :class="{ 'animate-spin': replaying }" class="h-3.5 w-3.5" />
                Replay Event
              </button>
            </div>
          </div>

          <!-- Delivery & Replay Attempts -->
          <div class="mt-5">
            <h4 class="text-sm font-semibold text-slate-900 dark:text-white">Delivery & Replay History</h4>
            <p v-if="selectedEvent.deliveries.length === 0" class="mt-2 text-xs text-slate-500 dark:text-slate-400">
              No outgoing deliveries recorded for this event.
            </p>
            <div v-else class="mt-3 space-y-3">
              <div
                v-for="del in selectedEvent.deliveries"
                :key="del.id"
                class="hf-surface rounded-xl p-4 text-xs"
              >
                <div class="flex flex-wrap items-center justify-between gap-2">
                  <div class="flex items-center gap-2">
                    <StatusBadge :status="del.status" />
                    <span
                      v-if="del.is_replay"
                      class="rounded bg-violet-500/20 px-2 py-0.5 text-[11px] font-medium text-violet-700 dark:text-violet-300"
                    >
                      Replay
                    </span>
                    <code class="text-slate-700 dark:text-slate-300">{{ del.destination_url }}</code>
                  </div>
                  <span class="text-slate-500 dark:text-slate-400">
                    Attempts: {{ del.attempt_count }} / {{ del.max_attempts }}
                  </span>
                </div>

                <div v-if="del.attempts.length" class="mt-3 space-y-1.5 border-t border-slate-200 pt-2 dark:border-slate-800">
                  <div
                    v-for="att in del.attempts"
                    :key="att.id"
                    class="flex items-center justify-between text-[11px]"
                  >
                    <span>
                      Attempt #{{ att.attempt_number }} —
                      <strong :class="att.success ? 'text-emerald-600 dark:text-emerald-300' : 'text-rose-600 dark:text-rose-300'">
                        HTTP {{ att.response_status ?? "ERR" }}
                      </strong>
                      <span v-if="att.error_message" class="ml-2 text-slate-500 dark:text-slate-400">
                        ({{ att.error_message }})
                      </span>
                    </span>
                    <span class="font-mono text-slate-500">{{ att.duration_ms }} ms</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>
