<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import api, { apiError } from '../api'
import {
  accentColor,
  descendantIds,
  findNode,
  flattenTree,
  pluralize,
} from '../lib/format'
import { useAuthStore } from '../stores/auth'
import { useToastStore } from '../stores/toast'
import AppShell from '../components/AppShell.vue'
import BaseModal from '../components/BaseModal.vue'
import CategoryModal from '../components/CategoryModal.vue'
import AlbumCoverModal from '../components/AlbumCoverModal.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import EmptyState from '../components/EmptyState.vue'
import Icon from '../components/Icon.vue'
import PhotoEditModal from '../components/PhotoEditModal.vue'
import PhotoGrid from '../components/PhotoGrid.vue'
import PhotoLightbox from '../components/PhotoLightbox.vue'
import UploadModal from '../components/UploadModal.vue'
import { t } from '../i18n'
import { useDirectMobilePicker } from '../lib/uploadFlow'
import FaceReviewModal from '../components/FaceReviewModal.vue'

const PAGE_SIZE = 36

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const toast = useToastStore()

const albumId = computed(() => Number(route.params.id))
const canEdit = computed(() => auth.canEdit)

const album = ref(null)
const albumCoverOpen = ref(false)
const treeData = ref({ tree: [], total_photos: 0, uncategorized: 0, category_count: 0 })
const photos = ref([])
const total = ref(0)
const currentPage = ref(1)
const loading = ref(true)
const loadingMore = ref(false)

const activeId = ref('root')
const sort = ref('newest')
const minRating = ref(0)
const reviewOpen = ref(false)
const reviewPhotoIds = ref([])
const reviewCategory = ref(null)
const reviewUncategorized = ref(false)
let pendingUploadReview = []


const selectionMode = ref(false)
const selected = ref([])

const uploadOpen = ref(false)
watch(uploadOpen, (open) => {
  if (!open && pendingUploadReview.length) {
    reviewPhotoIds.value = pendingUploadReview
    pendingUploadReview = []
    reviewCategory.value = null
    reviewUncategorized.value = false
    reviewOpen.value = true
  }
})
const uploader = ref(null)
const lightbox = reactive({ open: false, index: 0 })
const linkedPhoto = ref(null)
const lightboxPhotos = computed(() => linkedPhoto.value
  ? [linkedPhoto.value, ...photos.value.filter(photo => photo.id !== linkedPhoto.value.id)]
  : photos.value,
)

const categoryForm = reactive({ open: false, category: null, parentId: null })
const photoToEdit = ref(null)
const photoToDelete = ref(null)
const categoryToDelete = ref(null)
const bulkMoveOpen = ref(false)
const bulkTarget = ref('')
const busy = ref(false)
const deletingPhoto = ref(false)
const deletingCategory = ref(false)

let requestSeq = 0
let linkedRequestSeq = 0
let refreshAfterLightbox = false

const flatCategories = computed(() => flattenTree(treeData.value.tree))
const activeCategory = computed(() =>
  typeof activeId.value === 'number' ? findNode(treeData.value.tree, activeId.value) : null,
)
const canLoadMore = computed(() => photos.value.length < total.value)
const selectedCount = computed(() => selected.value.length)
const allLoadedSelected = computed(
  () => photos.value.length > 0 && photos.value.every((photo) => selected.value.includes(photo.id)),
)
const albumAccent = computed(() => accentColor(album.value?.accent))
const uploadCategory = computed(() => (typeof activeId.value === 'number' ? activeId.value : null))
const visibleCategories = computed(() =>
  activeId.value === 'root' ? treeData.value.tree : (activeCategory.value?.children || []),
)

function categoryFromRoute() {
  const id = Number(route.query.category)
  return Number.isSafeInteger(id) && id > 0 ? id : 'root'
}
const parentOptions = computed(() => {
  if (!categoryForm.category) return flatCategories.value
  const excluded = new Set(descendantIds(categoryForm.category))
  return flatCategories.value.filter((category) => !excluded.has(category.id))
})

async function loadAlbum() {
  const { data } = await api.get(`/albums/${albumId.value}`)
  album.value = data
}

async function loadTree() {
  const { data } = await api.get(`/albums/${albumId.value}/tree`)
  treeData.value = data
}

