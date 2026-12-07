<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import api, { apiError, mediaUrl } from '../api'
import { formatBytes, formatDate, formatDuration } from '../lib/format'
import { useToastStore } from '../stores/toast'
import Icon from './Icon.vue'
import PhotoLocation from './PhotoLocation.vue'
import PhotoCameraInfo from './PhotoCameraInfo.vue'
import StarRating from './StarRating.vue'
import FaceReviewModal from './FaceReviewModal.vue'
import { lockScroll, unlockScroll } from '../lib/scrollLock'
import { t } from '../i18n'

const props = defineProps({
  open: { type: Boolean, default: false },
  photos: { type: Array, default: () => [] },
  startIndex: { type: Number, default: 0 },
  editable: { type: Boolean, default: false },
})
const emit = defineEmits(['close', 'edit', 'delete', 'rated', 'thumbnail-changed'])

const toast = useToastStore()
const ratingSaving = ref(false)
const faceReviewOpen = ref(false)
const scanningFaces = ref(false)
const thumbnailSaving = ref(false)

async function setCategoryThumbnail() {
  const photo = current.value
  if (!props.open || !props.editable || !photo?.category_id || thumbnailSaving.value) return
  thumbnailSaving.value = true
  try {
    await api.patch(`/categories/${photo.category_id}`, { thumbnail_photo_ids: [photo.id] })
    emit('thumbnail-changed')
    toast.success(t('Category thumbnail updated.'))
  } catch (error) {
    toast.error(apiError(error))
  } finally {
    thumbnailSaving.value = false
  }
}

async function detectFaces() {
  if (!current.value || scanningFaces.value) return
  scanningFaces.value = true
  try {
    await api.post('/faces/scan', { album_id: current.value.album_id, photo_ids: [current.value.id] })
    faceReviewOpen.value = true
  } catch (error) { toast.error(apiError(error)) }
  finally { scanningFaces.value = false }
}

async function refreshPeople() {
  if (!current.value) return
  const id = current.value.id
  try {
    const { data } = await api.get(`/photos/${id}`)
    emit('rated', data)
  } catch (error) { toast.error(apiError(error)) }
}
const index = ref(0)
const detailsOpen = ref(false)
const imageLoading = ref(true)
const imageFailed = ref(false)
const panel = ref(null)
const imageViewport = ref(null)
const slideDirection = ref('next')
const sliding = ref(false)
const motionPlaying = ref(false)
const motionPlayer = ref(null)
const motionError = ref('')

const current = computed(() => props.photos[index.value] || null)
const total = computed(() => props.photos.length)
const label = computed(() => current.value?.title || current.value?.original_name || t('Photo'))
const tags = computed(() =>
  (current.value?.tags || '')
    .split(',')
    .map((tag) => tag.trim())
    .filter(Boolean),
)
const dateLabel = computed(() =>
  formatDate(current.value?.taken_at || current.value?.created_at, true),
)

let lastActive = null
let touchStart = null
const scrollOwner = Symbol('lightbox')

function go(delta) {
  if (total.value < 2 || sliding.value) return
  stopMotion()
  slideDirection.value = delta > 0 ? 'next' : 'prev'
  sliding.value = true
  index.value = (index.value + delta + total.value) % total.value
  detailsOpen.value = false
}

function close() {
  stopMotion()
  emit('close')
}

function stopMotion() {
  motionPlayer.value?.pause()
  motionPlaying.value = false
}

async function toggleMotion() {
  if (motionPlaying.value) { stopMotion(); return }
  motionError.value = ''
  motionPlaying.value = true
  await nextTick()
  try { await motionPlayer.value?.play() }
  catch {
    stopMotion()
    motionError.value = 'The Live Photo video could not be played. Try downloading the original video.'
  }
}

watch(() => current.value?.id, () => { stopMotion(); motionError.value = ''; faceReviewOpen.value = false })
watch(() => props.open, (open) => { if (!open) faceReviewOpen.value = false })

async function setRating(value) {
  if (!props.editable || !current.value || ratingSaving.value) return
  ratingSaving.value = true
  try {
    const { data } = await api.patch(`/photos/${current.value.id}`, { rating: value })
    emit('rated', data)
    toast.success(t('Rating updated.'))
  } catch (error) {
    toast.error(apiError(error))
  } finally {
    ratingSaving.value = false
  }
}

