<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import api, { apiError } from '../api'
import { formatDate } from '../lib/format'
import { importIsActive, selectedPiwigoCategories } from '../lib/piwigo'
import AppShell from '../components/AppShell.vue'
import Icon from '../components/Icon.vue'

const form = reactive({ url: '', username: '', password: '' })
const connection = ref(null)
const categories = ref([])
const chosen = ref([])
const filter = ref('')
const includeChildren = ref(true)
const notifyUsers = ref(true)
const albumId = ref('')
const albums = ref([])
const connecting = ref(false)
const starting = ref(false)
const cancelling = ref(false)
const error = ref('')
const job = ref(null)
const recentJobs = ref([])
const insecureApp = !window.isSecureContext
let timer
let disposed = false
let statusSequence = 0

const active = computed(() => importIsActive(job.value))
const busy = computed(() => active.value || starting.value)
const visibleCategories = computed(() => {
  const term = filter.value.trim().toLowerCase()
  return term ? categories.value.filter(category => category.name.toLowerCase().includes(term)) : categories.value
})
const effectiveIds = computed(() => selectedPiwigoCategories(categories.value, chosen.value, includeChildren.value))
const processed = computed(() => (job.value?.imported || 0) + (job.value?.skipped || 0) + (job.value?.failed || 0))
const percent = computed(() => job.value?.items_total ? Math.min(100, Math.round(processed.value / job.value.items_total * 100)) : 0)

function rememberJob(value) {
  recentJobs.value = [value, ...recentJobs.value.filter(item => item.id !== value.id)].sort((a, b) => b.id - a.id).slice(0, 20)
}

async function connect() {
  connecting.value = true
  error.value = ''
  connection.value = null
  categories.value = []
  chosen.value = []
  try {
    const { data } = await api.post('/imports/piwigo/connect', { url: form.url.trim(), username: form.username.trim(), password: form.password })
    if (disposed) return
    connection.value = data
    categories.value = data.categories
  } catch (err) { error.value = apiError(err) }
  finally { form.password = ''; connecting.value = false }
}

function selectVisible() {
  chosen.value = [...new Set([...chosen.value, ...visibleCategories.value.map(category => category.id)])]
}

async function loadJob(id) {
  const seq = ++statusSequence
  window.clearTimeout(timer)
  try {
    const { data } = await api.get(`/imports/piwigo/jobs/${id}`)
    if (disposed || seq !== statusSequence) return
    job.value = data
    rememberJob(data)
  } catch (err) {
    if (!disposed && seq === statusSequence) {
      error.value = apiError(err)
      if ([401, 403, 404].includes(err.response?.status)) {
        job.value = null
        recentJobs.value = recentJobs.value.filter(item => item.id !== id)
      }
    }
  }
  finally {
    if (!disposed && seq === statusSequence && job.value?.id === id && importIsActive(job.value)) {
      timer = window.setTimeout(() => loadJob(id), 2000)
    }
  }
}

async function startImport() {
  if (!connection.value || !albumId.value || !chosen.value.length) return
  starting.value = true
  error.value = ''
  try {
    const { data } = await api.post('/imports/piwigo/jobs', {
      connection_id: connection.value.connection_id, album_id: Number(albumId.value),
      category_ids: chosen.value.map(Number), include_children: includeChildren.value, notify_users: notifyUsers.value,
    })
    job.value = data
    rememberJob(data)
    await loadJob(data.id)
  } catch (err) { error.value = apiError(err) }
  finally { starting.value = false }
}

async function cancelImport() {
  if (!job.value || cancelling.value) return
  cancelling.value = true
  try {
    const { data } = await api.post(`/imports/piwigo/jobs/${job.value.id}/cancel`)
    job.value = data
    rememberJob(data)
  } catch (err) { error.value = apiError(err) }
  finally { cancelling.value = false }
}

onMounted(async () => {
  try {
    const [albumResponse, jobsResponse] = await Promise.all([api.get('/albums'), api.get('/imports/piwigo/jobs')])
    if (disposed) return
    albums.value = albumResponse.data
    recentJobs.value = jobsResponse.data
    const latest = recentJobs.value.find(importIsActive) || recentJobs.value[0]
    if (latest) { job.value = latest; await loadJob(latest.id) }
  } catch (err) { error.value = apiError(err) }
})
onBeforeUnmount(() => { disposed = true; statusSequence++; window.clearTimeout(timer); form.password = '' })
</script>

