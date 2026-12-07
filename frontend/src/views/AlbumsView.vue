<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import api, { apiError, mediaUrl } from '../api'
import { ACCENTS, ACCENT_KEYS, accentColor, formatBytes, pluralize } from '../lib/format'
import { useToastStore } from '../stores/toast'
import AppShell from '../components/AppShell.vue'
import BaseModal from '../components/BaseModal.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import Icon from '../components/Icon.vue'
import CategoryThumbnailPicker from '../components/CategoryThumbnailPicker.vue'
import { t } from '../i18n'

const toast = useToastStore()

const albums = ref([])
const stats = ref(null)
const loading = ref(true)
const modalOpen = ref(false)
const editing = ref(null)
const saving = ref(false)
const deleteTarget = ref(null)
const deleting = ref(false)

const form = reactive({ name: '', description: '', accent: 'pink', thumbnailPhotoIds: [] })

const modalTitle = computed(() => (editing.value ? 'Edit album' : 'Create a new album'))
const statsTiles = computed(() => [
  { label: 'Albums', value: stats.value?.albums ?? 0, icon: 'albums', color: 'pink' },
  { label: 'Photos and videos', value: stats.value?.photos ?? 0, icon: 'image', color: 'yellow' },
  { label: 'People', value: stats.value?.users ?? 0, icon: 'users', color: 'green' },
  { label: 'Storage', value: formatBytes(stats.value?.storage_bytes ?? 0), icon: 'folder', color: 'blue' },
])