async function fetchPhotos(page = 1, append = false) {
  const seq = ++requestSeq
  if (append) loadingMore.value = true
  else loading.value = true
  try {
    const params = {
      album_id: albumId.value,
      page,
      page_size: PAGE_SIZE,
      sort: sort.value,
    }
    if (minRating.value > 0) params.min_rating = minRating.value
    if (activeId.value === 'root') {
      params.uncategorized = true
    } else if (typeof activeId.value === 'number') {
      params.category_id = activeId.value
      params.include_descendants = false
    }
    const { data } = await api.get('/photos', { params })
    if (seq !== requestSeq) return
    if (append) photos.value = [...photos.value, ...data.items]
    else photos.value = data.items
    total.value = data.total
    currentPage.value = page
  } catch (error) {
    if (seq === requestSeq) toast.error(apiError(error))
  } finally {
    if (seq === requestSeq) {
      loading.value = false
      loadingMore.value = false
    }
  }
}

async function init() {
  reviewOpen.value = false
  pendingUploadReview = []
  linkedRequestSeq++
  linkedPhoto.value = null
  lightbox.open = false
  refreshAfterLightbox = false
  activeId.value = categoryFromRoute()
  sort.value = 'newest'
  minRating.value = 0
  selectionMode.value = false
  selected.value = []
  photos.value = []
  total.value = 0
  currentPage.value = 1
  album.value = null
  loading.value = true
  try {
    await Promise.all([loadAlbum(), loadTree(), fetchPhotos(1, false)])
    await openLinkedPhoto()
  } catch (error) {
    toast.error(apiError(error))
    if (error?.response?.status === 403 || error?.response?.status === 404) {
      router.replace(auth.isAdmin ? { name: 'albums' } : { name: 'account' })
    }
  }
}

function selectCategory(id) {
  linkedRequestSeq++
  linkedPhoto.value = null
  lightbox.open = false
  refreshAfterLightbox = false
  activeId.value = id
  router.replace({ query: { ...route.query, photo: undefined, category: id === 'root' ? undefined : String(id) } })
  selectionMode.value = false
  selected.value = []
  fetchPhotos(1, false)
}

function changeSort() {
  fetchPhotos(1, false)
}

function loadMore() {
  if (!canLoadMore.value || loadingMore.value) return
  fetchPhotos(currentPage.value + 1, true)
}

function toggleSelect(id) {
  if (selected.value.includes(id)) {
    selected.value = selected.value.filter((item) => item !== id)
  } else {
    selected.value = [...selected.value, id]
  }
}

function toggleSelectionMode() {
  selectionMode.value = !selectionMode.value
  if (!selectionMode.value) selected.value = []
}

function toggleSelectAll() {
  if (allLoadedSelected.value) selected.value = []
  else selected.value = photos.value.map((photo) => photo.id)
}

function openPhoto(photo, index) {
  linkedPhoto.value = null
  lightbox.index = index
  lightbox.open = true
}

function closeLightbox() {
  linkedRequestSeq++
  lightbox.open = false
  linkedPhoto.value = null
  if (route.query.photo) {
    router.replace({ query: { ...route.query, photo: undefined } })
  }
  if (refreshAfterLightbox) {
    refreshAfterLightbox = false
    fetchPhotos(1, false)
  }
}

async function openLinkedPhoto() {
  const id = Number(route.query.photo)
  const seq = ++linkedRequestSeq
  const expectedAlbum = albumId.value
  if (!Number.isSafeInteger(id) || id < 1) return
  try {
    const { data } = await api.get(`/photos/${id}`)
    if (seq !== linkedRequestSeq || expectedAlbum !== albumId.value) return
    if (data.album_id !== expectedAlbum) return
    linkedPhoto.value = data
    lightbox.index = 0
    lightbox.open = true
  } catch (error) {
    if (seq !== linkedRequestSeq) return
    toast.error(error?.response?.status === 404 ? 'This photo is no longer available.' : apiError(error))
  }
}

function openUpload() {
  if (useDirectMobilePicker() && uploader.value) uploader.value.openPicker(uploadCategory.value)
  else uploadOpen.value = true
}

