<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import axios from "axios";
import {
  Check,
  Copy,
  KeyRound,
  Pencil,
  Play,
  Plus,
  RefreshCw,
  ShieldCheck,
  Terminal,
  Trash2,
} from "lucide-vue-next";
import { apiClient, extractErrorMessage } from "@/services/api";
import { useWorkspaceStore } from "@/stores/workspace";
import { useToastStore } from "@/stores/toast";
import type {
  Endpoint,
  EndpointCreateResponse,
  SecretRotateResponse,
  SignedTestCurlResponse,
} from "@/types/api";
import StatusBadge from "@/components/ui/StatusBadge.vue";
import EmptyState from "@/components/ui/EmptyState.vue";
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue";

const workspaceStore = useWorkspaceStore();
const toastStore = useToastStore();

const endpoints = ref<Endpoint[]>([]);
const loading = ref(false);
const showEndpointModal = ref(false);
const editingEndpoint = ref<Endpoint | null>(null);
const revealedSecret = ref<string | null>(null);
const secretCopied = ref(false);

const formName = ref("");
const formDescription = ref("");
const formDestination = ref("");
const formRequireTs = ref(false);
const formMaxRetries = ref(5);

const deleteTarget = ref<Endpoint | null>(null);
const rotateTarget = ref<Endpoint | null>(null);

const devEndpoint = ref<Endpoint | null>(null);
const testPayloadText = ref('{\n  "event": "payment.success",\n  "amount": 4900,\n  "currency": "USD"\n}');
const curlResult = ref<SignedTestCurlResponse | null>(null);
const testResponse = ref<{ status: number; body: unknown } | null>(null);
const runningTest = ref(false);

async function loadEndpoints() {
  const ws = workspaceStore.activeWorkspace;
  if (!ws) return;
  loading.value = true;
  try {
    const { data } = await apiClient.get("/endpoints", {
      params: { workspace_id: ws.id, page: 1, page_size: 50 },
    });
    endpoints.value = data.items;
  } catch (err) {
    toastStore.error("Failed to load endpoints", extractErrorMessage(err));
  } finally {
    loading.value = false;
  }
}

function openCreateModal() {
  editingEndpoint.value = null;
  formName.value = "";
  formDescription.value = "";
  formDestination.value = "";
  formRequireTs.value = false;
  formMaxRetries.value = 5;
  showEndpointModal.value = true;
}

function openEditModal(ep: Endpoint) {
  editingEndpoint.value = ep;
  formName.value = ep.name;
  formDescription.value = ep.description || "";
  formDestination.value = ep.destination_url || "";
  formRequireTs.value = ep.require_timestamp;
  formMaxRetries.value = ep.max_retries;
  showEndpointModal.value = true;
}

async function saveEndpoint() {
  const ws = workspaceStore.activeWorkspace;
  if (!ws) return;
  try {
    if (editingEndpoint.value) {
      await apiClient.patch(`/endpoints/${editingEndpoint.value.id}`, {
        name: formName.value,
        description: formDescription.value || null,
        destination_url: formDestination.value || null,
        require_timestamp: formRequireTs.value,
        max_retries: formMaxRetries.value,
      });
      toastStore.success("Endpoint updated");
    } else {
      const { data } = await apiClient.post<EndpointCreateResponse>("/endpoints", {
        workspace_id: ws.id,
        name: formName.value,
        description: formDescription.value || null,
        destination_url: formDestination.value || null,
        require_timestamp: formRequireTs.value,
        max_retries: formMaxRetries.value,
      });
      revealedSecret.value = data.signing_secret;
      toastStore.success("Endpoint created", "Copy your signing secret now—it will not be shown again.");
    }
    showEndpointModal.value = false;
    editingEndpoint.value = null;
    await loadEndpoints();
  } catch (err) {
    toastStore.error(
      editingEndpoint.value ? "Could not update endpoint" : "Could not create endpoint",
      extractErrorMessage(err),
    );
  }
}

async function toggleActive(ep: Endpoint) {
  try {
    await apiClient.patch(`/endpoints/${ep.id}`, { is_active: !ep.is_active });
    ep.is_active = !ep.is_active;
    toastStore.success(ep.is_active ? "Endpoint enabled" : "Endpoint disabled");
  } catch (err) {
    toastStore.error("Update failed", extractErrorMessage(err));
  }
}

async function confirmRotateSecret() {
  if (!rotateTarget.value) return;
  try {
    const { data } = await apiClient.post<SecretRotateResponse>(
      `/endpoints/${rotateTarget.value.id}/rotate-secret`,
    );
    revealedSecret.value = data.signing_secret;
    toastStore.success("Signing secret rotated", `Version ${data.secret_version} is now active.`);
    await loadEndpoints();
  } catch (err) {
    toastStore.error("Secret rotation failed", extractErrorMessage(err));
  } finally {
    rotateTarget.value = null;
  }
}

