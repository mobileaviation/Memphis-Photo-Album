<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api, { apiError } from '../api'
import { formatDate } from '../lib/format'
import { applicationServerKey, pushRegistration, saveSubscription, supportsPush } from '../lib/push'
import BaseModal from './BaseModal.vue'
import Icon from './Icon.vue'
import { locale } from '../i18n'

const route = useRoute()
const router = useRouter()
const open = ref(false)
const items = ref([])
const unread = ref(0)
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const error = ref('')
const pushEnabled = ref(false)
const pushBusy = ref(false)
const pushMessage = ref('')
const canPush = computed(() => supportsPush())
let timer
let sequence = 0
let disposed = false

async function load(append = false) {
  const seq = ++sequence
  if (open.value) loading.value = true
  const nextPage = append ? page.value + 1 : 1
  try {
    const { data } = await api.get('/notifications', { params: { page: nextPage } })
    if (disposed || seq !== sequence) return
    items.value = append ? [...items.value, ...data.items] : data.items
    unread.value = data.unread_count
    total.value = data.total
    page.value = nextPage
    error.value = ''
  } catch (err) {
    if (open.value && !disposed && seq === sequence) error.value = apiError(err)
  } finally { if (!disposed && seq === sequence) loading.value = false }
}

async function openInbox() {
  open.value = true
  await load()
  if (canPush.value) {
    try {
      const registration = await navigator.serviceWorker.getRegistration()
      pushEnabled.value = Boolean(await registration?.pushManager.getSubscription())
    } catch { pushMessage.value = 'Phone notification settings could not be checked. Try reloading the app.' }
  }
}

async function readAll() {
  try { await api.post('/notifications/read-all'); await load() }
  catch (err) { error.value = apiError(err) }
}

async function visit(item) {
  try {
    await api.post(`/notifications/${item.id}/read`)
    open.value = false
    await router.push(item.url)
    await load()
  } catch (err) { error.value = apiError(err) }
}

async function enablePush() {
  if (!canPush.value || pushBusy.value) return
  pushBusy.value = true
  pushMessage.value = ''
  let createdSubscription = null
  try {
    // Ask directly from this tap: iOS rejects prompts without a user gesture.
    const permission = await Notification.requestPermission()
    if (permission !== 'granted') throw new Error('Notifications were not allowed. You can change this in your browser or phone settings.')
    const { data } = await api.get('/notifications/push/key')
    if (!data.enabled || !data.public_key) throw new Error('Phone notifications are not configured on the server.')
    const registration = await pushRegistration()
    let subscription = await registration.pushManager.getSubscription()
    if (!subscription) {
      subscription = await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: applicationServerKey(data.public_key) })
      createdSubscription = subscription
    }
    await saveSubscription(subscription)
    pushEnabled.value = true
    pushMessage.value = 'Phone notifications enabled on this device.'
  } catch (err) {
    if (createdSubscription) await createdSubscription.unsubscribe().catch(() => {})
    pushMessage.value = err.isAxiosError ? apiError(err) : err.message || 'Phone notifications could not be enabled.'
  } finally { pushBusy.value = false }
}

async function disablePush() {
  pushBusy.value = true
  try {
    const registration = await pushRegistration()
    const subscription = await registration.pushManager.getSubscription()
    if (subscription) {
      await api.delete('/notifications/push/subscribe', { data: { endpoint: subscription.endpoint } })
      await subscription.unsubscribe()
    }
    pushEnabled.value = false
    pushMessage.value = 'Phone notifications disabled on this device. In-app notifications stay enabled.'
  } catch (err) { pushMessage.value = apiError(err) }
  finally { pushBusy.value = false }
}

async function markOpenedPush() {
  const id = Number(route.query.notification)
  if (Number.isSafeInteger(id) && id > 0) {
    try { await api.post(`/notifications/${id}/read`); await load() } catch { /* Old or no longer accessible notification. */ }
  }
}

function refreshVisible() {
  if (document.visibilityState === 'visible' && navigator.onLine && !open.value) void load()
}

