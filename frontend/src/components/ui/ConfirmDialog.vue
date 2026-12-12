<script setup lang="ts">
import { AlertTriangle } from "lucide-vue-next";

defineProps<{
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  destructive?: boolean;
}>();

const emit = defineEmits<{
  confirm: [];
  cancel: [];
}>();
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
    >
      <div class="hf-modal w-full max-w-md rounded-2xl p-6">
        <div class="flex items-start gap-3">
          <div
            :class="
              destructive
                ? 'bg-rose-500/15 text-rose-600 dark:text-rose-400'
                : 'bg-cyan-500/15 text-cyan-600 dark:text-cyan-400'
            "
            class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl"
          >
            <AlertTriangle class="h-5 w-5" />
          </div>
          <div>
            <h3 class="text-base font-semibold text-slate-900 dark:text-slate-100">{{ title }}</h3>
            <p class="mt-1.5 text-sm text-slate-600 dark:text-slate-400">{{ description }}</p>
          </div>
        </div>
        <div class="mt-6 flex justify-end gap-3">
          <button
            type="button"
            class="hf-btn-secondary rounded-xl px-4 py-2 text-sm font-medium"
            @click="emit('cancel')"
          >
            Cancel
          </button>
          <button
            type="button"
            :class="
              destructive
                ? 'bg-rose-600 hover:bg-rose-500 text-white'
                : 'hf-btn-primary'
            "
            class="rounded-xl px-4 py-2 text-sm font-semibold transition"
            @click="emit('confirm')"
          >
            {{ confirmLabel || "Confirm" }}
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>