async function confirmDeleteEndpoint() {
  if (!deleteTarget.value) return;
  try {
    await apiClient.delete(`/endpoints/${deleteTarget.value.id}`);
    toastStore.success("Endpoint deleted");
    await loadEndpoints();
  } catch (err) {
    toastStore.error("Delete failed", extractErrorMessage(err));
  } finally {
    deleteTarget.value = null;
  }
}

async function copyString(val: string, label: string) {
  await navigator.clipboard.writeText(val);
  toastStore.info("Copied", `${label} copied to clipboard.`);
}

async function copyRevealedSecret() {
  if (!revealedSecret.value) return;
  await navigator.clipboard.writeText(revealedSecret.value);
  secretCopied.value = true;
  setTimeout(() => {
    secretCopied.value = false;
  }, 2000);
}

async function openDevTools(ep: Endpoint) {
  devEndpoint.value = ep;
  testResponse.value = null;
  await generateSignedCurl();
}

async function generateSignedCurl() {
  if (!devEndpoint.value) return;
  try {
    const parsed = JSON.parse(testPayloadText.value);
    const { data } = await apiClient.post<SignedTestCurlResponse>(
      `/endpoints/${devEndpoint.value.id}/signed-curl`,
      { payload: parsed, include_timestamp: true },
    );
    curlResult.value = data;
  } catch (err) {
    toastStore.error("Invalid payload or cURL generation failed", extractErrorMessage(err));
  }
}

async function sendTestWebhook() {
  if (!devEndpoint.value) return;
  runningTest.value = true;
  try {
    await generateSignedCurl();
    if (!curlResult.value) return;
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      "X-HookForge-Signature": curlResult.value.signature,
    };
    if (curlResult.value.timestamp !== null) {
      headers["X-HookForge-Timestamp"] = String(curlResult.value.timestamp);
    }
    const resp = await axios.post(
      `/api/v1/ingest/${devEndpoint.value.public_id}`,
      curlResult.value.payload_json,
      { headers, validateStatus: () => true },
    );
    testResponse.value = { status: resp.status, body: resp.data };
    toastStore.success("Test webhook sent", `Ingest returned HTTP ${resp.status}`);
  } catch (err) {
    toastStore.error("Test webhook failed", extractErrorMessage(err));
  } finally {
    runningTest.value = false;
  }
}

watch(() => workspaceStore.activeWorkspace?.id, loadEndpoints);
onMounted(loadEndpoints);
</script>

