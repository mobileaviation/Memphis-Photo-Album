<script setup>
import { RouterView } from 'vue-router'
import ToastHost from './components/ToastHost.vue'
import PwaStatus from './components/PwaStatus.vue'
</script>

<template>
  <RouterView />
  <ToastHost />
  <PwaStatus />
</template>