async function onUploaded(result) {
  pendingUploadReview = (result?.photos || []).filter(photo => !photo.is_video).map(photo => photo.id)
  if (!uploadOpen.value && pendingUploadReview.length) {
    reviewPhotoIds.value = pendingUploadReview
    pendingUploadReview = []
    reviewCategory.value = null
    reviewUncategorized.value = false
    reviewOpen.value = true
  }
  await Promise.all([loadTree(), loadAlbum(), fetchPhotos(1, false)])
}

function openFaceReview() {
  reviewPhotoIds.value = []
  reviewCategory.value = typeof activeId.value === 'number' ? activeId.value : null
  reviewUncategorized.value = activeId.value === 'root'
  reviewOpen.value = true
}

async function scanCategory() {
  if (busy.value) return
  busy.value = true
  try {
    await api.post('/faces/scan', { album_id: albumId.value,
      category_id: typeof activeId.value === 'number' ? activeId.value : null,
      uncategorized: activeId.value === 'root', include_descendants: true })
    openFaceReview()
  } catch (error) { toast.error(apiError(error)) }
  finally { busy.value = false }
}

function openCategoryCreate(parentId = null) {
  categoryForm.category = null
  categoryForm.parentId = parentId
  categoryForm.open = true
}

function openCategoryEdit(node) {
  categoryForm.category = node
  categoryForm.parentId = node.parent_id
  categoryForm.open = true
}

async function onCategorySaved() {
  await Promise.all([loadTree(), loadAlbum()])
}

function requestCategoryDelete(node) {
  categoryForm.open = false
  categoryToDelete.value = node
}

async function confirmCategoryDelete() {
  if (!categoryToDelete.value) return
  deletingCategory.value = true
  try {
    const { data } = await api.delete(`/categories/${categoryToDelete.value.id}`)
    toast.success(data.detail || 'Category deleted.')
    if (
      typeof activeId.value === 'number' &&
      descendantIds(categoryToDelete.value).includes(activeId.value)
    ) {
      activeId.value = categoryToDelete.value.parent_id ?? 'root'
      router.replace({ query: { ...route.query, category: activeId.value === 'root' ? undefined : String(activeId.value) } })
    }
    categoryToDelete.value = null
    await Promise.all([loadTree(), loadAlbum(), fetchPhotos(1, false)])
  } catch (error) {
    toast.error(apiError(error))
  } finally {
    deletingCategory.value = false
  }
}

async function onDropPhoto({ photoId, categoryId }) {
  if (!canEdit.value) return
  try {
    await api.post('/photos/bulk-move', { photo_ids: [photoId], category_id: categoryId })
    const target = categoryId ? findNode(treeData.value.tree, categoryId)?.name : 'Uncategorized'
    toast.success(t('Photo moved to {name}.', { name: categoryId ? target : t(target) }))
    await Promise.all([loadTree(), fetchPhotos(currentPage.value, false)])
  } catch (error) {
    toast.error(apiError(error))
  }
}

function openBulkMove() {
  bulkTarget.value = ''
  bulkMoveOpen.value = true
}

async function confirmBulkMove() {
  if (!selected.value.length) return
  busy.value = true
  try {
    const { data } = await api.post('/photos/bulk-move', {
      photo_ids: selected.value,
      category_id: bulkTarget.value ? Number(bulkTarget.value) : null,
    })
    toast.success(data.detail || 'Photos moved.')
    bulkMoveOpen.value = false
    selectionMode.value = false
    selected.value = []
    await Promise.all([loadTree(), fetchPhotos(1, false)])
  } catch (error) {
    toast.error(apiError(error))
  } finally {
    busy.value = false
  }
}

function requestBulkDelete() {
  if (!selected.value.length) return
  photoToDelete.value = { bulk: true, ids: [...selected.value] }
}

function requestPhotoDelete(photo) {
  photoToDelete.value = photo
}

async function confirmPhotoDelete() {
  const target = photoToDelete.value
  if (!target) return
  deletingPhoto.value = true
  try {
    if (target.bulk) {
      const { data } = await api.post('/photos/bulk-delete', { photo_ids: target.ids })
      toast.success(data.detail || 'Photos deleted.')
      selectionMode.value = false
      selected.value = []
    } else {
      await api.delete(`/photos/${target.id}`)
      toast.success(target.is_video ? 'Video deleted.' : 'Photo deleted.')
    }
    photoToDelete.value = null
    closeLightbox()
    await Promise.all([loadTree(), loadAlbum()])
    if (photos.value.length <= (target.bulk ? target.ids.length : 1) && currentPage.value > 1) {
      await fetchPhotos(currentPage.value - 1, false)
    } else {
      await fetchPhotos(currentPage.value, false)
    }
  } catch (error) {
    toast.error(apiError(error))
  } finally {
    deletingPhoto.value = false
  }
}