function onVideoError(event) {
  if (Number(event.target.dataset.photoId) !== current.value?.id) return
  stopMotion()
  motionError.value = current.value?.is_video ? 'The video could not be played. Try downloading the original.' : 'The Live Photo video could not be played. Try downloading the original video.'
}

function onImageSettled(event, failed = false) {
  if (Number(event.target.dataset.photoId) !== current.value?.id) return
  imageLoading.value = false
  imageFailed.value = failed
}

function onKeydown(event) {
  if (!props.open || document.querySelector('.modal-backdrop')) return
  if (event.target.tagName === 'VIDEO' && event.key !== 'Escape') return
  if (event.key === 'Escape') {
    event.preventDefault()
    close()
  } else if (event.key === 'ArrowRight') {
    go(1)
  } else if (event.key === 'ArrowLeft') {
    go(-1)
  }
}

function onTouchStart(event) {
  if (event.target.tagName === 'VIDEO') { touchStart = null; return }
  if (event.touches.length !== 1) {
    touchStart = null
    return
  }
  const touch = event.changedTouches[0]
  touchStart = { x: touch.clientX, y: touch.clientY }
}

function onTouchEnd(event) {
  if (!touchStart) return
  const touch = event.changedTouches[0]
  const dx = touch.clientX - touchStart.x
  const dy = touch.clientY - touchStart.y
  touchStart = null
  if (Math.abs(dx) > 55 && Math.abs(dx) > Math.abs(dy) * 1.4) {
    go(dx < 0 ? 1 : -1)
  }
}

function preload() {
  for (const offset of [-1, 1]) {
    const photo = props.photos[(index.value + offset + total.value) % total.value]
    if (photo) {
      const image = new Image()
      image.src = mediaUrl(photo.id, 'display')
    }
  }
}

watch(
  () => props.open,
  async (open) => {
    if (open) {
      sliding.value = false
      touchStart = null
      index.value = Math.min(Math.max(props.startIndex, 0), Math.max(props.photos.length - 1, 0))
      detailsOpen.value = false
      imageLoading.value = true
      imageFailed.value = false
      lastActive = document.activeElement
      lockScroll(scrollOwner)
      await nextTick()
      if (imageViewport.value) imageViewport.value.scrollTop = 0
      panel.value?.focus()
      preload()
    } else {
      stopMotion()
      sliding.value = false
      touchStart = null
      unlockScroll(scrollOwner)
      if (lastActive && typeof lastActive.focus === 'function') lastActive.focus()
    }
  },
)

watch(index, () => {
  imageLoading.value = true
  imageFailed.value = false
  if (imageViewport.value) imageViewport.value.scrollTop = 0
  preload()
})

watch(
  () => props.photos.length,
  (length) => {
    if (!length) {
      if (props.open) emit('close')
      return
    }
    if (index.value > length - 1) {
      index.value = length - 1
      detailsOpen.value = false
    }
  },
)

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => {
  stopMotion()
  window.removeEventListener('keydown', onKeydown)
  unlockScroll(scrollOwner)
})
</script>

