<script setup lang="ts">
import type { Model, Resource } from "@/utils/customApiSpec";
defineProps<{ model: Model; resource: Resource; editable: boolean }>();
</script>
<template>
  <div class="grid gap-3 sm:grid-cols-2">
    <label><span class="label">API source</span><select v-model="resource.source" class="input" :disabled="!editable"><option value="">Main connection API</option><option v-for="source in model.sources" :key="source.key" :value="source.key">{{ source.key }}</option></select></label>
    <label><span class="label">Assistant access</span><select v-model="resource.audience" class="input" :disabled="!editable"><option value="both">Customer and admin</option><option value="customer">Customer only</option><option value="admin">Admin only</option></select></label>
  </div>
</template>