async function onPhotoSaved(updated) {
  if (linkedPhoto.value?.id === updated.id) linkedPhoto.value = updated
  const index = photos.value.findIndex((photo) => photo.id === updated.id)
  const previous = index >= 0 ? photos.value[index] : null
  const categoryChanged = Boolean(previous) && previous.category_id !== updated.category_id
  const ratingChanged = Boolean(previous) && (previous.rating || 0) !== (updated.rating || 0)
  if (index >= 0) photos.value[index] = updated
  loadTree()
  loadAlbum()
  if (categoryChanged) {
    lightbox.open = false
    refreshAfterLightbox = false
    await fetchPhotos(1, false)
  } else if (ratingChanged && (sort.value === 'rating' || minRating.value > 0)) {
    if (lightbox.open) refreshAfterLightbox = true
    else await fetchPhotos(1, false)
  }
}

function openPhotoEdit(photo) {
  photoToEdit.value = photo
}

const deletePhotoMessage = computed(() => {
  const target = photoToDelete.value
  if (!target) return ''
  if (target.bulk) {
    return t('Delete photos warning', { photos: pluralize(target.ids.length, 'item') })
  }
  return t('Delete photo warning', { name: target.title || target.original_name })
})

watch(albumId, () => {
  if (albumId.value) init()
})

watch(() => route.query.category, () => {
  const id = categoryFromRoute()
  if (id !== activeId.value) {
    activeId.value = id
    selectionMode.value = false
    selected.value = []
    fetchPhotos(1, false)
  }
})

watch(() => [route.query.photo, route.query.notification], () => {
  if (album.value) openLinkedPhoto()
})

onBeforeUnmount(() => { linkedRequestSeq++ })

onMounted(() => {
  if (albumId.value) init()
})

</script>