async function load() {
  loading.value = true
  try {
    const [albumResponse, statsResponse] = await Promise.all([
      api.get('/albums'),
      api.get('/stats'),
    ])
    albums.value = albumResponse.data
    stats.value = statsResponse.data
  } catch (error) {
    toast.error(apiError(error))
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = null
  form.name = ''
  form.description = ''
  form.accent = 'pink'
  form.thumbnailPhotoIds = []
  modalOpen.value = true
}

function openEdit(album) {
  editing.value = album
  form.name = album.name
  form.description = album.description || ''
  form.accent = album.accent || 'pink'
  form.thumbnailPhotoIds = album.thumbnail_photo_id ? [album.thumbnail_photo_id] : []
  modalOpen.value = true
}

async function save() {
  if (!form.name.trim()) {
    toast.error('Please give the album a name.')
    return
  }
  saving.value = true
  try {
    const payload = {
      name: form.name.trim(),
      description: form.description.trim() || null,
      accent: form.accent,
    }
    if (editing.value) {
      payload.thumbnail_photo_id = form.thumbnailPhotoIds[0] ?? null
      await api.patch(`/albums/${editing.value.id}`, payload)
      toast.success('Album updated.')
    } else {
      await api.post('/albums', payload)
      toast.success('Album created.')
    }
    modalOpen.value = false
    await load()
  } catch (error) {
    toast.error(apiError(error))
  } finally {
    saving.value = false
  }
}

async function confirmDelete() {
  if (!deleteTarget.value) return
  deleting.value = true
  try {
    await api.delete(`/albums/${deleteTarget.value.id}`)
    toast.success(t('Deleted “{name}”.', { name: deleteTarget.value.name }))
    deleteTarget.value = null
    await load()
  } catch (error) {
    toast.error(apiError(error))
  } finally {
    deleting.value = false
  }
}

function coverUrl(album) {
  if (!album.cover_photo_id) return ''
  const version = album.cover_version ? `&v=${album.cover_version}` : ''
  return `${mediaUrl(album.cover_photo_id, 'thumb')}${version}`
}

onMounted(load)
</script>

<template>
  <AppShell>
    <div class="page">
      <header class="page-head">
        <div class="page-head__text">
          <span class="eyebrow">{{ $t('Admin studio') }}</span>
          <h1 class="page-title">{{ $t('Your albums') }}</h1>
          <p class="page-sub">
            {{ $t('Create an album, assign members and viewers, then let everyone shape their own corner of the collection.') }}
          </p>
        </div>
        <div class="row row--wrap">
          <RouterLink :to="{ name: 'piwigo-import' }" class="btn btn--yellow"><Icon name="download" :size="18" /> {{ $t('Import from Piwigo') }}</RouterLink>
          <button class="btn btn--primary" type="button" @click="openCreate">
            <Icon name="plus" :size="18" /> {{ $t('New album') }}
          </button>
        </div>
      </header>

      <section class="stats-strip" :aria-label="$t('Overview')">
        <div v-for="tile in statsTiles" :key="tile.label" class="stat" :class="`stat--${tile.color}`">
          <span class="stat__icon"><Icon :name="tile.icon" :size="20" /></span>
          <div>
            <strong>{{ tile.value }}</strong>
            <span>{{ $t(tile.label) }}</span>
          </div>
        </div>
      </section>

      <div v-if="loading" class="loading-block">
        <span class="spinner spinner--lg"></span>
        <span>{{ $t('Loading albums…') }}</span>
      </div>

      <div v-else class="albums-grid">
        <article
          v-for="album in albums"
          :key="album.id"
          class="album-card"
          :style="{ '--accent': accentColor(album.accent) }"
        >
          <RouterLink :to="{ name: 'album', params: { id: album.id } }" class="album-card__cover">
            <img
              v-if="album.cover_photo_id"
              :src="coverUrl(album)"
              :alt="$t('Cover of {name}', { name: album.name })"
              loading="lazy"
            />
            <span v-else class="album-card__placeholder">
              <span class="ph-circle"></span>
              <span class="ph-triangle"></span>
              <span class="ph-bar"></span>
            </span>
            <span class="album-card__accent"></span>
          </RouterLink>

          <div class="album-card__body">
            <div class="album-card__title-row">
              <h2>{{ album.name }}</h2>
              <span class="badge badge--muted">{{ $t(album.accent) }}</span>
            </div>
            <p class="album-card__desc">{{ album.description || $t('No description yet.') }}</p>

            <div class="album-card__meta">
              <span><Icon name="image" :size="15" /> {{ pluralize(album.photo_count, 'item') }}</span>
              <span><Icon name="folder" :size="15" /> {{ pluralize(album.category_count, 'category', 'categories') }}</span>
              <span><Icon name="users" :size="15" /> {{ pluralize(album.member_count, 'person', 'people') }}</span>
            </div>

            <div class="album-card__actions">
              <RouterLink
                :to="{ name: 'album', params: { id: album.id } }"
                class="btn btn--sm btn--primary"
              >
                <Icon name="arrowRight" :size="16" /> {{ $t('Open') }}
              </RouterLink>
              <button class="icon-btn icon-btn--small" type="button" :aria-label="$t('Edit album')" @click="openEdit(album)">
                <Icon name="edit" :size="16" />
              </button>
              <button
                class="icon-btn icon-btn--small icon-btn--danger"
                type="button"
                :aria-label="$t('Delete album')"
                @click="deleteTarget = album"
              >
                <Icon name="trash" :size="16" />
              </button>
            </div>
          </div>
        </article>

        <button class="album-create" type="button" @click="openCreate">
          <span class="album-create__plus"><Icon name="plus" :size="30" :stroke-width="2.4" /></span>
          <strong>{{ $t('Start a new album') }}</strong>
          <span>{{ $t('Give a group its own colorful home.') }}</span>
        </button>
      </div>

      <section v-if="!loading && stats?.recent?.length" class="recent panel panel--lg">
        <div class="recent__head">
          <div>
            <span class="eyebrow eyebrow--blue">{{ $t('Fresh uploads') }}</span>
            <h2>{{ $t('Recently added') }}</h2>
          </div>
          <span class="muted small">{{ $t('Across every album') }}</span>
        </div>
        <div class="recent__strip">
          <RouterLink
            v-for="photo in stats.recent"
            :key="photo.id"
            :to="{ name: 'album', params: { id: photo.album_id }, query: { photo: photo.id } }"
            class="recent__item"
            :title="photo.title || photo.original_name"
          >
            <img :src="mediaUrl(photo.id, 'thumb')" :alt="photo.title || photo.original_name" loading="lazy" />
            <span>{{ photo.title || photo.original_name }}</span>
          </RouterLink>
        </div>
      </section>
    </div>

    <BaseModal
      :open="modalOpen"
      :title="modalTitle"
      subtitle="Albums group people, categories and photos."
      @close="modalOpen = false"
    >
      <form class="stack" @submit.prevent="save">
        <div class="field">
          <label for="album-name">{{ $t('Album name') }}</label>
          <input id="album-name" v-model="form.name" class="input" maxlength="160" :placeholder="$t('Summer road trip')" required />
        </div>
        <div class="field">
          <label for="album-description">{{ $t('Description') }}</label>
          <textarea
            id="album-description"
            v-model="form.description"
            class="textarea"
            maxlength="2000"
            :placeholder="$t('What is this album about?')"
          ></textarea>
        </div>
        <div class="field">
          <span class="field-label">{{ $t('Accent color') }}</span>
          <div class="accent-picker">
            <button
              v-for="key in ACCENT_KEYS"
              :key="key"
              type="button"
              class="accent-swatch"
              :class="{ 'is-selected': form.accent === key }"
              :style="{ background: ACCENTS[key].bg }"
              :aria-label="$t('{color} accent', { color: $t(key) })"
              :aria-pressed="form.accent === key"
              @click="form.accent = key"
            >
              <Icon v-if="form.accent === key" name="check" :size="16" :stroke-width="3" />
            </button>
          </div>
        </div>
        <CategoryThumbnailPicker v-if="modalOpen && editing" :key="editing.id"
          v-model="form.thumbnailPhotoIds" :album-id="editing.id" :max-selection="1" :disabled="saving" />
      </form>
      <template #footer>
        <button class="btn btn--ghost" type="button" @click="modalOpen = false">{{ $t('Cancel') }}</button>
        <button class="btn btn--primary" type="button" :disabled="saving" @click="save">
          <span v-if="saving" class="spinner spinner--small"></span>
          <Icon v-else name="check" :size="18" />
          {{ $t(editing ? 'Save changes' : 'Create album') }}
        </button>
      </template>
    </BaseModal>

    <ConfirmDialog
      :open="Boolean(deleteTarget)"
      title="Delete this album?"
      :message="deleteTarget ? $t('Delete album warning', { name: deleteTarget.name, photos: pluralize(deleteTarget.photo_count, 'item') }) : ''"
      confirm-label="Delete album"
      :busy="deleting"
      @close="deleteTarget = null"
      @confirm="confirmDelete"
    />
  </AppShell>
</template>

<style scoped>
.stats-strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 30px;
}

