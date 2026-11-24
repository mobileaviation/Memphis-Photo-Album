<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { useRegisterSW } from 'virtual:pwa-register/vue'
import { installPrompt, installed, isIOS } from '../lib/pwa'
import BaseModal from './BaseModal.vue'
import Icon from './Icon.vue'

const instructionsOpen = ref(false)
const installing = ref(false)
const online = ref(navigator.onLine)
const dismissed = ref(false)
const canInstall = computed(() => window.isSecureContext && !installed.value && (installPrompt.value || isIOS))
const { needRefresh, updateServiceWorker } = useRegisterSW({
  immediate: true,
  onRegisterError(error) { console.warn('Offline support could not be registered.', error) },
})

async function install() {
  if (isIOS && !installPrompt.value) {
    instructionsOpen.value = true
    return
  }
  const prompt = installPrompt.value
  if (!prompt || installing.value) return
  installing.value = true
  try {
    await prompt.prompt()
    await prompt.userChoice
  } catch (error) {
    console.warn('Installation prompt could not be shown.', error)
  } finally {
    installPrompt.value = null
    installing.value = false
  }
}

function updateOnline() { online.value = navigator.onLine }
window.addEventListener('online', updateOnline)
window.addEventListener('offline', updateOnline)
onBeforeUnmount(() => {
  window.removeEventListener('online', updateOnline)
  window.removeEventListener('offline', updateOnline)
})
</script>

<template>
  <aside v-if="!online || needRefresh || (canInstall && !dismissed)" class="pwa-status" :aria-label="$t('App installation and status')">
    <template v-if="!online">
      <span role="status">{{ $t('You’re offline. Reconnect to browse or upload photos.') }}</span>
    </template>
    <template v-else-if="needRefresh">
      <span role="status">{{ $t('An app update is ready.') }}</span>
      <button class="btn btn--sm btn--yellow" type="button" @click="updateServiceWorker(true)">{{ $t('Update now') }}</button>
      <button class="icon-btn icon-btn--small" type="button" :aria-label="$t('Dismiss update notice')" @click="needRefresh = false"><Icon name="close" :size="16" /></button>
    </template>
    <template v-else>
      <button class="btn btn--sm btn--yellow" type="button" :disabled="installing" @click="install">
        <Icon name="download" :size="16" /> {{ $t('Install app') }}
      </button>
      <button class="icon-btn icon-btn--small" type="button" :aria-label="$t('Dismiss install offer')" @click="dismissed = true"><Icon name="close" :size="16" /></button>
    </template>
  </aside>

  <BaseModal :open="instructionsOpen" title="Install MeMenTos" subtitle="Keep your album on your Home Screen." :layer="140" @close="instructionsOpen = false">
    <ol class="install-steps">
      <li>{{ $t('Open this site in Safari.') }}</li>
      <li>{{ $t('iOS install share') }}</li>
      <li>{{ $t('iOS install confirm') }}</li>
    </ol>
    <p>{{ $t('Your installed app uses the same account. An internet connection is required to access photos.') }}</p>
    <template #footer><button class="btn btn--primary" type="button" @click="instructionsOpen = false">{{ $t('Got it') }}</button></template>
  </BaseModal>
</template>

<style scoped>
.pwa-status {
  position: fixed;
  bottom: max(16px, env(safe-area-inset-bottom));
  right: max(16px, env(safe-area-inset-right));
  z-index: 90;
  max-width: calc(100vw - 32px);
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  padding: 10px;
  border: 2.5px solid var(--ink);
  border-radius: 14px;
  background: var(--paper);
  box-shadow: 4px 4px 0 var(--ink);
  font-size: 0.82rem;
}
.install-steps { padding-left: 24px; }
.install-steps li + li { margin-top: 10px; }
</style>
