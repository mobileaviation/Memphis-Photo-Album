<script setup>
import { computed } from 'vue'
import { THEMES, theme, setTheme, resolveTheme } from '../lib/themes'

defineProps({ compact: { type: Boolean, default: false } })
const description = computed(() => resolveTheme(theme.value).description)
</script>

<template>
  <div class="theme-switcher" :class="{ 'theme-switcher--compact': compact }">
    <label>
      <span :class="{ 'visually-hidden': compact }">{{ $t('Style') }}</span>
      <select :value="theme" :aria-label="$t('Site style')" @change="setTheme($event.target.value)">
        <option v-for="option in THEMES" :key="option.id" :value="option.id">{{ $t(option.label) }}</option>
      </select>
    </label>
    <small v-if="!compact">{{ $t(description) }}</small>
  </div>
</template>

<style scoped>
.theme-switcher { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.theme-switcher label { display: flex; flex-direction: column; gap: 6px; font-size: 0.78rem; font-weight: 700; }
.theme-switcher select { width: 100%; min-width: 0; padding: 8px 10px; border: 2px solid var(--ink); border-radius: 10px; background: var(--paper); color: var(--ink); font: inherit; cursor: pointer; }
.theme-switcher small { font-size: 0.72rem; color: var(--ink-soft); line-height: 1.4; }
.theme-switcher--compact { width: 160px; max-width: 100%; }
.theme-switcher--compact select { border-radius: 999px; font-size: 0.78rem; }
</style>