.stat {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  background: var(--paper);
  border: 2.5px solid var(--ink);
  border-radius: 16px;
  box-shadow: 3px 3px 0 var(--ink);
}

.stat__icon {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  border: 2.5px solid var(--ink);
  border-radius: 12px;
  flex: none;
}

.stat--pink .stat__icon {
  background: var(--pink);
  color: #fff;
}

.stat--yellow .stat__icon {
  background: var(--yellow);
}

.stat--green .stat__icon {
  background: var(--green);
}

.stat--blue .stat__icon {
  background: var(--blue);
  color: #fff;
}

.stat div {
  display: flex;
  flex-direction: column;
  line-height: 1.1;
}

.stat strong {
  font-family: var(--font-display);
  font-size: 1.35rem;
}

.stat span {
  font-size: 0.72rem;
  text-transform: uppercase;
  letter-spacing: 0.1em;
  font-weight: 700;
  color: var(--ink-soft);
}

.albums-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 24px;
}

.album-card {
  background: var(--paper);
  border: 2.5px solid var(--ink);
  border-radius: 20px;
  overflow: hidden;
  box-shadow: 6px 6px 0 var(--ink);
  display: flex;
  flex-direction: column;
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}

.album-card:hover {
  transform: translate(-2px, -2px);
  box-shadow: 8px 8px 0 var(--accent);
}

.album-card__cover {
  position: relative;
  display: block;
  aspect-ratio: 16 / 10;
  background: var(--accent);
  border-bottom: 2.5px solid var(--ink);
  overflow: hidden;
}

.album-card__cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 0.4s ease;
}

.album-card:hover .album-card__cover img {
  transform: scale(1.04);
}

.album-card__accent {
  position: absolute;
  inset: auto 0 0;
  height: 8px;
  background: var(--accent);
  border-top: 2px solid var(--ink);
}