<template>
  <AppShell>
    <div class="album-page">
      <div class="album-top">
        <div class="album-top__nav">
          <RouterLink v-if="auth.isAdmin" :to="{ name: 'albums' }" class="btn btn--sm btn--ghost">
            <Icon name="arrowLeft" :size="16" /> {{ $t('All albums') }}
          </RouterLink>
          <span v-else class="badge badge--muted">
            <Icon name="shield" :size="13" /> {{ $t('{role} access', { role: $t(auth.roleLabel) }) }}
          </span>
        </div>

        <section
          v-if="album"
          class="album-banner"
          :style="{ '--accent': albumAccent }"
        >
          <div class="album-banner__text">
            <span class="eyebrow">{{ $t('Album') }}</span>
            <h1>{{ album.name }}</h1>
            <p>{{ album.description || $t('A colorful home for your photos.') }}</p>
            <div class="album-banner__meta">
              <span><Icon name="image" :size="15" /> {{ pluralize(album.photo_count, 'item') }}</span>
              <span><Icon name="folder" :size="15" /> {{ pluralize(album.category_count, 'category', 'categories') }}</span>
              <span><Icon name="users" :size="15" /> {{ pluralize(album.member_count, 'person', 'people') }}</span>
              <span v-if="!canEdit" class="badge badge--viewer">{{ $t('Read-only') }}</span>
            </div>
          </div>
          <div class="album-banner__actions">
            <button v-if="canEdit" class="btn btn--ghost" type="button" @click="albumCoverOpen = true">
              <Icon name="image" :size="18" /> {{ $t('Album thumbnail') }}
            </button>
            <button v-if="canEdit" class="btn btn--ghost" type="button" @click="openCategoryCreate(uploadCategory)">
              <Icon name="folderPlus" :size="18" /> {{ $t('New category') }}
            </button>
            <button v-if="canEdit" class="btn btn--primary" type="button" @click="openUpload">
              <Icon name="upload" :size="18" /> {{ $t('Upload photos and videos') }}
            </button>
          </div>
          <span class="banner-shape banner-shape--circle"></span>
          <span class="banner-shape banner-shape--triangle"></span>
          <span class="banner-shape banner-shape--dots"></span>
        </section>

        <div v-else-if="loading" class="album-banner album-banner--loading">
          <div class="skeleton" style="width: 42%; height: 34px"></div>
          <div class="skeleton" style="width: 62%; height: 16px; margin-top: 12px"></div>
        </div>
      </div>

      <div class="workspace">
        <section class="workspace-main">
          <div class="toolbar panel">
            <div class="toolbar__row">
              <div v-if="activeCategory" class="current-category">
                <h2>{{ activeCategory.name }}</h2>
                <button v-if="canEdit" class="icon-btn icon-btn--small" type="button"
                  :aria-label="$t('Edit current category')" @click="openCategoryEdit(activeCategory)">
                  <Icon name="edit" :size="16" />
                </button>
              </div>

              <div class="toolbar__tools">
                <button v-if="canEdit" type="button" class="btn btn--sm" :disabled="busy" @click="scanCategory">{{ $t('Detect faces') }}</button>
                <button v-if="canEdit" type="button" class="btn btn--sm btn--ghost" @click="openFaceReview">{{ $t('Review faces') }}</button>
                <select v-model="sort" class="select sort-select" :aria-label="$t('Sort photos and videos')" @change="changeSort">
                  <option value="newest">{{ $t('Newest first') }}</option>
                  <option value="oldest">{{ $t('Oldest first') }}</option>
                  <option value="name">{{ $t('By name') }}</option>
                  <option value="taken">{{ $t('Date taken') }}</option>
                  <option value="rating">{{ $t('Highest rated') }}</option>
                </select>
                <select v-model="minRating" class="select sort-select" :aria-label="$t('Filter by rating')" @change="changeSort">
                  <option :value="0">{{ $t('Any rating') }}</option>
                  <option v-for="stars in 5" :key="stars" :value="stars">
                    {{ $t('{count}+ stars', { count: stars }) }}
                  </option>
                </select>
                <button
                  v-if="canEdit && photos.length"
                  class="btn btn--sm"
                  :class="selectionMode ? 'btn--green' : ''"
                  type="button"
                  :aria-pressed="selectionMode"
                  @click="toggleSelectionMode"
                >
                  <Icon name="check" :size="15" />
                  {{ $t(selectionMode ? 'Done' : 'Select') }}
                </button>
              </div>
            </div>

            <div v-if="selectionMode" class="selection-bar">
              <strong>{{ selectedCount ? $t('{count} selected', { count: selectedCount }) : $t('Tap photos to select them') }}</strong>
              <button class="btn btn--sm btn--ghost" type="button" @click="toggleSelectAll">
                <Icon name="check" :size="14" />
                {{ $t(allLoadedSelected ? 'Clear selection' : 'Select all loaded') }}
              </button>
              <div class="selection-bar__actions">
                <button class="btn btn--sm" type="button" :disabled="!selectedCount" @click="openBulkMove">
                  <Icon name="move" :size="15" /> {{ $t('Move to…') }}
                </button>
                <button class="btn btn--sm btn--danger" type="button" :disabled="!selectedCount" @click="requestBulkDelete">
                  <Icon name="trash" :size="15" /> {{ $t('Delete') }}
                </button>
                <button class="icon-btn icon-btn--small" type="button" :aria-label="$t('Exit selection mode')" @click="toggleSelectionMode">
                  <Icon name="close" :size="16" />
                </button>
              </div>
            </div>
          </div>

          <PhotoGrid
            :photos="photos"
            :categories="visibleCategories"
            :show-category-up="Boolean(activeCategory)"
            :loading="loading"
            :selectable="selectionMode"
            :selected-ids="selected"
            :editable="canEdit"
            :loading-more="loadingMore"
            :can-load-more="canLoadMore"
            @open="openPhoto"
            @toggle-select="toggleSelect"
            @edit="openPhotoEdit"
            @delete="requestPhotoDelete"
            @load-more="loadMore"
            @open-category="selectCategory"
            @category-up="selectCategory(activeCategory?.parent_id ?? 'root')"
            @edit-category="openCategoryEdit"
            @delete-category="requestCategoryDelete"
            @drop-photo="onDropPhoto"
          >
            <template #empty>
              <EmptyState
                icon="image"
                title="This corner is empty"
                :message="
                  canEdit
                      ? 'Upload a few photos or create a category to start filling this space.'
                      : 'There are no photos here yet. Check back soon.'
                "
              >
                <template v-if="canEdit">
                  <button class="btn btn--sm btn--primary" type="button" @click="openUpload">
                    <Icon name="upload" :size="15" /> {{ $t('Upload photos and videos') }}
                  </button>
                  <button class="btn btn--sm btn--yellow" type="button" @click="openCategoryCreate(uploadCategory)">
                    <Icon name="folderPlus" :size="15" /> {{ $t('New category') }}
                  </button>
                </template>
              </EmptyState>
            </template>
          </PhotoGrid>
        </section>
      </div>
    </div>

    <UploadModal
      ref="uploader"
      :open="uploadOpen"
      :album-id="albumId"
      :categories="flatCategories"
      :default-category-id="uploadCategory"
      @close="uploadOpen = false"
      @show-progress="uploadOpen = true"
      @uploaded="onUploaded"
    />

    <FaceReviewModal :open="reviewOpen" :album-id="albumId" :photo-ids="reviewPhotoIds"
      :category-id="reviewCategory" :uncategorized="reviewUncategorized"
      @close="reviewOpen = false; fetchPhotos(1, false)" />

    <AlbumCoverModal v-if="album && canEdit" :key="album.id" :open="albumCoverOpen" :album="album"
      @close="albumCoverOpen = false" @saved="album = $event" />

    <CategoryModal
      :open="categoryForm.open"
      :album-id="albumId"
      :category="categoryForm.category"
      :parent-id="categoryForm.parentId"
      :parent-options="parentOptions"
      @close="categoryForm.open = false"
      @saved="onCategorySaved"
      @request-delete="requestCategoryDelete"
    />

    <PhotoEditModal
      :open="Boolean(photoToEdit)"
      :photo="photoToEdit"
      :categories="flatCategories"
      @close="photoToEdit = null"
      @saved="onPhotoSaved"
      @request-delete="photoToEdit = null; requestPhotoDelete($event)"
    />

    <PhotoLightbox
      :open="lightbox.open"
      :photos="lightboxPhotos"
      :start-index="lightbox.index"
      :editable="canEdit"
      @close="closeLightbox"
      @edit="openPhotoEdit"
      @delete="requestPhotoDelete"
      @rated="onPhotoSaved"
      @thumbnail-changed="onCategorySaved"
    />

    <ConfirmDialog
      :open="Boolean(photoToDelete)"
      :title="photoToDelete?.bulk ? 'Delete selected items?' : photoToDelete?.is_video ? 'Delete this video?' : 'Delete this photo?'"
      :message="deletePhotoMessage"
      :confirm-label="photoToDelete?.bulk ? 'Delete' : photoToDelete?.is_video ? 'Delete video' : 'Delete photo'"
      :busy="deletingPhoto"
      @close="photoToDelete = null"
      @confirm="confirmPhotoDelete"
    />

    <ConfirmDialog
      :open="Boolean(categoryToDelete)"
      title="Delete this category?"
      :message="
        categoryToDelete
          ? $t('Delete category warning', { name: categoryToDelete.name, target: $t(categoryToDelete.parent_id ? 'the parent category' : 'Uncategorized') })
          : ''
      "
      confirm-label="Delete category"
      :busy="deletingCategory"
      @close="categoryToDelete = null"
      @confirm="confirmCategoryDelete"
    />

    <BaseModal
      :open="bulkMoveOpen"
      title="Move photos"
      :subtitle="$t('{count} photo(s) will be filed in the category you choose.', { count: selectedCount })"
      @close="bulkMoveOpen = false"
    >
      <div class="field">
        <label for="bulk-target">{{ $t('Destination') }}</label>
        <select id="bulk-target" v-model="bulkTarget" class="select">
          <option value="">{{ $t('Uncategorized') }}</option>
          <option v-for="category in flatCategories" :key="category.id" :value="String(category.id)">
            {{ '— '.repeat(category.depth) }}{{ category.name }}
          </option>
        </select>
      </div>
      <template #footer>
        <button class="btn btn--ghost" type="button" :disabled="busy" @click="bulkMoveOpen = false">{{ $t('Cancel') }}</button>
        <button class="btn btn--green" type="button" :disabled="busy" @click="confirmBulkMove">
          <span v-if="busy" class="spinner spinner--small"></span>
          <Icon v-else name="move" :size="18" />
          {{ $t('Move photos') }}
        </button>
      </template>
    </BaseModal>

  </AppShell>
