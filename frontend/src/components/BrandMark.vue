<script setup>
defineProps({ size: { type: [Number, String], default: 44 } })
</script>

<template>
  <svg :width="size" :height="size" viewBox="0 0 48 48" fill="none" aria-hidden="true" class="brand-mark">
    <rect x="1.5" y="1.5" width="45" height="45" rx="12" fill="#fff8e7" stroke="#1b1b1f" stroke-width="3" />
    <circle cx="18" cy="18" r="10.5" fill="#ff4d6d" stroke="#1b1b1f" stroke-width="3" />
    <path d="M20 40 33 15 43 40Z" fill="#3ddc97" stroke="#1b1b1f" stroke-width="3" stroke-linejoin="round" />
    <path d="M5 37c4-6 8 6 12 0s8 6 12 0" stroke="#ffd23f" stroke-width="3.4" stroke-linecap="round" />
  </svg>
</template>

<style scoped>
.brand-mark {
  display: block;
  flex: none;
}
</style>