<template>
  <Teleport to="body">
    <Transition name="lb">
      <div v-if="open && current" class="lightbox" @click.self="close">
        <section class="lightbox__stage" @click.self="close">
          <header class="lightbox__top">
            <div class="lightbox__heading">
              <span class="lightbox__counter">{{ index + 1 }} / {{ total }}</span>
              <strong>{{ label }}</strong>
            </div>
            <div class="lightbox__tools">
              <button v-if="current.is_live_photo" class="lb-btn" type="button" :aria-pressed="motionPlaying"
                :title="$t(motionPlaying ? 'Show still photo' : 'Play Live Photo')"
                :aria-label="$t(motionPlaying ? 'Show still photo' : 'Play Live Photo')" @click.stop="toggleMotion">
                <Icon name="livePhoto" :size="22" />
              </button>
              <button
                class="lb-btn mobile-only"
                type="button"
                :aria-pressed="detailsOpen"
                :aria-label="$t('Toggle details')"
                @click.stop="detailsOpen = !detailsOpen"
              >
                <Icon name="info" :size="18" />
              </button>
              <a
                class="lb-btn"
                :href="mediaUrl(current.id, 'original')"
                :download="current.original_name"
                :title="$t('Download original')"
                :aria-label="$t('Download original')"
                @click.stop
              >
                <Icon name="download" :size="18" />
              </a>
              <button
                v-if="editable"
                class="lb-btn"
                type="button"
                :aria-label="$t(current.is_video ? 'Edit video' : 'Edit photo details')"
                @click.stop="emit('edit', current)"
              >
                <Icon name="edit" :size="18" />
              </button>
              <button v-if="editable && current.category_id" class="lb-btn" type="button"
                :disabled="thumbnailSaving" :title="$t('Use as category thumbnail')"
                :aria-label="$t('Use as category thumbnail')" @click.stop="setCategoryThumbnail">
                <Icon name="image" :size="18" />
              </button>
              <button class="lb-btn" type="button" :aria-label="$t('Close viewer')" @click.stop="close">
                <Icon name="close" :size="20" />
              </button>
            </div>
          </header>

          <div class="lightbox__main" @click.self="close">
            <button
              v-if="total > 1"
              class="lb-nav lb-nav--prev"
              type="button"
              :aria-label="$t('Previous photo')"
              @click.stop="go(-1)"
            >
              <Icon name="chevronLeft" :size="26" :stroke-width="2.6" />
            </button>

            <div
              ref="imageViewport"
              class="lightbox__image"
              @touchstart.passive="onTouchStart"
              @touchend.passive="onTouchEnd"
              @touchcancel="touchStart = null"
              @click.stop
            >
              <Transition :name="`photo-slide-${slideDirection}`" @after-enter="sliding = false" @enter-cancelled="sliding = false">
                <div :key="current.id" class="lightbox__slide">
              <span v-if="imageLoading && !imageFailed && !motionPlaying && !current.is_video" class="lightbox__loader">
                <span class="spinner spinner--lg"></span>
              </span>
              <div v-if="imageFailed" class="lightbox__error">
                <Icon name="warning" :size="30" />
                <p>{{ $t('This image could not be loaded.') }}</p>
                <a :href="mediaUrl(current.id, 'original')" target="_blank" rel="noopener" class="btn btn--sm btn--yellow">
                  {{ $t('Open original') }}
                </a>
              </div>
              <video v-if="current.is_video || motionPlaying" ref="motionPlayer" :data-photo-id="current.id" :src="mediaUrl(current.id, current.is_video ? 'video' : 'motion')"
                :poster="mediaUrl(current.id, 'display')" :aria-label="$t(current.is_video ? 'Video' : 'Live Photo')" controls playsinline preload="metadata"
                @ended="stopMotion" @error="onVideoError" @playing="motionError = ''" />
              <img v-else
                :data-photo-id="current.id"
                v-show="!imageFailed"
                :src="mediaUrl(current.id, 'display')"
                :alt="label"
                draggable="false"
                @load="onImageSettled($event)"
                @error="onImageSettled($event, true)"
              />
                </div>
              </Transition>
            </div>

            <button
              v-if="total > 1"
              class="lb-nav lb-nav--next"
              type="button"
              :aria-label="$t('Next photo')"
              @click.stop="go(1)"
            >
              <Icon name="chevronRight" :size="26" :stroke-width="2.6" />
            </button>
          </div>

          <footer class="lightbox__foot">
            <span v-if="current.is_video" class="lb-chip"><Icon name="video" :size="14" /> {{ $t('Video') }} · {{ formatDuration(current.duration_seconds) }}</span>
            <span v-if="current.is_live_photo" class="lb-chip"><Icon name="livePhoto" :size="14" /> {{ $t('Live Photo') }}</span>
            <span v-if="motionError" class="lb-chip" role="alert">{{ $t(motionError) }}</span>
            <span v-if="current.category_name" class="lb-chip">
              <Icon name="folder" :size="13" /> {{ current.category_name }}
            </span>
            <span v-if="current.rating" class="lb-chip"><Icon name="star" :size="13" /> {{ current.rating }}/5</span>
            <span v-if="dateLabel" class="lb-chip"><Icon name="camera" :size="13" /> {{ dateLabel }}</span>
            <span class="lb-hint hide-mobile">{{ $t('Use ← → to browse · Esc to close') }}</span>
          </footer>
        </section>

        <aside ref="panel" class="lightbox__panel" :class="{ 'is-open': detailsOpen }" tabindex="-1" @click.stop>
          <div class="panel-mobile-head mobile-only">
            <strong>{{ $t(current.is_video ? 'Video details' : 'Photo details') }}</strong>
            <button class="icon-btn icon-btn--small" type="button" :aria-label="$t('Close details')" @click="detailsOpen = false">
              <Icon name="close" :size="16" />
            </button>
          </div>

          <span class="eyebrow eyebrow--blue">{{ $t(current.is_video ? 'Video details' : 'Photo details') }}</span>
          <h2>{{ label }}</h2>

          <p v-if="current.description" class="lightbox__desc">{{ current.description }}</p>
          <p v-else class="lightbox__desc lightbox__desc--muted">{{ $t('No description added yet.') }}</p>

          <div class="lightbox__rating" :aria-busy="ratingSaving">
            <span class="lightbox__rating-label">{{ $t('Rating') }}</span>
            <StarRating
              v-if="editable"
              :model-value="current.rating || 0"
              :editable="!ratingSaving"
              :size="24"
              @update:model-value="setRating"
            />
            <StarRating v-else-if="current.rating" :model-value="current.rating" :size="20" />
            <span v-else class="lightbox__rating-empty">{{ $t('Not rated yet') }}</span>
          </div>

          <dl class="lightbox__facts">
            <div v-if="current.is_video"><dt>{{ $t('Duration') }}</dt><dd>{{ formatDuration(current.duration_seconds) }}</dd></div>
            <div>
              <dt>{{ $t('Category') }}</dt>
              <dd>{{ current.category_name || $t('Uncategorized') }}</dd>
            </div>
            <div>
              <dt>{{ $t('Uploaded by') }}</dt>
              <dd>{{ current.uploader_name || $t('Unknown') }}</dd>
            </div>
            <div>
              <dt>{{ $t('Added') }}</dt>
              <dd>{{ formatDate(current.created_at) || '—' }}</dd>
            </div>
            <div>
              <dt>{{ $t('Taken') }}</dt>
              <dd>{{ formatDate(current.taken_at, true) || $t('Not set') }}</dd>
            </div>
            <div>
              <dt>{{ $t('Dimensions') }}</dt>
              <dd>{{ current.width && current.height ? `${current.width} × ${current.height}` : '—' }}</dd>
            </div>
            <div>
              <dt>{{ $t('File size') }}</dt>
              <dd>{{ formatBytes(current.size_bytes) }}</dd>
            </div>
            <div class="span-2">
              <dt>{{ $t('File name') }}</dt>
              <dd class="mono">{{ current.original_name }}</dd>
            </div>
            <div v-if="!current.is_video" class="span-2">
              <dt>{{ $t('Location (GPS)') }}</dt>
              <dd><PhotoLocation :photo="current" /></dd>
            </div>
          </dl>

          <PhotoCameraInfo v-if="!current.is_video" :photo="current" />

          <div v-if="current.people?.length" class="lightbox__tags">
            <span class="eyebrow">{{ $t('People in photo') }}</span>
            <span v-for="name in current.people" :key="name" class="badge badge--muted">{{ name }}</span>
          </div>
          <div v-if="editable && !current.is_video" class="lightbox__actions">
            <button type="button" class="btn btn--sm" :disabled="scanningFaces" @click="detectFaces">{{ $t('Detect faces') }}</button>
            <button type="button" class="btn btn--sm" @click="faceReviewOpen = true">{{ $t('Review faces') }}</button>
          </div>

          <div v-if="tags.length" class="lightbox__tags">
            <span v-for="tag in tags" :key="tag" class="badge badge--muted">#{{ tag }}</span>
          </div>

          <div class="lightbox__actions">
            <a v-if="current.is_live_photo" class="btn btn--sm" :href="mediaUrl(current.id, 'motion-original')" :download="current.motion_original_name">
              <Icon name="download" :size="16" /> {{ $t('Download Live Photo video') }}
            </a>
            <a
              class="btn btn--sm"
              :href="mediaUrl(current.id, 'original')"
              :download="current.original_name"
            >
              <Icon name="download" :size="16" /> {{ $t('Download') }}
            </a>
            <button v-if="editable && current.category_id" class="btn btn--sm" type="button"
              :disabled="thumbnailSaving" @click="setCategoryThumbnail">
              <Icon name="image" :size="16" /> {{ $t('Use as category thumbnail') }}
            </button>
            <button v-if="editable" class="btn btn--sm btn--yellow" type="button" @click="emit('edit', current)">
              <Icon name="edit" :size="16" /> {{ $t('Edit details') }}
            </button>
            <button
              v-if="editable"
              class="btn btn--sm btn--danger"
              type="button"
              @click="emit('delete', current)"
            >
              <Icon name="trash" :size="16" /> {{ $t('Delete') }}
            </button>
          </div>
        </aside>
      </div>
    </Transition>
  </Teleport>
  <FaceReviewModal v-if="current && editable" :open="open && faceReviewOpen" :album-id="current.album_id"
    :photo-ids="[current.id]" @changed="refreshPeople" @close="faceReviewOpen = false; refreshPeople()" />
