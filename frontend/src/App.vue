<script setup lang="ts">
import { computed } from "vue";
import { RouterView, useRoute } from "vue-router";
import DashboardLayout from "@/layouts/DashboardLayout.vue";
import ToastContainer from "@/components/ui/ToastContainer.vue";

const route = useRoute();
const isPublicPage = computed(() => Boolean(route.meta.public));
</script>

<template>
  <RouterView v-if="isPublicPage" />
  <DashboardLayout v-else>
    <RouterView />
  </DashboardLayout>
  <ToastContainer />
</template>
