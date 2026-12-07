<script setup>
import { onBeforeUnmount, ref } from 'vue'
import api, { apiError, mediaUrl } from '../api'

const props = defineProps({
  modelValue: { type: Array, default: () => [] },
  albumId: { type: [Number, String], required: true },
  categoryId: { type: Number, default: null },
  maxSelection: { type: Number, default: 3 },
  disabled: Boolean,
})
const emit = defineEmits(['update:modelValue'])
const expanded = ref(false)
const photos = ref([])
const loading = ref(false)
const error = ref('')
const search = ref('')
const page = ref(1)
const pages = ref(1)
let generation = 0

async function load(targetPage = 1) {
  const seq = ++generation
  loading.value = true
  error.value = ''
  try {
    const { data } = await api.get('/photos', { params: {
      album_id: Number(props.albumId), category_id: props.categoryId ?? undefined,
      include_descendants: true, page: targetPage, page_size: 24,
      sort: 'rating', q: search.value.trim() || undefined,
    } })
    if (seq !== generation) return
    photos.value = data.items
    page.value = data.page
    pages.value = data.pages
  } catch (err) {
    if (seq === generation) error.value = apiError(err)
  } finally {
    if (seq === generation) loading.value = false
  }
}

function toggle(photoId) {
  if (props.disabled) return
  const ids = props.modelValue
  if (ids.includes(photoId)) emit('update:modelValue', ids.filter(id => id !== photoId))
  else if (props.maxSelection === 1) emit('update:modelValue', [photoId])
  else if (ids.length < props.maxSelection) emit('update:modelValue', [...ids, photoId])
}

function reset() {
  if (!props.disabled) emit('update:modelValue', [])
}

function expand() {
  expanded.value = !expanded.value
  if (expanded.value) load()
}

onBeforeUnmount(() => { generation++ })
</script>

<template>
  <div class="field">
    <span v-if="categoryId" class="field-label">{{ $t('Category thumbnails') }}</span>
    <span v-else class="field-label">{{ $t('Album thumbnail') }}</span>
    <span v-if="categoryId" class="field__hint">{{ $t('Choose up to three photos in display order, including photos from subcategories. Leave empty for automatic selection.') }}</span>
    <span v-else class="field__hint">{{ $t('Choose one photo from this album. Leave empty for automatic selection.') }}</span>
    <div v-if="modelValue.length" class="thumbnail-selection">
      <button v-for="(id, index) in modelValue" :key="id" type="button" class="thumbnail-choice"
        :disabled="disabled" :aria-label="$t('Remove thumbnail {number}', { number: index + 1 })" @click="toggle(id)">
        <img :src="mediaUrl(id, 'thumb')" alt="" />
        <span>{{ index + 1 }} ×</span>
      </button>
    </div>
    <span v-else class="field__hint">{{ $t('Automatic thumbnails') }}</span>
    <div class="thumbnail-actions">
      <button type="button" class="btn btn--sm btn--ghost" :disabled="disabled" :aria-expanded="expanded" @click="expand">
        {{ $t(expanded ? 'Hide photos' : 'Choose thumbnails') }}
      </button>
      <button v-if="modelValue.length" type="button" class="btn btn--sm btn--ghost" :disabled="disabled" @click="reset">
        {{ $t('Use automatic thumbnails') }}
      </button>
    </div>
    <div v-if="expanded" class="thumbnail-browser">
      <div class="thumbnail-actions">
        <input v-model="search" class="input" :placeholder="$t('Search photos')" :aria-label="$t('Search photos')"
          :disabled="disabled" @keydown.enter.prevent="load()" />
        <button type="button" class="btn btn--sm" :disabled="disabled || loading" @click="load()">{{ $t('Search') }}</button>
      </div>
      <p v-if="error" role="alert">{{ error }}</p>
      <p v-if="loading" role="status">{{ $t('Loading photos…') }}</p>
      <template v-else>
        <p v-if="!photos.length">{{ $t('No photos found.') }}</p>
        <div class="thumbnail-grid">
          <button v-for="photo in photos" :key="photo.id" type="button" class="thumbnail-choice"
            :class="{ 'is-selected': modelValue.includes(photo.id) }"
            :disabled="disabled || (maxSelection > 1 && modelValue.length >= maxSelection && !modelValue.includes(photo.id))"
            :aria-pressed="modelValue.includes(photo.id)" :aria-label="photo.title || photo.original_name"
            :title="photo.title || photo.original_name" @click="toggle(photo.id)">
            <img :src="mediaUrl(photo.id, 'thumb')" alt="" loading="lazy" />
            <span v-if="modelValue.includes(photo.id)">{{ modelValue.indexOf(photo.id) + 1 }}</span>
          </button>
        </div>
      </template>
      <div v-if="pages > 1" class="thumbnail-actions">
        <button type="button" class="btn btn--sm" :disabled="disabled || loading || page <= 1" @click="load(page - 1)">{{ $t('Previous') }}</button>
        <span>{{ page }} / {{ pages }}</span>
        <button type="button" class="btn btn--sm" :disabled="disabled || loading || page >= pages" @click="load(page + 1)">{{ $t('Next') }}</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.thumbnail-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.thumbnail-actions .input { flex: 1; min-width: 120px; }
.thumbnail-selection { display: flex; gap: 8px; }
.thumbnail-selection .thumbnail-choice { width: 80px; }
.thumbnail-browser { display: grid; gap: 12px; }
.thumbnail-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(72px, 1fr)); gap: 8px; }
.thumbnail-choice { position: relative; padding: 0; aspect-ratio: 1; overflow: hidden; border: 2px solid var(--ink); border-radius: 8px; cursor: pointer; background: var(--paper); }
.thumbnail-choice img { display: block; width: 100%; height: 100%; object-fit: cover; }
.thumbnail-choice span { position: absolute; bottom: 0; right: 0; padding: 2px 6px; background: var(--yellow); color: var(--ink); font-weight: 700; }
.thumbnail-choice.is-selected { outline: 3px solid var(--green); outline-offset: 1px; }
.thumbnail-choice:disabled { opacity: 0.5; cursor: default; }
</style>
