<script setup>
import { languageChoice, setLanguage } from '../i18n'
</script>

<template>
  <label class="language-switcher">
    <span class="visually-hidden">{{ $t('Language') }}</span>
    <select :value="languageChoice" :aria-label="$t('Language')" @change="setLanguage($event.target.value)">
      <option value="auto">{{ $t('Browser language') }}</option>
      <option value="nl">Nederlands</option>
      <option value="en">English</option>
    </select>
  </label>
</template>

<style scoped>
.language-switcher select { max-width: 165px; padding: 7px 9px; border: 2px solid var(--ink); border-radius: 999px; background: var(--paper); color: var(--ink); font: inherit; font-size: 0.78rem; cursor: pointer; }
</style>