<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">Webhook Endpoints</h1>
        <p class="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
          Create ingestion URLs, rotate HMAC-SHA256 secrets, and test signed payloads.
        </p>
      </div>
      <button
        type="button"
        class="hf-btn-primary inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold"
        @click="openCreateModal"
      >
        <Plus class="h-4 w-4" />
        New Endpoint
      </button>
    </div>

    <div v-if="loading" class="glass-card rounded-2xl p-8 text-center text-sm text-slate-500 dark:text-slate-400">
      Loading endpoints...
    </div>

    <EmptyState
      v-else-if="endpoints.length === 0"
      title="No webhook endpoints yet"
      description="Create your first endpoint to generate an ingest URL and cryptographically secure HMAC-SHA256 signing secret."
    >
      <template #action>
        <button
          type="button"
          class="hf-btn-primary rounded-xl px-4 py-2 text-sm font-semibold"
          @click="openCreateModal"
        >
          Create Endpoint
        </button>
      </template>
    </EmptyState>

    <div v-else class="grid gap-4">
      <div v-for="ep in endpoints" :key="ep.id" class="glass-card rounded-2xl p-5">
        <div class="flex flex-wrap items-start justify-between gap-4">
          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-2.5">
              <h3 class="text-base font-semibold text-slate-900 dark:text-white">{{ ep.name }}</h3>
              <StatusBadge :status="ep.is_active ? 'active' : 'disabled'" />
              <span
                v-if="ep.require_timestamp"
                class="inline-flex items-center gap-1 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-0.5 text-[11px] font-medium text-cyan-700 dark:text-cyan-300"
              >
                <ShieldCheck class="h-3 w-3" />
                Timestamped
              </span>
            </div>
            <p v-if="ep.description" class="mt-1 text-xs text-slate-600 dark:text-slate-400">{{ ep.description }}</p>

            <div class="mt-3 flex flex-wrap items-center gap-2">
              <code
                class="rounded-lg border border-slate-200 bg-slate-100 px-2.5 py-1 text-xs text-blue-700 dark:border-slate-800 dark:bg-slate-950/80 dark:text-cyan-300"
              >
                {{ ep.ingest_url }}
              </code>
              <button
                type="button"
                class="hf-btn-secondary rounded-lg p-1.5"
                title="Copy ingest URL"
                @click="copyString(ep.ingest_url, 'Ingest URL')"
              >
                <Copy class="h-3.5 w-3.5" />
              </button>
            </div>

            <div class="mt-3 flex flex-wrap gap-4 text-xs text-slate-600 dark:text-slate-400">
              <span>
                Secret:
                <code class="font-semibold text-slate-800 dark:text-slate-200">{{ ep.secret_hint || "****" }}</code>
                (v{{ ep.secret_version || 1 }})
              </span>
              <span>
                Retries:
                <strong class="text-slate-800 dark:text-slate-200">{{ ep.max_retries }}</strong>
              </span>
              <span v-if="ep.destination_url" class="truncate">
                Destination:
                <code class="text-slate-800 dark:text-slate-200">{{ ep.destination_url }}</code>
              </span>
              <span v-else class="text-slate-500">No outgoing destination configured (inspect-only)</span>
            </div>
          </div>

          <div class="flex flex-wrap items-center gap-2">
            <button
              type="button"
              class="inline-flex items-center gap-1.5 rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-3 py-1.5 text-xs font-semibold text-cyan-700 hover:bg-cyan-500/20 dark:text-cyan-300"
              @click="openDevTools(ep)"
            >
              <Terminal class="h-3.5 w-3.5" />
              cURL & Test
            </button>
            <button
              type="button"
              class="hf-btn-secondary inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium"
              @click="openEditModal(ep)"
            >
              <Pencil class="h-3.5 w-3.5" />
              Edit
            </button>
            <button
              type="button"
              class="hf-btn-secondary inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium"
              @click="rotateTarget = ep"
            >
              <KeyRound class="h-3.5 w-3.5" />
              Rotate Secret
            </button>
            <button
              type="button"
              class="hf-btn-secondary rounded-xl px-3 py-1.5 text-xs font-medium"
              @click="toggleActive(ep)"
            >
              {{ ep.is_active ? "Disable" : "Enable" }}
            </button>
            <button
              type="button"
              class="rounded-xl border border-rose-500/30 p-1.5 text-rose-600 hover:bg-rose-500/15 dark:text-rose-400"
              title="Delete endpoint"
              @click="deleteTarget = ep"
            >
              <Trash2 class="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Create / Edit Endpoint Modal -->
    <Teleport to="body">
      <div
        v-if="showEndpointModal"
        class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-4 backdrop-blur-sm"
      >
        <form class="hf-modal w-full max-w-lg rounded-2xl p-6" @submit.prevent="saveEndpoint">
          <h3 class="text-lg font-semibold text-slate-900 dark:text-white">
            {{ editingEndpoint ? "Edit Webhook Endpoint" : "Create Webhook Endpoint" }}
          </h3>
          <div class="mt-4 space-y-4">
            <div>
              <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Endpoint Name</label>
              <input
                v-model="formName"
                type="text"
                required
                minlength="2"
                placeholder="Stripe Billing Events"
                class="hf-input mt-1 w-full rounded-xl px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Description (optional)
              </label>
              <input
                v-model="formDescription"
                type="text"
                placeholder="Handles invoice.paid and charge.failed"
                class="hf-input mt-1 w-full rounded-xl px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Outgoing Destination URL (optional, SSRF-protected)
              </label>
              <input
                v-model="formDestination"
                type="url"
                placeholder="https://api.yourdomain.com/webhooks/hookforge"
                class="hf-input mt-1 w-full rounded-xl px-3.5 py-2 text-sm"
              />
            </div>
            <div class="grid grid-cols-2 gap-4">
              <div>
                <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Max Retries</label>
                <input
                  v-model.number="formMaxRetries"
                  type="number"
                  min="0"
                  max="10"
                  class="hf-input mt-1 w-full rounded-xl px-3.5 py-2 text-sm"
                />
              </div>
              <label class="flex items-center gap-2 pt-6 text-xs text-slate-700 dark:text-slate-300">
                <input v-model="formRequireTs" type="checkbox" class="rounded border-slate-400" />
                Require timestamp protection
              </label>
            </div>
          </div>
          <div class="mt-6 flex justify-end gap-3">
            <button
              type="button"
              class="hf-btn-secondary rounded-xl px-4 py-2 text-sm font-medium"
              @click="showEndpointModal = false"
            >
              Cancel
            </button>
            <button
              type="submit"
              class="hf-btn-primary rounded-xl px-4 py-2 text-sm font-semibold"
            >
              {{ editingEndpoint ? "Save Changes" : "Create Endpoint" }}
            </button>
          </div>
        </form>
      </div>
    </Teleport>

    <!-- One-Time Secret Reveal Modal -->
    <Teleport to="body">
      <div
        v-if="revealedSecret"
        class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm"
      >
        <div class="hf-modal w-full max-w-lg rounded-2xl p-6">
          <h3 class="text-lg font-semibold text-slate-900 dark:text-white">Save Your Signing Secret</h3>
          <p class="mt-1 text-xs font-medium text-amber-600 dark:text-amber-300">
            This secret is stored envelope-encrypted and will NEVER be displayed again.
          </p>
          <div class="mt-4 flex items-center gap-2 rounded-xl border border-cyan-500/30 bg-slate-950 p-3">
            <code class="flex-1 break-all font-mono text-xs text-cyan-300">{{ revealedSecret }}</code>
            <button
              type="button"
              class="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-700"
              @click="copyRevealedSecret"
            >
              <Check v-if="secretCopied" class="inline h-3.5 w-3.5 text-emerald-400" />
              <Copy v-else class="inline h-3.5 w-3.5" />
              {{ secretCopied ? "Copied" : "Copy" }}
            </button>
          </div>
          <div class="mt-6 flex justify-end">
            <button
              type="button"
              class="hf-btn-primary rounded-xl px-4 py-2 text-sm font-semibold"
              @click="revealedSecret = null"
            >
              I've Saved It
            </button>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- Developer Tools / cURL & Test Webhook Modal -->
    <Teleport to="body">
      <div
        v-if="devEndpoint"
        class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm"
      >
        <div class="hf-modal max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl p-6">
          <div class="flex items-center justify-between">
            <div>
              <h3 class="text-lg font-semibold text-slate-900 dark:text-white">
                Developer Tools — {{ devEndpoint.name }}
              </h3>
              <p class="text-xs text-slate-500 dark:text-slate-400">
                Generate signed cURL commands or fire a live test webhook into ingestion.
              </p>
            </div>
            <button
              type="button"
              class="hf-btn-secondary rounded-lg px-2.5 py-1 text-xs"
              @click="devEndpoint = null"
            >
              Close
            </button>
          </div>

          <div class="mt-4 space-y-4">
            <div>
              <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Sample JSON Payload
              </label>
              <textarea
                v-model="testPayloadText"
                rows="5"
                class="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 p-3 font-mono text-xs text-cyan-200 focus:border-cyan-500 focus:outline-none"
              />
            </div>

            <div class="flex flex-wrap gap-3">
              <button
                type="button"
                class="hf-btn-secondary inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-medium"
                @click="generateSignedCurl"
              >
                <RefreshCw class="h-3.5 w-3.5" />
                Regenerate Signature
              </button>
              <button
                type="button"
                :disabled="runningTest"
                class="hf-btn-primary inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold"
                @click="sendTestWebhook"
              >
                <Play class="h-3.5 w-3.5" />
                {{ runningTest ? "Sending..." : "Test Webhook Now" }}
              </button>
            </div>

            <div v-if="curlResult" class="rounded-xl border border-slate-800 bg-slate-950 p-3.5">
              <div class="flex items-center justify-between">
                <span class="text-xs font-semibold text-slate-400 uppercase">Ready-to-Use cURL</span>
                <button
                  type="button"
                  class="inline-flex items-center gap-1 text-xs text-cyan-400 hover:text-cyan-300"
                  @click="copyString(curlResult.curl_command, 'cURL command')"
                >
                  <Copy class="h-3.5 w-3.5" /> Copy cURL
                </button>
              </div>
              <pre class="mt-2 overflow-x-auto font-mono text-xs text-emerald-300">{{ curlResult.curl_command }}</pre>
            </div>

            <div v-if="testResponse" class="rounded-xl border border-slate-800 bg-slate-950 p-3.5">
              <p class="text-xs font-semibold text-slate-200">
                Ingest Response (HTTP {{ testResponse.status }})
              </p>
              <pre class="mt-2 overflow-x-auto font-mono text-xs text-cyan-200">{{ JSON.stringify(testResponse.body, null, 2) }}</pre>
            </div>
          </div>
        </div>
      </div>
    </Teleport>

    <ConfirmDialog
      :open="Boolean(rotateTarget)"
      title="Rotate Signing Secret?"
      description="Rotating immediately invalidates the previous signing secret for incoming webhooks."
      confirm-label="Rotate Secret"
      @cancel="rotateTarget = null"
      @confirm="confirmRotateSecret"
    />

    <ConfirmDialog
      :open="Boolean(deleteTarget)"
      title="Delete Endpoint?"
      :description="`Soft-delete '${deleteTarget?.name}'. Incoming webhooks to this URL will be rejected.`"
      confirm-label="Delete"
      destructive
      @cancel="deleteTarget = null"
      @confirm="confirmDeleteEndpoint"
    />
  </div>
</template>
