<script setup>
import { ref } from 'vue'
import { installPrompt, installed, isIOS } from '../lib/pwa'
import Icon from './Icon.vue'

const installing = ref(false)
const instructions = ref(false)
const error = ref(false)
const secure = window.isSecureContext

async function install() {
  error.value = false
  const prompt = installPrompt.value
  if (!prompt) {
    instructions.value = true
    return
  }
  installing.value = true
  try {
    await prompt.prompt()
    const choice = await prompt.userChoice
    instructions.value = choice.outcome !== 'accepted'
  } catch {
    error.value = true
    instructions.value = true
  } finally {
    installPrompt.value = null
    installing.value = false
  }
}
</script>

<template>
  <section class="install-card" :aria-label="$t('Install MeMenTos')">
    <h2>{{ $t('Install MeMenTos') }}</h2>
    <p v-if="installed" role="status">{{ $t('MeMenTos is already installed on this device.') }}</p>
    <template v-else>
      <p>{{ $t('Keep your album on your Home Screen.') }}</p>
      <button class="btn btn--yellow btn--block" type="button" :disabled="installing" @click="install">
        <Icon name="download" :size="20" /> {{ $t('Install app') }}
      </button>
      <div v-if="instructions" class="stack" role="status">
        <p v-if="!secure">{{ $t('App installation requires HTTPS. Open the secure version of this site.') }}</p>
        <ol v-else-if="isIOS">
          <li>{{ $t('Open this site in Safari.') }}</li>
          <li>{{ $t('iOS install share') }}</li>
          <li>{{ $t('iOS install confirm') }}</li>
        </ol>
        <p v-else>{{ $t('Open your browser menu and choose Install app or Add to Home Screen. On desktop, look for the install icon in the address bar. If unavailable, use Chrome or Edge, or continue in your browser.') }}</p>
        <p v-if="error">{{ $t('The install prompt could not be opened. Use the browser menu instead.') }}</p>
      </div>
    </template>
  </section>
</template>

<style scoped>
.install-card { padding: 20px; border: 2px dashed var(--ink); border-radius: 14px; background: var(--green-soft); display: flex; flex-direction: column; gap: 12px; }
h2 { margin: 0; font-size: 1.25rem; }
p, ol { margin: 0; }
ol { padding-left: 22px; }
li + li { margin-top: 8px; }
</style>
