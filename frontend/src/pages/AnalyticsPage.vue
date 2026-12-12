<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { use } from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";
import { BarChart, LineChart } from "echarts/charts";
import { GridComponent, LegendComponent, TooltipComponent } from "echarts/components";
import VChart from "vue-echarts";
import { apiClient, extractErrorMessage } from "@/services/api";
import { useWorkspaceStore } from "@/stores/workspace";
import { useToastStore } from "@/stores/toast";
import { useTheme } from "@/composables/useTheme";
import type { AnalyticsOverview } from "@/types/api";

use([CanvasRenderer, LineChart, BarChart, GridComponent, TooltipComponent, LegendComponent]);

const workspaceStore = useWorkspaceStore();
const toastStore = useToastStore();
const { theme } = useTheme();

const days = ref(7);
const loading = ref(false);
const stats = ref<AnalyticsOverview | null>(null);

async function loadAnalytics() {
  const ws = workspaceStore.activeWorkspace;
  if (!ws) return;
  loading.value = true;
  try {
    const { data } = await apiClient.get<AnalyticsOverview>("/analytics/overview", {
      params: { workspace_id: ws.id, days: days.value },
    });
    stats.value = data;
  } catch (err) {
    toastStore.error("Failed to load analytics", extractErrorMessage(err));
  } finally {
    loading.value = false;
  }
}

const timelineOption = computed(() => {
  const pts = stats.value?.events_over_time || [];
  const isDark = theme.value === "dark";
  const labelColor = isDark ? "#94a3b8" : "#475569";
  const splitColor = isDark ? "rgba(148,163,184,0.1)" : "rgba(15,23,42,0.08)";

  return {
    backgroundColor: "transparent",
    tooltip: { trigger: "axis" },
    legend: { data: ["Events", "Succeeded", "Failed"], textStyle: { color: labelColor } },
    grid: { left: 40, right: 20, top: 36, bottom: 28 },
    xAxis: {
      type: "category",
      data: pts.map((p) => p.bucket),
      axisLabel: { color: labelColor, fontSize: 11 },
    },
    yAxis: {
      type: "value",
      minInterval: 1,
      splitLine: { lineStyle: { color: splitColor } },
      axisLabel: { color: labelColor, fontSize: 11 },
    },
    series: [
      { name: "Events", type: "line", smooth: true, data: pts.map((p) => p.events), itemStyle: { color: "#0ea5e9" } },
      { name: "Succeeded", type: "line", smooth: true, data: pts.map((p) => p.succeeded), itemStyle: { color: "#10b981" } },
      { name: "Failed", type: "line", smooth: true, data: pts.map((p) => p.failed), itemStyle: { color: "#f43f5e" } },
    ],
  };
});

const distOption = computed(() => {
  const dist = stats.value?.response_distribution || [];
  const isDark = theme.value === "dark";
  const labelColor = isDark ? "#94a3b8" : "#475569";
  const splitColor = isDark ? "rgba(148,163,184,0.1)" : "rgba(15,23,42,0.08)";

  return {
    backgroundColor: "transparent",
    tooltip: { trigger: "axis" },
    grid: { left: 40, right: 20, top: 20, bottom: 28 },
    xAxis: {
      type: "category",
      data: dist.map((d) => d.status_group),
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
        name: "Attempts",
        type: "bar",
        barMaxWidth: 52,
        data: dist.map((d) => d.count),
        itemStyle: { color: "#2563eb", borderRadius: [6, 6, 0, 0] },
      },
    ],
  };
});

watch(() => workspaceStore.activeWorkspace?.id, loadAnalytics);
onMounted(loadAnalytics);
</script>