</template>

<style scoped>
.album-page {
  width: min(1440px, 100%);
  margin: 0 auto;
  padding: clamp(16px, 2.4vw, 28px) clamp(14px, 3vw, 32px) 20px;
}

.album-top__nav {
  margin-bottom: 12px;
}

.album-banner {
  position: relative;
  overflow: hidden;
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 22px;
  flex-wrap: wrap;
  padding: clamp(20px, 3vw, 32px);
  background: var(--paper);
  border: 3px solid var(--ink);
  border-radius: 24px;
  box-shadow: 7px 7px 0 var(--accent);
}

.album-banner--loading {
  display: block;
  min-height: 140px;
}

.album-banner__text {
  position: relative;
  z-index: 1;
  min-width: 0;
}

.album-banner__text h1 {
  margin: 0;
  font-size: clamp(1.8rem, 4.4vw, 2.9rem);
  line-height: 1.02;
}

.album-banner__text p {
  margin: 8px 0 0;
  color: var(--ink-soft);
  max-width: 62ch;
}

.album-banner__meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
  margin-top: 12px;
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--ink-soft);
}

.album-banner__meta span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.album-banner__actions {
  position: relative;
  z-index: 1;
  display: flex;
  flex-wrap: wrap;
  gap: 9px;
}

.banner-shape {
  position: absolute;
  pointer-events: none;
}