</template>

<style scoped>
.lightbox {
  position: fixed;
  inset: 0;
  z-index: 110;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  background: #101014;
  color: #fff;
}

.lightbox__stage {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
}

.lightbox__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 12px 16px;
  background: rgba(255, 255, 255, 0.06);
  border-bottom: 1.5px solid rgba(255, 255, 255, 0.14);
}

.lightbox__heading {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.lightbox__heading strong {
  font-size: 0.95rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.lightbox__counter {
  padding: 3px 9px;
  border: 1.5px solid #fff;
  border-radius: 999px;
  font-size: 0.72rem;
  font-weight: 700;
  white-space: nowrap;
}

.lightbox__tools {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: none;
}

.lb-btn {
  display: inline-grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border: 2px solid #fff;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.1);
  color: #fff;
  cursor: pointer;
  text-decoration: none;
  transition: background 0.14s ease, transform 0.14s ease;
}

.lb-btn:hover {
  background: var(--yellow);
  color: var(--ink);
  border-color: var(--ink);
  transform: translateY(-1px);
}

.lightbox__main {
  position: relative;
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 0;
  padding: 18px 76px;
}

.lightbox__image {
  position: relative;
  display: grid;
  place-items: center;
  width: 100%;
  height: 100%;
  min-height: 0;
  overflow-x: hidden;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-color: rgba(255, 255, 255, 0.38) transparent;
  scrollbar-width: thin;
  touch-action: pan-y pinch-zoom;
}

.lightbox__image::-webkit-scrollbar {
  width: 10px;
}

.lightbox__image::-webkit-scrollbar-thumb {
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.38);
}

.lightbox__slide {
  grid-area: 1 / 1;
  position: relative;
  display: grid;
  place-items: center;
  width: 100%;
  height: 100%;
  min-width: 0;
  min-height: 0;
}

.photo-slide-next-enter-active,
.photo-slide-next-leave-active,
.photo-slide-prev-enter-active,
.photo-slide-prev-leave-active {
  transition: transform 0.3s cubic-bezier(0.22, 0.61, 0.36, 1), opacity 0.3s ease;
  pointer-events: none;
}

.photo-slide-next-enter-from,
.photo-slide-prev-leave-to {
  transform: translateX(100%);
  opacity: 0;
}

.photo-slide-next-leave-to,
.photo-slide-prev-enter-from {
  transform: translateX(-100%);
  opacity: 0;
}

@media (prefers-reduced-motion: reduce) {
  .lightbox__slide {
    transition: none !important;
    transform: none !important;
  }
}

.lightbox__image img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
  border-radius: 8px;
  box-shadow: 0 18px 50px rgba(0, 0, 0, 0.55);
  user-select: none;
}

