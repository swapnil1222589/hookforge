<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import {
  Activity,
  BarChart3,
  Bell,
  BookOpen,
  ChevronDown,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Plus,
  RefreshCw,
  Search,
  Send,
  Settings,
  ShieldCheck,
  Sun,
  User as UserIcon,
  Users,
  Webhook,
  X,
} from "lucide-vue-next";
import { useAuthStore } from "@/stores/auth";
import { useWorkspaceStore } from "@/stores/workspace";
import { useToastStore } from "@/stores/toast";
import { useTheme } from "@/composables/useTheme";
import { apiClient, extractErrorMessage } from "@/services/api";
import { formatLocalDateTime } from "@/utils/date";

const route = useRoute();
const router = useRouter();
const authStore = useAuthStore();
const workspaceStore = useWorkspaceStore();
const toastStore = useToastStore();
const { theme, toggleTheme } = useTheme();

const mobileOpen = ref(false);
const searchText = ref("");
const showCreateWs = ref(false);
const newWsName = ref("");
const showNotifications = ref(false);
const showProfileMenu = ref(false);
const profileMenuContainer = ref<HTMLElement | null>(null);
const notifContainer = ref<HTMLElement | null>(null);
const recentErrors = ref<Array<{ delivery_id: string; error: string; occurred_at: string }>>([]);

const navItems = [
  { name: "Overview", to: "/", icon: LayoutDashboard },
  { name: "Endpoints", to: "/endpoints", icon: Webhook },
  { name: "Events", to: "/events", icon: Activity },
  { name: "Deliveries", to: "/deliveries", icon: Send },
  { name: "Replay", to: "/replay", icon: RefreshCw },
  { name: "Analytics", to: "/analytics", icon: BarChart3 },
  { name: "API Keys", to: "/api-keys", icon: KeyRound },
  { name: "Team", to: "/team", icon: Users },
  { name: "Settings", to: "/settings", icon: Settings },
  { name: "Documentation", to: "/docs", icon: BookOpen },
];

async function handleCreateWorkspace() {
  if (!newWsName.value.trim()) return;
  try {
    await workspaceStore.createWorkspace(newWsName.value.trim());
    toastStore.success("Workspace created");
    newWsName.value = "";
    showCreateWs.value = false;
  } catch (err) {
    toastStore.error("Failed to create workspace", extractErrorMessage(err));
  }
}

function handleGlobalSearch() {
  if (!searchText.value.trim()) return;
  router.push({ path: "/events", query: { search: searchText.value.trim() } });
}

async function toggleNotifications() {
  showProfileMenu.value = false;
  showNotifications.value = !showNotifications.value;
  if (!showNotifications.value || !workspaceStore.activeWorkspace) return;
  try {
    const { data } = await apiClient.get("/analytics/overview", {
      params: { workspace_id: workspaceStore.activeWorkspace.id, days: 7 },
    });
    recentErrors.value = data.recent_errors || [];
  } catch {
    // non-fatal
  }
}

function toggleProfileMenu() {
  showNotifications.value = false;
  showProfileMenu.value = !showProfileMenu.value;
}

function goFromProfile(path: string) {
  showProfileMenu.value = false;
  router.push(path);
}

async function handleLogout() {
  showProfileMenu.value = false;
  await authStore.logout();
  workspaceStore.clear();
  router.push("/login");
}

function handleOutsideClick(e: MouseEvent) {
  const target = e.target as Node | null;
  if (profileMenuContainer.value && target && !profileMenuContainer.value.contains(target)) {
    showProfileMenu.value = false;
  }
  if (notifContainer.value && target && !notifContainer.value.contains(target)) {
    showNotifications.value = false;
  }
}

const initials = computed(() => {
  const name = authStore.user?.full_name || "HF";
  return name
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
});

onMounted(async () => {
  document.addEventListener("click", handleOutsideClick);
  if (workspaceStore.workspaces.length === 0) {
    await workspaceStore.loadWorkspaces();
  }
});