watch(() => route.query.notification, markOpenedPush)
watch(locale, async () => {
  if (!canPush.value || Notification.permission !== 'granted') return
  try {
    const registration = await navigator.serviceWorker.getRegistration()
    const subscription = await registration?.pushManager.getSubscription()
    if (subscription) await saveSubscription(subscription)
  } catch { /* Retried next time the signed-in app opens. */ }
})
onMounted(() => {
  void load()
  void markOpenedPush()
  timer = window.setInterval(refreshVisible, 30000)
  document.addEventListener('visibilitychange', refreshVisible)
  window.addEventListener('online', refreshVisible)
  // If this device already has permission, bind its subscription to this login.
  if (canPush.value && Notification.permission === 'granted') {
    navigator.serviceWorker.getRegistration().then(async registration => {
      const subscription = await registration?.pushManager.getSubscription()
      if (subscription && !disposed) {
        await saveSubscription(subscription)
        pushEnabled.value = true
      }
    }).catch(() => {})
  }
})
onBeforeUnmount(() => {
  disposed = true
  sequence++
  window.clearInterval(timer)
  document.removeEventListener('visibilitychange', refreshVisible)
  window.removeEventListener('online', refreshVisible)
})
</script>

<template>
  <button class="icon-btn notification-bell" type="button" :aria-label="$t('Notifications, {count} unread', { count: unread })" @click="openInbox">
    <Icon name="bell" :size="21" />
    <span v-if="unread" class="notification-badge">{{ unread > 99 ? '99+' : unread }}</span>
  </button>
  <BaseModal :open="open" title="Notifications" subtitle="New photos and videos in albums you can access." size="lg" @close="open = false">
    <section class="push-settings">
      <strong>{{ $t('Phone notifications') }}</strong>
      <p>{{ $t('Opt in to receive alerts even when the app is closed. Album names and upload details may appear on your lock screen.') }}</p>
      <button v-if="canPush" class="btn btn--sm btn--yellow" type="button" :disabled="pushBusy"
        @click="pushEnabled ? disablePush() : enablePush()">
        {{ $t(pushBusy ? 'Please wait…' : pushEnabled ? 'Disable on this device' : 'Enable on this device') }}
      </button>
      <p v-else>{{ $t('Use HTTPS and a supported browser. On iPhone/iPad, install the app on your Home Screen first (iOS 16.4 or later).') }}</p>
      <p v-if="pushMessage" role="status">{{ $t(pushMessage) }}</p>
    </section>
    <div class="notification-actions">
      <span role="status">{{ $t('{count} unread', { count: unread }) }}</span>
      <button class="btn btn--sm" type="button" :disabled="!unread || loading" @click="readAll">{{ $t('Mark all read') }}</button>
      <button class="btn btn--sm btn--ghost" type="button" :disabled="loading" @click="load()">{{ $t('Refresh') }}</button>
    </div>
    <p v-if="error" role="alert">{{ $t(error) }}</p>
    <p v-else-if="!items.length">{{ $t(loading ? 'Loading…' : 'No upload notifications yet.') }}</p>
    <ul v-else class="notification-list">
      <li v-for="item in items" :key="item.id">
        <button type="button" :class="{ unread: !item.read }" @click="visit(item)">
          <strong>{{ $t(item.title) }}</strong><span>{{ $t(item.body) }}</span>
          <small>{{ formatDate(item.created_at, true) }}</small>
        </button>
      </li>
    </ul>
    <button v-if="items.length < total" class="btn btn--sm" type="button" :disabled="loading" @click="load(true)">{{ $t('Load more') }}</button>
  </BaseModal>
</template>

<style scoped>
.notification-bell { position: relative; flex: none; }
.notification-badge { position: absolute; top: -9px; right: -9px; min-width: 21px; padding: 1px 4px; border: 2px solid var(--ink); border-radius: 999px; background: var(--pink); color: white; font-size: 0.65rem; font-weight: 800; }
.push-settings { padding: 14px; border: 2px dashed var(--ink); border-radius: 12px; background: var(--cream); font-size: 0.83rem; }
.push-settings p { margin: 6px 0 10px; }
.notification-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin: 18px 0; font-size: 0.85rem; }
.notification-list { list-style: none; margin: 0 0 14px; padding: 0; display: grid; gap: 10px; }
.notification-list button { display: flex; flex-direction: column; gap: 5px; width: 100%; padding: 14px; text-align: left; font: inherit; color: var(--ink); background: var(--paper); border: 2px solid var(--ink); border-radius: 12px; cursor: pointer; }
.notification-list button.unread { background: var(--yellow-soft); box-shadow: 3px 3px 0 var(--ink); }
.notification-list small { color: var(--ink-soft); }
</style>
