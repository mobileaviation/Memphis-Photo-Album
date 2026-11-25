<script setup>
defineProps({ size: { type: [Number, String], default: 44 } })
const base = import.meta.env.BASE_URL || '/'
</script>

<template>
  <img :src="`${base}branding/app-logo.png`" :width="size" :height="size" alt="" aria-hidden="true" class="brand-mark" />
</template>

<style scoped>
.brand-mark {
  display: block;
  flex: none;
  object-fit: contain;
  border-radius: 25%;
}
</style>
