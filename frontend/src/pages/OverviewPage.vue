<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { use } from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";
import { LineChart } from "echarts/charts";
import { GridComponent, LegendComponent, TooltipComponent } from "echarts/components";
import VChart from "vue-echarts";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Clock,
  RefreshCw,
  Webhook,
  XCircle,
} from "lucide-vue-next";
import { apiClient, extractErrorMessage } from "@/services/api";
import { useWorkspaceStore } from "@/stores/workspace";
import { useTheme } from "@/composables/useTheme";
import type { AnalyticsOverview, Endpoint, WebhookEvent } from "@/types/api";
import StatusBadge from "@/components/ui/StatusBadge.vue";
import { formatLocalDateTime, formatLocalTime } from "@/utils/date";

use([CanvasRenderer, LineChart, GridComponent, TooltipComponent, LegendComponent]);

const workspaceStore = useWorkspaceStore();
const { theme } = useTheme();
const loading = ref(false);
const error = ref("");
const analytics = ref<AnalyticsOverview | null>(null);
const recentEvents = ref<WebhookEvent[]>([]);
const endpoints = ref<Endpoint[]>([]);

async function loadOverview() {
  const ws = workspaceStore.activeWorkspace;
  if (!ws) return;
  loading.value = true;
  error.value = "";
  try {
    const [anRes, evRes, epRes] = await Promise.all([
      apiClient.get<AnalyticsOverview>("/analytics/overview", {
        params: { workspace_id: ws.id, days: 14 },
      }),
      apiClient.get("/events", { params: { workspace_id: ws.id, page: 1, page_size: 8 } }),
      apiClient.get("/endpoints", { params: { workspace_id: ws.id, page: 1, page_size: 6 } }),
    ]);
    analytics.value = anRes.data;
    recentEvents.value = evRes.data.items;
    endpoints.value = epRes.data.items;
  } catch (err) {
    error.value = extractErrorMessage(err);
  } finally {
    loading.value = false;
  }
}

const chartOption = computed(() => {
  const series = analytics.value?.events_over_time || [];
  const isDark = theme.value === "dark";
  const labelColor = isDark ? "#94a3b8" : "#475569";
  const splitColor = isDark ? "rgba(148,163,184,0.1)" : "rgba(15,23,42,0.08)";

  return {
    backgroundColor: "transparent",
    tooltip: { trigger: "axis" },
    legend: {
      data: ["Events", "Succeeded", "Failed"],
      textStyle: { color: labelColor },
    },
    grid: { left: 36, right: 20, top: 36, bottom: 28 },
    xAxis: {
      type: "category",
      data: series.map((p) => p.bucket),
      axisLine: { lineStyle: { color: splitColor } },
      axisLabel: { color: labelColor, fontSize: 11 },
    },
    yAxis: {
      type: "value",
      minInterval: 1,
      splitLine: { lineStyle: { color: splitColor } },
      axisLabel: { color: labelColor, fontSize: 11 },
    },
    series: [
      {
        name: "Events",
        type: "line",
        smooth: true,
        data: series.map((p) => p.events),
        itemStyle: { color: "#0ea5e9" },
        areaStyle: { color: isDark ? "rgba(56,189,248,0.14)" : "rgba(14,165,233,0.12)" },
      },
      {
        name: "Succeeded",
        type: "line",
        smooth: true,
        data: series.map((p) => p.succeeded),
        itemStyle: { color: "#10b981" },
      },
      {
        name: "Failed",
        type: "line",
        smooth: true,
        data: series.map((p) => p.failed),
        itemStyle: { color: "#f43f5e" },
      },
    ],
  };
});

watch(() => workspaceStore.activeWorkspace?.id, loadOverview);
onMounted(loadOverview);
</script>

