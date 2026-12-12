<script setup lang="ts">
defineProps<{
  page: number;
  pages: number;
  total: number;
}>();

const emit = defineEmits<{
  change: [page: number];
}>();
</script>

<template>
  <div
    v-if="pages > 1 || total > 0"
    class="flex items-center justify-between pt-4 text-xs text-slate-600 dark:text-slate-400"
  >
    <span>Page {{ page }} of {{ pages }} ({{ total }} total)</span>
    <div class="flex items-center gap-2">
      <button
        type="button"
        :disabled="page <= 1"
        class="hf-btn-secondary rounded-lg px-3 py-1.5 font-medium disabled:cursor-not-allowed disabled:opacity-40"
        @click="emit('change', page - 1)"
      >
        Previous
      </button>
      <button
        type="button"
        :disabled="page >= pages"
        class="hf-btn-secondary rounded-lg px-3 py-1.5 font-medium disabled:cursor-not-allowed disabled:opacity-40"
        @click="emit('change', page + 1)"
      >
        Next
      </button>
    </div>
  </div>
</template>
