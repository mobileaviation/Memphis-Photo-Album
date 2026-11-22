import { ref } from 'vue'

export const installPrompt = ref(null)
const standaloneMedia = typeof window.matchMedia === 'function'
  ? window.matchMedia('(display-mode: standalone)')
  : null
export const installed = ref(
  Boolean(standaloneMedia?.matches) || window.navigator.standalone === true,
)
export const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent) ||
  (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)

window.addEventListener('beforeinstallprompt', (event) => {
  event.preventDefault()
  installPrompt.value = event
})
window.addEventListener('appinstalled', () => {
  installed.value = true
  installPrompt.value = null
})
function onDisplayModeChange(event) {
  installed.value = event.matches || window.navigator.standalone === true
}
// Older iOS Safari exposes addListener rather than addEventListener.
if (typeof standaloneMedia?.addEventListener === 'function') {
  standaloneMedia.addEventListener('change', onDisplayModeChange)
} else if (typeof standaloneMedia?.addListener === 'function') {
  standaloneMedia.addListener(onDisplayModeChange)
}
