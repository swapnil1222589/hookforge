<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{
  status: string;
}>();

const badgeClasses = computed(() => {
  const s = props.status.toLowerCase();
  if (["succeeded", "delivered", "verified", "active", "valid"].includes(s)) {
    return "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30";
  }
  if (["failed", "dead_letter", "rejected", "malformed", "invalid", "revoked"].includes(s)) {
    return "bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30";
  }
  if (["retrying", "pending", "queued", "in_progress", "scheduled"].includes(s)) {
    return "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30";
  }
  return "bg-slate-500/15 text-slate-700 dark:text-slate-300 border-slate-500/30";
});
</script>

<template>
  <span
    :class="badgeClasses"
    class="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide capitalize"
  >
    <span class="h-1.5 w-1.5 rounded-full bg-current" />
    {{ status.replace("_", " ") }}
  </span>
</template>
