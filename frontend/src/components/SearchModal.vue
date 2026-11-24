<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api, { apiError } from '../api'
import { flattenTree, pluralize } from '../lib/format'
import { useAuthStore } from '../stores/auth'
import BaseModal from './BaseModal.vue'
import PhotoGrid from './PhotoGrid.vue'
import PhotoLightbox from './PhotoLightbox.vue'

const props = defineProps({ open: { type: Boolean, default: false } })
const emit = defineEmits(['close'])
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const albums = ref([])
const albumId = ref('')
const query = ref('')
const categories = ref([])
const photos = ref([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const loadingMore = ref(false)
const error = ref('')
const searched = ref(false)
const viewerOpen = ref(false)
const viewerIndex = ref(0)
let requestId = 0

const matchingCategories = computed(() => {
  const term = query.value.trim().toLowerCase()
  return searched.value && term ? categories.value.filter(node =>
    node.name.toLowerCase().includes(term) || (node.description || '').toLowerCase().includes(term),
  ) : []
})

async function loadCategories() {
  const id = Number(albumId.value)
  categories.value = []
  if (!id) return
  const { data } = await api.get(`/albums/${id}/tree`)
  if (Number(albumId.value) === id && props.open) categories.value = flattenTree(data.tree)
}

function resetResults() {
  requestId++
  photos.value = []
  total.value = 0
  page.value = 1
  searched.value = false
  error.value = ''
  loading.value = false
  loadingMore.value = false
}

async function search(append = false) {
  if (!albumId.value || !query.value.trim()) return
  const seq = ++requestId
  error.value = ''
  searched.value = true
  if (append) loadingMore.value = true
  else { loading.value = true; photos.value = []; total.value = 0 }
  const nextPage = append ? page.value + 1 : 1
  try {
    const { data } = await api.get('/photos', {
      params: { album_id: Number(albumId.value), q: query.value.trim(), page: nextPage, page_size: 36 },
    })
    if (seq !== requestId) return
    photos.value = append ? [...photos.value, ...data.items] : data.items
    total.value = data.total
    page.value = nextPage
  } catch (err) {
    if (seq === requestId) error.value = apiError(err)
  } finally {
    if (seq === requestId) { loading.value = false; loadingMore.value = false }
  }
}

async function changeAlbum() {
  resetResults()
  try { await loadCategories() } catch (err) { error.value = apiError(err) }
}

function openCategory(id) {
  emit('close')
  router.push({ name: 'album', params: { id: albumId.value }, query: { category: String(id) } })
}

watch(() => props.open, async (open) => {
  resetResults()
  viewerOpen.value = false
  if (!open) return
  query.value = ''
  try {
    const { data } = await api.get('/albums')
    if (!props.open) return
    albums.value = data
    const preferred = Number(route.params.id || auth.albumId)
    albumId.value = String(data.find(album => album.id === preferred)?.id || data[0]?.id || '')
    await loadCategories()
  } catch (err) { if (props.open) error.value = apiError(err) }
})
onBeforeUnmount(() => { requestId++ })
</script>

<template>
  <BaseModal :open="open && !viewerOpen" title="Search" subtitle="Find categories, photos and videos anywhere in the selected album." size="lg" @close="emit('close')">
    <form class="search-form" @submit.prevent="search(false)">
      <div class="field">
        <label for="search-album">{{ $t('Album') }}</label>
        <select id="search-album" v-model="albumId" class="select" :disabled="albums.length < 2" @change="changeAlbum">
          <option v-for="album in albums" :key="album.id" :value="String(album.id)">{{ album.name }}</option>
        </select>
      </div>
      <div class="field">
        <label for="album-search">{{ $t('Search terms') }}</label>
        <input id="album-search" v-model="query" class="input" type="search" maxlength="200"
          :placeholder="$t('Title, filename, description or tags…')" @input="resetResults" />
      </div>
      <button class="btn btn--primary" type="submit" :disabled="!albumId || !query.trim() || loading">{{ $t('Search') }}</button>
    </form>
    <p v-if="error" role="alert">{{ $t(error) }}</p>
    <template v-else-if="searched">
      <p class="search-summary" role="status">{{ loading ? $t('Searching…') : `${pluralize(total, 'item')} · ${pluralize(matchingCategories.length, 'category', 'categories')}` }}</p>
      <PhotoGrid :photos="photos" :categories="matchingCategories" :loading="loading"
        :can-load-more="photos.length < total" :loading-more="loadingMore"
        @open-category="openCategory" @open="(_, index) => { viewerIndex = index; viewerOpen = true }"
        @load-more="search(true)">
        <template #empty><p>{{ $t('No matching categories, photos or videos.') }}</p></template>
      </PhotoGrid>
    </template>
    <p v-else class="search-summary">{{ $t('Enter a search term to find photos and categories. Your current album view stays unchanged.') }}</p>
  </BaseModal>
  <PhotoLightbox :open="open && viewerOpen" :photos="photos" :start-index="viewerIndex" @close="viewerOpen = false" />
</template>

<style scoped>
.search-form { display: flex; flex-direction: column; gap: 12px; }
.search-form > button { align-self: flex-start; }
.search-summary { font-size: 0.85rem; color: var(--ink-soft); margin: 18px 0; }
</style>