.album-card__placeholder {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  background-image: radial-gradient(rgba(27, 27, 31, 0.22) 1.5px, transparent 1.5px);
  background-size: 18px 18px;
}

.ph-circle {
  position: absolute;
  width: 38%;
  aspect-ratio: 1;
  border-radius: 50%;
  background: var(--yellow);
  border: 3px solid var(--ink);
  left: 14%;
  top: 18%;
}

.ph-triangle {
  position: absolute;
  width: 0;
  height: 0;
  border-left: 46px solid transparent;
  border-right: 46px solid transparent;
  border-bottom: 78px solid var(--blue);
  right: 14%;
  bottom: 16%;
  transform: rotate(8deg);
}

.ph-bar {
  position: absolute;
  width: 34%;
  height: 18px;
  border: 3px solid var(--ink);
  border-radius: 999px;
  background: var(--paper);
  bottom: 16%;
  left: 12%;
  transform: rotate(-6deg);
}

.album-card__body {
  padding: 16px 18px 18px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  flex: 1;
}

.album-card__title-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.album-card__title-row h2 {
  margin: 0;
  font-size: 1.22rem;
  line-height: 1.15;
}

.album-card__desc {
  margin: 0;
  color: var(--ink-soft);
  font-size: 0.86rem;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.album-card__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  font-size: 0.76rem;
  color: var(--ink-soft);
  font-weight: 600;
}

.album-card__meta span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.album-card__actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: auto;
  padding-top: 10px;
}

.album-card__actions .btn {
  margin-right: auto;
}

.album-create {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 280px;
  padding: 24px;
  background: rgba(255, 253, 247, 0.6);
  border: 3px dashed var(--ink);
  border-radius: 20px;
  cursor: pointer;
  font-family: inherit;
  color: var(--ink);
  transition: background 0.15s ease, transform 0.15s ease;
}

.album-create:hover {
  background: var(--yellow-soft);
  transform: translateY(-2px);
}

.album-create__plus {
  display: grid;
  place-items: center;
  width: 62px;
  height: 62px;
  border: 2.5px solid var(--ink);
  border-radius: 50%;
  background: var(--yellow);
  box-shadow: 3px 3px 0 var(--ink);
  margin-bottom: 4px;
}

.album-create strong {
  font-family: var(--font-display);
  font-size: 1.05rem;
}

.album-create > span:last-child {
  color: var(--ink-soft);
  font-size: 0.84rem;
}

.recent {
  margin-top: 34px;
  padding: 20px 22px 22px;
}

.recent__head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}

.recent__head h2 {
  margin: 0;
  font-size: 1.3rem;
}

.recent__strip {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
  gap: 12px;
}

.recent__item {
  display: flex;
  flex-direction: column;
  gap: 6px;
  text-decoration: none;
  color: var(--ink);
  font-size: 0.76rem;
  font-weight: 600;
}

.recent__item img {
  aspect-ratio: 1;
  width: 100%;
  object-fit: cover;
  border: 2.5px solid var(--ink);
  border-radius: 12px;
  box-shadow: 2px 2px 0 var(--ink);
  transition: transform 0.16s ease;
}

.recent__item:hover img {
  transform: rotate(-2deg) scale(1.03);
}

.recent__item span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.accent-picker {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.accent-swatch {
  width: 40px;
  height: 40px;
  border: 2.5px solid var(--ink);
  border-radius: 12px;
  cursor: pointer;
  display: grid;
  place-items: center;
  color: var(--ink);
  box-shadow: 2px 2px 0 var(--ink);
  transition: transform 0.14s ease;
}

.accent-swatch:hover {
  transform: translateY(-2px);
}

.accent-swatch.is-selected {
  box-shadow: 0 0 0 3px var(--paper), 0 0 0 5.5px var(--ink);
}

@media (max-width: 900px) {
  .stats-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 560px) {
  .stat {
    padding: 10px 12px;
  }

  .stat__icon {
    width: 36px;
    height: 36px;
  }

  .stat strong {
    font-size: 1.1rem;
  }

  .albums-grid {
    grid-template-columns: 1fr;
    gap: 18px;
  }

  .album-create {
    min-height: 190px;
  }

  .recent {
    padding: 16px;
  }
}
</style>
