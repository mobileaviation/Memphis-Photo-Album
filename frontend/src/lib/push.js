import api, { APP_BASE } from '../api'
import { locale } from '../i18n'

export function supportsPush() {
  return window.isSecureContext && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window
}

export async function pushRegistration() {
  let timer
  try {
    return await Promise.race([
      navigator.serviceWorker.ready,
      new Promise((_, reject) => { timer = window.setTimeout(() => reject(new Error('The app is still updating. Reload it and try again.')), 10000) }),
    ])
  } finally { window.clearTimeout(timer) }
}

export function applicationServerKey(value) {
  const raw = atob(value.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - value.length % 4) % 4))
  return Uint8Array.from(raw, char => char.charCodeAt(0))
}

export async function saveSubscription(subscription) {
  await api.post('/notifications/push/subscribe', { ...subscription.toJSON(), locale: locale.value })
}

export async function detachPushOnLogout(token) {
  if (!supportsPush()) return
  try {
    const registration = await navigator.serviceWorker.getRegistration()
    const subscription = await registration?.pushManager.getSubscription()
    if (!subscription) return
    const endpoint = subscription.endpoint
    await subscription.unsubscribe()
    await fetch(`${APP_BASE}api/notifications/push/subscribe`, {
      method: 'DELETE', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({ endpoint }), keepalive: true,
    })
  } catch { /* Expired subscriptions are also removed by the delivery worker. */ }
}
