import { defineStore } from "pinia";
import { ref } from "vue";

export type ToastKind = "success" | "error" | "info" | "warning";

export interface ToastItem {
  id: number;
  title: string;
  message?: string;
  kind: ToastKind;
}

export const useToastStore = defineStore("toast", () => {
  const toasts = ref<ToastItem[]>([]);
  let seq = 1;

  function push(kind: ToastKind, title: string, message?: string, durationMs = 4000): void {
    const id = seq++;
    toasts.value.push({ id, title, message, kind });
    if (durationMs > 0) {
      setTimeout(() => dismiss(id), durationMs);
    }
  }

  function dismiss(id: number): void {
    toasts.value = toasts.value.filter((t) => t.id !== id);
  }

  return {
    toasts,
    push,
    dismiss,
    success: (title: string, message?: string) => push("success", title, message),
    error: (title: string, message?: string) => push("error", title, message, 6000),
    info: (title: string, message?: string) => push("info", title, message),
    warning: (title: string, message?: string) => push("warning", title, message),
  };
});
