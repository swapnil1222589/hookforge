<script setup lang="ts">
import { computed, ref } from "vue";
import { Copy, Check } from "lucide-vue-next";

const props = defineProps<{
  data: unknown;
  rawFallback?: string;
  title?: string;
}>();

const copied = ref(false);

const formatted = computed(() => {
  if (props.data !== null && props.data !== undefined) {
    try {
      return JSON.stringify(props.data, null, 2);
    } catch {
      return String(props.data);
    }
  }
  return props.rawFallback ?? "";
});

async function copyText() {
  await navigator.clipboard.writeText(formatted.value);
  copied.value = true;
  setTimeout(() => {
    copied.value = false;
  }, 1800);
}
</script>

<template>
  <div class="overflow-hidden rounded-xl border border-slate-200 bg-slate-950 dark:border-slate-800">
    <div class="flex items-center justify-between border-b border-slate-800 px-3.5 py-2">
      <span class="text-[11px] font-semibold tracking-wider text-slate-400 uppercase">
        {{ title || "JSON Payload" }}
      </span>
      <button
        type="button"
        class="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs text-slate-300 transition hover:bg-slate-800 hover:text-white"
        @click="copyText"
      >
        <Check v-if="copied" class="h-3.5 w-3.5 text-emerald-400" />
        <Copy v-else class="h-3.5 w-3.5" />
        {{ copied ? "Copied" : "Copy" }}
      </button>
    </div>
    <pre class="max-h-96 overflow-auto p-4 font-mono text-xs leading-relaxed text-cyan-200"><code>{{ formatted }}</code></pre>
  </div>
</template>
