<script setup lang="ts">
import { Inbox } from "lucide-vue-next";

defineProps<{
  title: string;
  description: string;
}>();
</script>

<template>
  <div class="glass-card flex flex-col items-center justify-center rounded-2xl px-6 py-12 text-center">
    <div
      class="flex h-12 w-12 items-center justify-center rounded-2xl bg-blue-500/15 text-blue-600 dark:text-cyan-400"
    >
      <Inbox class="h-6 w-6" />
    </div>
    <h3 class="mt-4 text-base font-semibold text-slate-900 dark:text-slate-100">{{ title }}</h3>
    <p class="mt-1.5 max-w-md text-sm text-slate-600 dark:text-slate-400">{{ description }}</p>
    <div v-if="$slots.action" class="mt-5">
      <slot name="action" />
    </div>
  </div>
</template>