.lightbox__image video { max-width: 100%; max-height: 100%; object-fit: contain; border-radius: 8px; }

.lightbox__loader {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
}

.lightbox__loader .spinner {
  border-color: rgba(255, 255, 255, 0.25);
  border-top-color: var(--yellow);
}

.lightbox__error {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  text-align: center;
  color: #f2e9d8;
}

.lightbox__error p {
  margin: 0;
}

.lb-nav {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  z-index: 2;
  display: grid;
  place-items: center;
  width: 48px;
  height: 48px;
  border: 2.5px solid var(--ink);
  border-radius: 50%;
  background: var(--yellow);
  color: var(--ink);
  cursor: pointer;
  box-shadow: 3px 3px 0 rgba(0, 0, 0, 0.5);
  transition: transform 0.14s ease, background 0.14s ease;
}

.lb-nav:hover {
  background: var(--green);
  transform: translateY(-50%) scale(1.06);
}

.lb-nav--prev {
  left: 14px;
}

.lb-nav--next {
  right: 14px;
}

.lightbox__foot {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding: 10px 16px;
  border-top: 1.5px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.04);
}

.lb-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 9px;
  border: 1.5px solid rgba(255, 255, 255, 0.5);
  border-radius: 999px;
  font-size: 0.72rem;
  font-weight: 600;
  color: #f2e9d8;
}