onBeforeUnmount(() => {
  document.removeEventListener("click", handleOutsideClick);
});
</script>

<template>
  <div class="bg-mesh flex min-h-screen text-slate-900 dark:text-slate-100">
    <!-- Mobile Sidebar Backdrop -->
    <div
      v-if="mobileOpen"
      class="fixed inset-0 z-40 bg-slate-950/60 backdrop-blur-sm lg:hidden"
      @click="mobileOpen = false"
    />

    <!-- Sidebar -->
    <aside
      :class="mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'"
      class="fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-slate-200/90 bg-white/95 backdrop-blur-xl transition-transform duration-200 dark:border-slate-800/80 dark:bg-[#070d1d]/95 lg:static"
    >
      <div class="flex h-16 items-center justify-between border-b border-slate-200/80 px-5 dark:border-slate-800/80">
        <RouterLink to="/" class="flex items-center gap-2.5">
          <div
            class="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 via-cyan-500 to-violet-600 shadow-lg shadow-cyan-500/20"
          >
            <Webhook class="h-5 w-5 text-white" />
          </div>
          <div>
            <span class="text-base font-bold tracking-tight text-slate-900 dark:text-white">HookForge</span>
            <span class="block text-[10px] font-semibold tracking-widest text-blue-600 uppercase dark:text-cyan-400">
              Webhook Infra
            </span>
          </div>
        </RouterLink>
        <button
          type="button"
          class="rounded-lg p-1 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800 lg:hidden"
          @click="mobileOpen = false"
        >
          <X class="h-5 w-5" />
        </button>
      </div>

      <nav class="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        <RouterLink
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          :class="
            route.path === item.to
              ? 'border-blue-500/25 bg-gradient-to-r from-blue-600/12 to-cyan-500/10 text-blue-700 dark:border-cyan-500/30 dark:from-blue-600/25 dark:to-cyan-500/15 dark:text-cyan-300'
              : 'border-transparent text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800/60 dark:hover:text-slate-100'
          "
          class="flex items-center gap-3 rounded-xl border px-3.5 py-2.5 text-sm font-medium transition"
          @click="mobileOpen = false"
        >
          <component :is="item.icon" class="h-4 w-4 shrink-0" />
          {{ item.name }}
        </RouterLink>
      </nav>

      <div class="border-t border-slate-200/80 p-4 dark:border-slate-800/80">
        <div class="hf-surface rounded-xl p-3">
          <div class="flex items-center gap-2">
            <ShieldCheck class="h-4 w-4 text-blue-600 dark:text-cyan-400" />
            <p class="text-xs font-semibold text-slate-800 dark:text-slate-200">Open-Source Core</p>
          </div>
          <p class="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
            Receive. Inspect. Verify. Retry. Replay.
          </p>
        </div>
      </div>
    </aside>

    <!-- Main Column -->
    <div class="flex min-w-0 flex-1 flex-col">
      <!-- Top Bar -->
      <header
        class="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-slate-200/90 bg-white/85 px-4 backdrop-blur-xl dark:border-slate-800/80 dark:bg-[#070d1d]/80 sm:px-6"
      >
        <div class="flex items-center gap-3">
          <button
            type="button"
            class="hf-btn-secondary rounded-xl p-2 lg:hidden"
            aria-label="Open navigation"
            @click="mobileOpen = true"
          >
            <Menu class="h-5 w-5" />
          </button>

          <!-- Workspace Selector -->
          <div class="flex items-center gap-2">
            <div class="relative">
              <select
                v-if="workspaceStore.workspaces.length"
                :value="workspaceStore.activeWorkspace?.id"
                aria-label="Select workspace"
                class="hf-input appearance-none rounded-xl py-1.5 pr-8 pl-3 text-sm font-medium"
                @change="workspaceStore.selectWorkspace(($event.target as HTMLSelectElement).value)"
              >
                <option v-for="ws in workspaceStore.workspaces" :key="ws.id" :value="ws.id">
                  {{ ws.name }} ({{ ws.role }})
                </option>
              </select>
              <ChevronDown
                class="pointer-events-none absolute top-2.5 right-2.5 h-4 w-4 text-slate-400"
              />
            </div>
            <button
              type="button"
              title="New workspace"
              class="hf-btn-secondary rounded-xl p-2"
              @click="showCreateWs = true"
            >
              <Plus class="h-4 w-4" />
            </button>
          </div>
        </div>

        <!-- Global Search -->
        <form class="hidden max-w-md flex-1 md:block" @submit.prevent="handleGlobalSearch">
          <div class="relative">
            <Search class="absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
            <input
              v-model="searchText"
              type="search"
              placeholder="Search events by ID, type, or payload..."
              class="hf-input w-full rounded-xl py-1.5 pr-3 pl-9 text-sm"
            />
          </div>
        </form>

        <!-- Right Controls -->
        <div class="flex items-center gap-2.5">
          <button
            type="button"
            class="hf-btn-secondary rounded-xl p-2"
            :title="theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'"
            aria-label="Toggle theme"
            @click="toggleTheme"
          >
            <Sun v-if="theme === 'dark'" class="h-4 w-4 text-amber-400" />
            <Moon v-else class="h-4 w-4 text-blue-600" />
          </button>

          <!-- Notifications -->
          <div ref="notifContainer" class="relative">
            <button
              type="button"
              class="hf-btn-secondary relative rounded-xl p-2"
              title="Notifications"
              aria-label="Notifications"
              @click="toggleNotifications"
            >
              <Bell class="h-4 w-4" />
              <span
                v-if="recentErrors.length"
                class="absolute top-1.5 right-1.5 h-2 w-2 rounded-full bg-rose-500"
              />
            </button>

            <div
              v-if="showNotifications"
              class="hf-modal absolute right-0 mt-2 w-80 rounded-2xl p-4"
            >
              <div class="flex items-center justify-between">
                <span class="text-xs font-semibold tracking-wider text-slate-500 uppercase dark:text-slate-300">
                  Recent Delivery Alerts
                </span>
                <button
                  type="button"
                  class="text-xs text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
                  @click="showNotifications = false"
                >
                  Close
                </button>
              </div>
              <div v-if="recentErrors.length === 0" class="py-5 text-center text-xs text-slate-500 dark:text-slate-400">
                No recent delivery failures.
              </div>
              <ul v-else class="mt-3 space-y-2">
                <li
                  v-for="err in recentErrors.slice(0, 5)"
                  :key="err.delivery_id"
                  class="rounded-xl border border-rose-500/25 bg-rose-500/10 p-2.5 text-xs"
                >
                  <p class="font-medium text-rose-700 dark:text-rose-200">{{ err.error }}</p>
                  <p class="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                    {{ formatLocalDateTime(err.occurred_at) }}
                  </p>
                </li>
              </ul>
            </div>
          </div>

          <!-- Clickable User Profile Menu -->
          <div ref="profileMenuContainer" class="relative">
            <button
              type="button"
              aria-haspopup="menu"
              :aria-expanded="showProfileMenu"
              class="hf-btn-secondary flex items-center gap-2 rounded-xl py-1 pr-2.5 pl-1.5 transition"
              @click="toggleProfileMenu"
            >
              <div
                class="flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-br from-blue-600 to-cyan-500 text-xs font-bold text-white shadow-sm"
              >
                {{ initials }}
              </div>
              <div class="hidden text-left sm:block">
                <span class="block max-w-[120px] truncate text-xs font-semibold text-slate-900 dark:text-slate-100">
                  {{ authStore.user?.full_name || "Account" }}
                </span>
              </div>
              <ChevronDown class="h-3.5 w-3.5 text-slate-400" />
            </button>

            <div
              v-if="showProfileMenu"
              role="menu"
              class="hf-modal absolute right-0 mt-2 w-64 overflow-hidden rounded-2xl p-1.5"
            >
              <div class="border-b border-slate-200 px-3 py-2.5 dark:border-slate-800">
                <p class="truncate text-sm font-semibold text-slate-900 dark:text-white">
                  {{ authStore.user?.full_name }}
                </p>
                <p class="truncate text-xs text-slate-500 dark:text-slate-400">
                  {{ authStore.user?.email }}
                </p>
                <span
                  v-if="workspaceStore.activeWorkspace?.role"
                  class="mt-1.5 inline-block rounded-full bg-blue-500/15 px-2 py-0.5 text-[10px] font-semibold tracking-wider text-blue-700 uppercase dark:text-cyan-300"
                >
                  {{ workspaceStore.activeWorkspace.role }} role
                </span>
              </div>

              <div class="py-1">
                <button
                  type="button"
                  role="menuitem"
                  class="hf-row-hover flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-xs font-medium text-slate-700 dark:text-slate-200"
                  @click="goFromProfile('/settings')"
                >
                  <UserIcon class="h-4 w-4 text-blue-600 dark:text-cyan-400" />
                  Profile & Workspace Settings
                </button>
                <button
                  type="button"
                  role="menuitem"
                  class="hf-row-hover flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-xs font-medium text-slate-700 dark:text-slate-200"
                  @click="goFromProfile('/api-keys')"
                >
                  <KeyRound class="h-4 w-4 text-blue-600 dark:text-cyan-400" />
                  API Keys
                </button>
                <button
                  type="button"
                  role="menuitem"
                  class="hf-row-hover flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-xs font-medium text-slate-700 dark:text-slate-200"
                  @click="goFromProfile('/team')"
                >
                  <Users class="h-4 w-4 text-blue-600 dark:text-cyan-400" />
                  Team & Audit Logs
                </button>
                <button
                  type="button"
                  role="menuitem"
                  class="hf-row-hover flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-xs font-medium text-slate-700 dark:text-slate-200"
                  @click="toggleTheme()"
                >
                  <Sun v-if="theme === 'dark'" class="h-4 w-4 text-amber-400" />
                  <Moon v-else class="h-4 w-4 text-blue-600" />
                  {{ theme === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode" }}
                </button>
              </div>

              <div class="border-t border-slate-200 pt-1 dark:border-slate-800">
                <button
                  type="button"
                  role="menuitem"
                  class="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-xs font-semibold text-rose-600 hover:bg-rose-500/10 dark:text-rose-400"
                  @click="handleLogout"
                >
                  <LogOut class="h-4 w-4" />
                  Sign out
                </button>
              </div>
            </div>
          </div>
        </div>
      </header>

      <!-- Page Content -->
      <main class="flex-1 p-4 sm:p-6 lg:p-8">
        <slot />
      </main>
    </div>

    <!-- Create Workspace Modal -->
    <Teleport to="body">
      <div
        v-if="showCreateWs"
        class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-4 backdrop-blur-sm"
      >
        <form class="hf-modal w-full max-w-md rounded-2xl p-6" @submit.prevent="handleCreateWorkspace">
          <h3 class="text-lg font-semibold text-slate-900 dark:text-white">Create Workspace</h3>
          <p class="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Isolate endpoints, signing secrets, events, and team members.
          </p>
          <div class="mt-4">
            <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Workspace Name</label>
            <input
              v-model="newWsName"
              type="text"
              required
              minlength="2"
              placeholder="Production Billing"
              class="hf-input mt-1.5 w-full rounded-xl px-3.5 py-2 text-sm"
            />
          </div>
          <div class="mt-6 flex justify-end gap-3">
            <button
              type="button"
              class="hf-btn-secondary rounded-xl px-4 py-2 text-sm font-medium"
              @click="showCreateWs = false"
            >
              Cancel
            </button>
            <button
              type="submit"
              class="hf-btn-primary rounded-xl px-4 py-2 text-sm font-semibold"
            >
              Create
            </button>
          </div>
        </form>
      </div>
    </Teleport>
  </div>
</template>