<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">Analytics</h1>
        <p class="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
          Database-backed delivery success metrics, latency, retry frequency, and error trends.
        </p>
      </div>
      <select
        v-model.number="days"
        class="hf-input rounded-xl px-3.5 py-2 text-xs font-medium"
        @change="loadAnalytics"
      >
        <option :value="1">Last 24 hours</option>
        <option :value="7">Last 7 days</option>
        <option :value="30">Last 30 days</option>
        <option :value="90">Last 90 days</option>
      </select>
    </div>

    <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <div class="glass-card rounded-2xl p-5">
        <p class="text-xs font-medium text-slate-500 dark:text-slate-400">Success Rate</p>
        <p class="mt-2 text-3xl font-bold text-emerald-600 dark:text-emerald-300">
          {{ stats?.delivery_success_rate ?? 0 }}%
        </p>
      </div>
      <div class="glass-card rounded-2xl p-5">
        <p class="text-xs font-medium text-slate-500 dark:text-slate-400">Failure Rate</p>
        <p class="mt-2 text-3xl font-bold text-rose-600 dark:text-rose-300">
          {{ stats?.failure_rate ?? 0 }}%
        </p>
      </div>
      <div class="glass-card rounded-2xl p-5">
        <p class="text-xs font-medium text-slate-500 dark:text-slate-400">Avg Response Time</p>
        <p class="mt-2 text-3xl font-bold text-blue-600 dark:text-cyan-300">
          {{ stats?.avg_response_time_ms ?? 0 }} ms
        </p>
      </div>
      <div class="glass-card rounded-2xl p-5">
        <p class="text-xs font-medium text-slate-500 dark:text-slate-400">Retry Frequency</p>
        <p class="mt-2 text-3xl font-bold text-amber-600 dark:text-amber-300">
          {{ stats?.retry_frequency ?? 0 }}%
        </p>
      </div>
    </div>

    <div class="grid gap-6 lg:grid-cols-2">
      <div class="glass-card min-w-0 rounded-2xl p-5">
        <h2 class="text-sm font-semibold text-slate-900 dark:text-white">
          Events & Delivery Outcomes Over Time
        </h2>
        <div
          v-if="(stats?.events_over_time.length ?? 0) === 0"
          class="py-16 text-center text-xs text-slate-500 dark:text-slate-400"
        >
          No time-series data in selected range.
        </div>
        <div v-else class="mt-3 h-72 w-full min-w-0 overflow-hidden">
          <VChart :option="timelineOption" autoresize class="h-full w-full" />
        </div>
      </div>

      <div class="glass-card min-w-0 rounded-2xl p-5">
        <h2 class="text-sm font-semibold text-slate-900 dark:text-white">
          HTTP Response Status Distribution
        </h2>
        <div
          v-if="(stats?.response_distribution.length ?? 0) === 0"
          class="py-16 text-center text-xs text-slate-500 dark:text-slate-400"
        >
          No delivery attempts recorded yet.
        </div>
        <div v-else class="mt-3 h-72 w-full min-w-0 overflow-hidden">
          <VChart :option="distOption" autoresize class="h-full w-full" />
        </div>
      </div>
    </div>

    <div class="glass-card rounded-2xl p-5">
      <h2 class="text-sm font-semibold text-slate-900 dark:text-white">Most Active Endpoints</h2>
      <div
        v-if="(stats?.active_endpoints.length ?? 0) === 0"
        class="py-8 text-center text-xs text-slate-500 dark:text-slate-400"
      >
        No endpoint activity recorded in this window.
      </div>
      <table v-else class="mt-4 w-full text-left text-xs">
        <thead>
          <tr class="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
            <th class="pb-2 font-medium">Endpoint</th>
            <th class="pb-2 font-medium">Public ID</th>
            <th class="pb-2 font-medium">Events</th>
            <th class="pb-2 font-medium">Success Rate</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-200/80 dark:divide-slate-800/60">
          <tr v-for="ep in stats?.active_endpoints" :key="ep.endpoint_id">
            <td class="py-2.5 font-semibold text-slate-900 dark:text-white">{{ ep.endpoint_name }}</td>
            <td class="py-2.5 font-mono text-slate-500 dark:text-slate-400">{{ ep.public_id }}</td>
            <td class="py-2.5 font-mono text-blue-600 dark:text-cyan-300">{{ ep.event_count }}</td>
            <td class="py-2.5 font-mono text-emerald-600 dark:text-emerald-300">{{ ep.success_rate }}%</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