.lb-hint {
  margin-left: auto;
  font-size: 0.7rem;
  color: rgba(255, 255, 255, 0.55);
}

.lightbox__panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 24px 22px;
  background: var(--paper);
  color: var(--ink);
  border-left: 3px solid var(--ink);
  overflow-y: auto;
  outline: none;
}

.lightbox__panel h2 {
  margin: 0;
  font-size: 1.35rem;
  line-height: 1.15;
}

.lightbox__desc {
  margin: 0;
  font-size: 0.9rem;
  line-height: 1.55;
}

.lightbox__desc--muted {
  color: var(--ink-soft);
  font-style: italic;
}

.lightbox__rating {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border: 2px dashed var(--ink);
  border-radius: 10px;
}

.lightbox__rating-label {
  font-size: 0.68rem;
  font-weight: 800;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--ink-soft);
}

.lightbox__rating-empty {
  font-size: 0.8rem;
  color: var(--ink-soft);
  font-style: italic;
}

.lightbox__facts {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px 14px;
  margin: 6px 0;
  padding: 14px 0;
  border-top: 2px dashed var(--ink);
  border-bottom: 2px dashed var(--ink);
}

.lightbox__facts > div {
  min-width: 0;
}

.lightbox__facts .span-2 {
  grid-column: 1 / -1;
}

.lightbox__facts dt {
  font-size: 0.66rem;
  font-weight: 800;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--ink-soft);
}

.lightbox__facts dd {
  margin: 2px 0 0;
  font-size: 0.86rem;
  font-weight: 600;
  overflow-wrap: anywhere;
}

.mono {
  font-family: ui-monospace, 'Cascadia Code', monospace;
  font-size: 0.76rem !important;
  font-weight: 500 !important;
}

.lightbox__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.lightbox__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: auto;
  padding-top: 10px;
}

.panel-mobile-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-bottom: 8px;
  border-bottom: 2px dashed var(--ink);
}

.lb-enter-active,
.lb-leave-active {
  transition: opacity 0.2s ease;
}

.lb-enter-from,
.lb-leave-to {
  opacity: 0;
}

@media (max-width: 980px) {
  .lightbox {
    grid-template-columns: 1fr;
    position: fixed;
  }

  .lightbox__main {
    padding: 12px 56px;
  }

  .lightbox__panel {
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    max-height: 72dvh;
    border-left: none;
    border-top: 3px solid var(--ink);
    border-radius: 20px 20px 0 0;
    transform: translateY(102%);
    transition: transform 0.24s ease;
    z-index: 5;
  }

  .lightbox__panel.is-open {
    transform: translateY(0);
  }

  .lightbox__foot {
    padding-bottom: max(10px, env(safe-area-inset-bottom));
  }

  .lb-nav {
    width: 42px;
    height: 42px;
  }

  .lb-nav--prev {
    left: 6px;
  }

  .lb-nav--next {
    right: 6px;
  }

  .lightbox__heading strong {
    max-width: 48vw;
  }
}

@media (max-width: 560px) {
  .lightbox__main {
    padding: 8px 8px;
  }

  .lb-nav {
    top: auto;
    bottom: 10px;
    transform: none;
    width: 38px;
    height: 38px;
  }

  .lb-nav:hover {
    transform: none;
  }

  .lb-nav--prev {
    left: 10px;
  }

  .lb-nav--next {
    right: 10px;
  }

  .lightbox__image img,
  .lightbox__image video {
    max-height: calc(100dvh - 210px);
  }

  .lightbox__foot {
    justify-content: center;
  }

  .lb-hint {
    display: none;
  }
}
</style>
