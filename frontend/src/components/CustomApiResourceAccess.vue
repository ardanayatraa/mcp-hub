<script setup lang="ts">
import type { Model, Resource } from "@/utils/customApiSpec";
defineProps<{ model: Model; resource: Resource; editable: boolean }>();
</script>
<template>
  <div class="grid gap-3 sm:grid-cols-2">
    <label><span class="label">{{ $t("API source") }}</span><select v-model="resource.source" class="input" :disabled="!editable"><option value="">{{ $t("Main connection API") }}</option><option v-for="source in model.sources" :key="source.key" :value="source.key">{{ source.key }}</option></select></label>
    <label><span class="label">{{ $t("Assistant access") }}</span><select v-model="resource.audience" class="input" :disabled="!editable"><option value="both">{{ $t("Customer and admin") }}</option><option value="customer">{{ $t("Customer only") }}</option><option value="admin">{{ $t("Admin only") }}</option><option value="public">{{ $t("Everyone, also without signing in (read only)") }}</option></select></label>
  </div>
</template>