.banner-shape--circle {
  width: 220px;
  height: 220px;
  border-radius: 50%;
  background: var(--accent);
  opacity: 0.18;
  right: -60px;
  top: -100px;
}

.banner-shape--triangle {
  width: 0;
  height: 0;
  border-left: 60px solid transparent;
  border-right: 60px solid transparent;
  border-bottom: 100px solid var(--accent);
  opacity: 0.16;
  left: 44%;
  bottom: -46px;
  transform: rotate(12deg);
}

.banner-shape--dots {
  width: 110px;
  height: 70px;
  right: 30%;
  top: 16px;
  background-image: radial-gradient(var(--ink) 2px, transparent 2px);
  background-size: 12px 12px;
  opacity: 0.16;
  transform: rotate(6deg);
}

.workspace {
  margin-top: 22px;
}

.workspace-main {
  min-width: 0;
}

.toolbar {
  padding: 14px 16px;
  margin-bottom: 18px;
}

.toolbar__row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.current-category {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-top: 2px;
}

.current-category h2 {
  margin: 0;
  font-size: clamp(1.3rem, 2.4vw, 1.65rem);
}

.toolbar__tools {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.sort-select {
  width: auto;
  padding: 8px 34px 8px 12px;
  font-size: 0.86rem;
  border-width: 2px;
}

.selection-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-top: 12px;
  padding: 9px 12px;
  background: var(--green-soft);
  border: 2px dashed var(--ink);
  border-radius: 12px;
  font-size: 0.84rem;
}

.selection-bar strong {
  font-size: 0.84rem;
}

.selection-bar__actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
  flex-wrap: wrap;
}

.spinner--small {
  width: 15px;
  height: 15px;
  border-width: 2px;
}

@media (max-width: 760px) {
  .album-banner {
    align-items: flex-start;
  }

  .album-banner__actions {
    width: 100%;
  }

  .album-banner__actions .btn {
    flex: 1;
  }

  .toolbar__tools {
    width: 100%;
  }

  .sort-select {
    flex: 0 0 auto;
  }

  .selection-bar__actions {
    width: 100%;
    margin-left: 0;
  }

  .selection-bar__actions .btn {
    flex: 1;
  }
}

@media (max-width: 460px) {
  .album-page {
    padding-left: 12px;
    padding-right: 12px;
  }

  .toolbar {
    padding: 12px;
  }

  .toolbar__tools .btn {
    padding: 6px 10px;
  }
}
</style>