<template>
  <AppShell>
    <div class="page">
      <header class="page-head">
        <div class="page-head__text">
          <span class="eyebrow">{{ $t('Administrator import tool') }}</span>
          <h1 class="page-title">{{ $t('Import from Piwigo') }}</h1>
          <p class="page-sub">{{ $t('Copy selected Piwigo categories and their photos or videos into a MeMenTos album.') }}</p>
        </div>
        <RouterLink :to="{ name: 'albums' }" class="btn btn--yellow"><Icon name="arrowLeft" :size="18" />{{ $t('All albums') }}</RouterLink>
      </header>

      <p v-if="error" class="import-error" role="alert">{{ $t(error) }}</p>
      <div class="import-layout">
        <section class="panel panel__pad">
          <h2>{{ $t('1. Connect to Piwigo') }}</h2>
          <p class="import-note">{{ $t('Use the gallery base URL. Credentials are used only for this temporary server-side connection and are never saved in import history.') }}</p>
          <p v-if="insecureApp" class="import-note"><strong>{{ $t('This MeMenTos connection is not secure. Open the app over HTTPS or localhost before entering private Piwigo credentials.') }}</strong></p>
          <form class="stack" @submit.prevent="connect">
            <div class="field"><label for="piwigo-url">{{ $t('Piwigo gallery URL') }}</label><input id="piwigo-url" v-model="form.url" class="input" type="url" maxlength="2048" placeholder="https://photos.example.com/piwigo/" required :disabled="connecting || busy" /></div>
            <div class="field"><label for="piwigo-user">{{ $t('Piwigo username (optional)') }}</label><input id="piwigo-user" v-model="form.username" class="input" autocomplete="off" maxlength="200" :disabled="connecting || busy" /></div>
            <div class="field"><label for="piwigo-password">{{ $t('Piwigo password') }}</label><input id="piwigo-password" v-model="form.password" class="input" type="password" autocomplete="off" maxlength="1000" :disabled="connecting || busy" /></div>
            <p class="field__hint">{{ $t('Leave the account fields empty for public categories. Use HTTPS for private content. LAN hosts must be allowed in PIWIGO_ALLOWED_HOSTS on the server.') }}</p>
            <button class="btn btn--primary" type="submit" :disabled="connecting || busy"><span v-if="connecting" class="spinner"></span>{{ $t(connecting ? 'Connecting…' : 'Connect and load categories') }}</button>
          </form>
          <p v-if="connection" class="import-note" role="status">{{ $t('Connected to {url}', { url: connection.source_url }) }}</p>
        </section>

        <section class="panel panel__pad">
          <h2>{{ $t('2. Select categories and destination') }}</h2>
          <template v-if="connection">
            <div class="field"><label for="piwigo-filter">{{ $t('Filter Piwigo categories') }}</label><input id="piwigo-filter" v-model="filter" class="input" type="search" :disabled="busy" /></div>
            <div class="import-actions">
              <button class="btn btn--sm" type="button" :disabled="busy || !visibleCategories.length" @click="selectVisible">{{ $t('Select visible categories') }}</button>
              <button class="btn btn--sm btn--ghost" type="button" :disabled="busy || !chosen.length" @click="chosen = []">{{ $t('Clear selection') }}</button>
            </div>
            <div class="import-categories" :aria-label="$t('Piwigo categories')">
              <label v-for="category in visibleCategories" :key="category.id" class="checkbox import-category" :style="{ paddingLeft: `${Math.min(category.depth, 12) * 14 + 8}px` }">
                <input v-model="chosen" type="checkbox" :value="category.id" :disabled="busy" />
                <span>{{ category.name }}</span><small>{{ category.count }}</small>
              </label>
              <p v-if="!visibleCategories.length">{{ $t('No accessible categories found.') }}</p>
            </div>
            <label class="checkbox import-option"><input v-model="includeChildren" type="checkbox" :disabled="busy" />{{ $t('Include subcategories') }}</label>
            <p class="field__hint" role="status">{{ $t('{count} categories will be included.', { count: effectiveIds.length }) }}</p>
            <p v-if="chosen.length > 500" role="alert">{{ $t('Select at most 500 categories directly. Use Include subcategories for larger branches.') }}</p>
          </template>
          <p v-else class="import-note">{{ $t('Connect first to choose one or more Piwigo categories.') }}</p>
          <div class="field import-option">
            <label for="import-album">{{ $t('Destination album') }}</label>
            <select id="import-album" v-model="albumId" class="select" :disabled="busy"><option value="">{{ $t('Choose an album…') }}</option><option v-for="album in albums" :key="album.id" :value="String(album.id)">{{ album.name }}</option></select>
          </div>
          <p class="field__hint">{{ $t('Selected categories are added at the album root. Their selected subcategory structure is preserved. Existing local edits are not overwritten.') }}</p>
          <p class="import-note"><strong>{{ $t('Check destination access: imported media follows MeMenTos album permissions, not Piwigo privacy rules.') }}</strong></p>
          <label class="checkbox import-option"><input v-model="notifyUsers" type="checkbox" :disabled="busy" />{{ $t('Notify album users once when the import finishes') }}</label>
          <p class="field__hint">{{ $t('Repeated imports skip completed items. A Piwigo photo in multiple selected categories is copied once per category because each MeMenTos item has one category.') }}</p>
          <button class="btn btn--primary import-option" type="button" :disabled="!connection || !albumId || !chosen.length || chosen.length > 500 || busy || connecting" @click="startImport"><Icon name="download" :size="18" />{{ $t(starting ? 'Starting import…' : 'Start import') }}</button>
        </section>
      </div>

      <section v-if="job" class="panel panel__pad import-job" aria-live="polite">
        <div class="page-head">
          <div><h2>{{ $t('Import progress') }} #{{ job.id }}</h2><p>{{ $t(job.stage) }}</p></div>
          <button v-if="active" class="btn btn--danger" type="button" :disabled="job.cancel_requested || cancelling" @click="cancelImport">{{ $t(job.cancel_requested ? 'Cancellation requested' : 'Cancel import') }}</button>
          <RouterLink v-else :to="{ name: 'album', params: { id: job.album_id } }" class="btn btn--yellow">{{ $t('Open destination album') }}</RouterLink>
        </div>
        <p class="import-note">{{ job.source_url }}</p>
        <p v-if="job.cancel_requested && active">{{ $t('Cancellation takes effect after the current network or conversion operation. Imported items are kept.') }}</p>
        <div class="import-meter" role="progressbar" :aria-label="$t('Import progress')" aria-valuemin="0" aria-valuemax="100" :aria-valuenow="percent"><span :style="{ width: `${percent}%` }"></span></div>
        <p>{{ $t('{processed} of {total} items processed.', { processed, total: job.items_total }) }} · {{ $t('{done} of {total} categories ready.', { done: job.categories_done, total: job.categories_total }) }}</p>
        <div class="import-counts"><span>{{ $t('Imported') }}: {{ job.imported }}</span><span>{{ $t('Skipped') }}: {{ job.skipped }}</span><span>{{ $t('Failed') }}: {{ job.failed }}</span></div>
        <p v-if="job.current_file" class="import-filename">{{ job.current_file }}</p>
        <p class="field__hint">{{ $t('The import runs on the server. You may leave this page and return through import history. Keep the server running.') }}</p>
        <details v-if="job.errors.length"><summary>{{ $t('Import errors (up to 100 shown)') }}</summary><ul><li v-for="(entry, index) in job.errors" :key="index"><strong>{{ entry.file }}</strong> {{ $t(entry.error) }}</li></ul></details>
      </section>

      <section v-if="recentJobs.length" class="panel panel__pad import-job">
        <h2>{{ $t('Import history') }}</h2>
        <ul class="import-history"><li v-for="item in recentJobs" :key="item.id"><button class="btn btn--sm" type="button" @click="loadJob(item.id)">#{{ item.id }} · {{ $t(item.stage) }}</button><span>{{ formatDate(item.created_at, true) }}</span></li></ul>
      </section>
    </div>
  </AppShell>
