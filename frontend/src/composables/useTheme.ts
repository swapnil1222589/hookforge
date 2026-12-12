import { ref } from "vue";

export type ThemeMode = "dark" | "light";

const STORAGE_KEY = "hookforge_theme";
const saved = localStorage.getItem(STORAGE_KEY);
const theme = ref<ThemeMode>(saved === "light" ? "light" : "dark");

function applyThemeToDom(mode: ThemeMode): void {
  const root = document.documentElement;
  root.classList.remove("dark", "light");
  root.classList.add(mode);
}

applyThemeToDom(theme.value);

export function useTheme() {
  function setTheme(mode: ThemeMode): void {
    theme.value = mode;
    localStorage.setItem(STORAGE_KEY, mode);
    applyThemeToDom(mode);
  }

  function toggleTheme(): void {
    setTheme(theme.value === "dark" ? "light" : "dark");
  }

  return {
    theme,
    setTheme,
    toggleTheme,
  };
}