<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">Overview</h1>
        <p class="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
          Real-time webhook ingestion, delivery reliability, and endpoint health.
        </p>
      </div>
      <div class="flex items-center gap-2.5">
        <RouterLink
          to="/endpoints"
          class="hf-btn-primary inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold"
        >
          Manage Endpoints
          <ArrowUpRight class="h-3.5 w-3.5" />
        </RouterLink>
        <button
          type="button"
          class="hf-btn-secondary inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-xs font-medium"
          @click="loadOverview"
        >
          <RefreshCw :class="{ 'animate-spin': loading }" class="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>
    </div>

    <div
      v-if="error"
      class="rounded-2xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-700 dark:text-rose-200"
    >
      {{ error }}
    </div>

    <!-- KPI Cards -->
    <div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
      <div class="glass-card rounded-2xl p-5">
        <div class="flex items-center justify-between text-xs font-medium text-slate-500 dark:text-slate-400">
          <span>Total Events</span>
          <span class="rounded-lg bg-sky-500/15 p-1.5 text-sky-600 dark:text-cyan-400">
            <Activity class="h-4 w-4" />
          </span>
        </div>
        <p class="mt-3 text-3xl font-bold tracking-tight text-slate-900 dark:text-white">
          {{ analytics?.total_events ?? 0 }}
        </p>
        <p class="mt-1 text-[11px] text-slate-500 dark:text-slate-400">Last 14 days</p>
      </div>

      <div class="glass-card rounded-2xl p-5">
        <div class="flex items-center justify-between text-xs font-medium text-slate-500 dark:text-slate-400">
          <span>Successful Deliveries</span>
          <span class="rounded-lg bg-emerald-500/15 p-1.5 text-emerald-600 dark:text-emerald-400">
            <CheckCircle2 class="h-4 w-4" />
          </span>
        </div>
        <p class="mt-3 text-3xl font-bold tracking-tight text-emerald-600 dark:text-emerald-300">
          {{ analytics?.successful_deliveries ?? 0 }}
        </p>
        <p class="mt-1 text-[11px] text-slate-500 dark:text-slate-400">HTTP 2xx confirmed</p>
      </div>

      <div class="glass-card rounded-2xl p-5">
        <div class="flex items-center justify-between text-xs font-medium text-slate-500 dark:text-slate-400">
          <span>Failed Deliveries</span>
          <span class="rounded-lg bg-rose-500/15 p-1.5 text-rose-600 dark:text-rose-400">
            <XCircle class="h-4 w-4" />
          </span>
        </div>
        <p class="mt-3 text-3xl font-bold tracking-tight text-rose-600 dark:text-rose-300">
          {{ analytics?.failed_deliveries ?? 0 }}
        </p>
        <p class="mt-1 text-[11px] text-slate-500 dark:text-slate-400">Failed & dead-letter</p>
      </div>

      <div class="glass-card rounded-2xl p-5">
        <div class="flex items-center justify-between text-xs font-medium text-slate-500 dark:text-slate-400">
          <span>Pending Retries</span>
          <span class="rounded-lg bg-amber-500/15 p-1.5 text-amber-600 dark:text-amber-400">
            <Clock class="h-4 w-4" />
          </span>
        </div>
        <p class="mt-3 text-3xl font-bold tracking-tight text-amber-600 dark:text-amber-300">
          {{ analytics?.pending_retries ?? 0 }}
        </p>
        <p class="mt-1 text-[11px] text-slate-500 dark:text-slate-400">Scheduled backoff</p>
      </div>

      <div class="glass-card rounded-2xl p-5">
        <div class="flex items-center justify-between text-xs font-medium text-slate-500 dark:text-slate-400">
          <span>Success Rate</span>
          <span class="rounded-lg bg-violet-500/15 p-1.5 text-violet-600 dark:text-violet-400">
            <Webhook class="h-4 w-4" />
          </span>
        </div>
        <p class="mt-3 text-3xl font-bold tracking-tight text-blue-600 dark:text-cyan-300">
          {{ analytics?.delivery_success_rate ?? 0 }}%
        </p>
        <p class="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
          Avg {{ analytics?.avg_response_time_ms ?? 0 }} ms latency
        </p>
      </div>
    </div>

    <!-- Chart + Endpoint Status -->
    <div class="grid gap-6 lg:grid-cols-3">
      <div class="glass-card min-w-0 rounded-2xl p-5 lg:col-span-2">
        <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Event Activity (14 Days)</h2>
        <div
          v-if="(analytics?.events_over_time.length ?? 0) === 0"
          class="py-16 text-center text-sm text-slate-500 dark:text-slate-400"
        >
          No webhook events recorded in this period yet.
        </div>
        <div v-else class="mt-3 h-72 w-full min-w-0 overflow-hidden">
          <VChart :option="chartOption" autoresize class="h-full w-full" />
        </div>
      </div>

      <div class="glass-card rounded-2xl p-5">
        <div class="flex items-center justify-between">
          <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Endpoint Status</h2>
          <RouterLink to="/endpoints" class="text-xs font-medium text-blue-600 hover:underline dark:text-cyan-400">
            Manage
          </RouterLink>
        </div>
        <div v-if="endpoints.length === 0" class="py-12 text-center text-xs text-slate-500 dark:text-slate-400">
          No endpoints configured yet.
        </div>
        <ul v-else class="mt-4 space-y-2.5">
          <li
            v-for="ep in endpoints"
            :key="ep.id"
            class="hf-surface flex items-center justify-between rounded-xl px-3.5 py-2.5"
          >
            <div class="min-w-0 pr-2">
              <p class="truncate text-sm font-medium text-slate-900 dark:text-slate-100">{{ ep.name }}</p>
              <p class="truncate font-mono text-[11px] text-slate-500 dark:text-slate-400">{{ ep.public_id }}</p>
            </div>
            <StatusBadge :status="ep.is_active ? 'active' : 'disabled'" />
          </li>
        </ul>
      </div>
    </div>

    <!-- Recent Events & Recent Errors -->
    <div class="grid gap-6 lg:grid-cols-2">
      <div class="glass-card rounded-2xl p-5">
        <div class="flex items-center justify-between">
          <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Recent Webhook Events</h2>
          <RouterLink to="/events" class="text-xs font-medium text-blue-600 hover:underline dark:text-cyan-400">
            View all
          </RouterLink>
        </div>
        <div v-if="recentEvents.length === 0" class="py-10 text-center text-xs text-slate-500 dark:text-slate-400">
          Send a signed POST request to an endpoint ingest URL to see events here.
        </div>
        <div v-else class="mt-4 overflow-x-auto">
          <table class="w-full text-left text-xs">
            <thead>
              <tr class="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                <th class="pb-2 font-medium">Event</th>
                <th class="pb-2 font-medium">Signature</th>
                <th class="pb-2 font-medium">Delivery</th>
                <th class="pb-2 font-medium">Received</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-200/80 dark:divide-slate-800/60">
              <tr v-for="ev in recentEvents" :key="ev.id">
                <td class="py-2.5 pr-3">
                  <p class="font-semibold text-slate-900 dark:text-slate-100">{{ ev.event_type }}</p>
                  <p class="font-mono text-[11px] text-slate-500 dark:text-slate-400">{{ ev.public_id }}</p>
                </td>
                <td class="py-2.5 pr-3">
                  <StatusBadge :status="ev.signature_valid ? 'valid' : 'invalid'" />
                </td>
                <td class="py-2.5 pr-3">
                  <StatusBadge :status="ev.delivery_status" />
                </td>
                <td class="py-2.5 text-slate-500 dark:text-slate-400">
                  {{ formatLocalTime(ev.received_at) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="glass-card rounded-2xl p-5">
        <div class="flex items-center gap-2">
          <AlertTriangle class="h-4 w-4 text-rose-500 dark:text-rose-400" />
          <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Recent Errors</h2>
        </div>
        <div
          v-if="(analytics?.recent_errors.length ?? 0) === 0"
          class="py-10 text-center text-xs text-slate-500 dark:text-slate-400"
        >
          No recent delivery errors. All destinations are healthy.
        </div>
        <ul v-else class="mt-4 space-y-2.5">
          <li
            v-for="errItem in analytics?.recent_errors"
            :key="errItem.delivery_id"
            class="rounded-xl border border-rose-500/25 bg-rose-500/10 p-3 text-xs"
          >
            <div class="flex items-center justify-between">
              <span class="font-mono font-semibold text-rose-700 dark:text-rose-300">
                HTTP {{ errItem.http_status ?? "ERR" }}
              </span>
              <span class="text-slate-500 dark:text-slate-400">
                {{ formatLocalDateTime(errItem.occurred_at) }}
              </span>
            </div>
            <p class="mt-1 text-slate-800 dark:text-slate-200">{{ errItem.error }}</p>
          </li>
        </ul>
      </div>
    </div>
  </div>
</template>