</template>

<style scoped>
.import-layout { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.3fr); gap: 22px; align-items: start; }
h2 { margin: 0 0 12px; }
.import-note { font-size: 0.88rem; color: var(--ink-soft); overflow-wrap: anywhere; }
.import-error { padding: 16px; border: 2px solid var(--danger); border-radius: 12px; background: var(--pink-soft); }
.import-actions, .import-counts { display: flex; flex-wrap: wrap; gap: 10px; margin: 14px 0; }
.import-categories { max-height: 340px; overflow: auto; border: 2px solid var(--ink); border-radius: 12px; margin: 12px 0; }
.import-category { display: flex; padding: 9px 8px; border-bottom: 1px dashed var(--ink-soft); }
.import-category span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.import-category small { font-weight: 400; color: var(--ink-soft); }
.import-option { margin-top: 16px; }
.import-job { margin-top: 24px; }
.import-filename { overflow-wrap: anywhere; }
.import-meter { height: 14px; border: 2px solid var(--ink); border-radius: 999px; overflow: hidden; background: var(--paper); }
.import-meter span { display: block; height: 100%; background: var(--blue); transition: width 0.2s; }
.import-history { display: grid; gap: 12px; padding: 0; list-style: none; }
.import-history li { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; font-size: 0.85rem; }
@media (max-width: 850px) { .import-layout { grid-template-columns: 1fr; } }
</style>
