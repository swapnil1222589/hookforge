<script setup lang="ts">
import { CheckCircle2, AlertCircle, Info, AlertTriangle, X } from "lucide-vue-next";
import { useToastStore } from "@/stores/toast";

const toastStore = useToastStore();

const styleMap = {
  success: "border-emerald-500/40 bg-emerald-950/85 text-emerald-100",
  error: "border-rose-500/40 bg-rose-950/85 text-rose-100",
  info: "border-cyan-500/40 bg-slate-900/90 text-cyan-100",
  warning: "border-amber-500/40 bg-amber-950/85 text-amber-100",
};
</script>

<template>
  <div
    aria-live="polite"
    class="pointer-events-none fixed right-4 bottom-4 z-50 flex w-full max-w-sm flex-col gap-2"
  >
    <TransitionGroup
      enter-active-class="transition duration-200 ease-out"
      enter-from-class="translate-y-2 opacity-0"
      enter-to-class="translate-y-0 opacity-100"
      leave-active-class="transition duration-150 ease-in"
      leave-from-class="opacity-100"
      leave-to-class="translate-x-4 opacity-0"
    >
      <div
        v-for="toast in toastStore.toasts"
        :key="toast.id"
        :class="styleMap[toast.kind]"
        class="pointer-events-auto flex items-start gap-3 rounded-xl border p-3.5 shadow-xl backdrop-blur-md"
      >
        <CheckCircle2 v-if="toast.kind === 'success'" class="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" />
        <AlertCircle v-else-if="toast.kind === 'error'" class="mt-0.5 h-5 w-5 shrink-0 text-rose-400" />
        <AlertTriangle v-else-if="toast.kind === 'warning'" class="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
        <Info v-else class="mt-0.5 h-5 w-5 shrink-0 text-cyan-400" />
        <div class="min-w-0 flex-1">
          <p class="text-sm font-semibold">{{ toast.title }}</p>
          <p v-if="toast.message" class="mt-0.5 text-xs opacity-85">{{ toast.message }}</p>
        </div>
        <button
          type="button"
          class="rounded p-1 opacity-70 hover:opacity-100"
          aria-label="Dismiss notification"
          @click="toastStore.dismiss(toast.id)"
        >
          <X class="h-4 w-4" />
        </button>
      </div>
    </TransitionGroup>
  </div>
</template>
