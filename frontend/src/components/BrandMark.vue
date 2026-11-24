<script setup>
defineProps({ size: { type: [Number, String], default: 44 } })
</script>

<template>
  <img src="/branding/app-logo.png" :width="size" :height="size" alt="" aria-hidden="true" class="brand-mark" />
</template>

<style scoped>
.brand-mark {
  display: block;
  flex: none;
  object-fit: contain;
  border-radius: 25%;
}
</style>
