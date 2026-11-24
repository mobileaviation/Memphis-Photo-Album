<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import api, { apiError, mediaUrl } from '../api'
import { formatBytes, pluralize } from '../lib/format'
import { useToastStore } from '../stores/toast'
import BaseModal from './BaseModal.vue'
import Icon from './Icon.vue'
import { t } from '../i18n'
import { uploadKind } from '../lib/livePhotos'
import { captureUploadDestination } from '../lib/uploadFlow'

const props = defineProps({
  open: { type: Boolean, default: false },
  albumId: { type: [Number, String], required: true },
  categories: { type: Array, default: () => [] },
  defaultCategoryId: { type: [Number, String, null], default: null },
})
const emit = defineEmits(['close', 'uploaded', 'show-progress'])

const toast = useToastStore()

const MAX_BYTES = 30 * 1024 * 1024
const MAX_VIDEO_BYTES = 200 * 1024 * 1024
const MAX_FILES = 60

const fileInput = ref(null)
const files = ref([])
const categoryId = ref('')
const combineLivePhotos = ref(true)
const dragActive = ref(false)
const uploading = ref(false)
const progress = ref(0)
const failures = ref([])
const mobileFlow = ref(false)
const destination = ref(null)
const completedPhotos = ref([])
const finished = ref(false)
const uploadError = ref('')
let counter = 0

const canUpload = computed(() => files.value.length > 0 && !uploading.value)
const destinationName = computed(() => destination.value?.categoryId
  ? destination.value.categoryName || t('Current category')
  : t('Uncategorized'))
const modalTitle = computed(() => !mobileFlow.value ? 'Upload photos and videos'
  : finished.value ? 'Upload finished' : uploading.value ? 'Uploading photos and videos' : 'Upload photos and videos')

function reset() {
  revokeAll()
  files.value = []
  failures.value = []
  progress.value = 0
  completedPhotos.value = []
  finished.value = false
  uploadError.value = ''
  destination.value = null
  uploading.value = false
  categoryId.value = props.defaultCategoryId ? String(props.defaultCategoryId) : ''
  combineLivePhotos.value = true
}

watch(
  () => props.open,
  (open) => {
    // Mobile selection is prepared synchronously before the progress window
    // opens. Do not clear that selection when the parent makes it visible.
    if (open && !mobileFlow.value) reset()
    if (!open && !uploading.value) {
      reset()
      mobileFlow.value = false
    }
  },
)

function revokeAll() {
  for (const item of files.value) {
    if (item.url) URL.revokeObjectURL(item.url)
  }
}

function addFiles(list) {
  const incoming = Array.from(list || [])
  let skipped = 0
  for (const file of incoming) {
    if (files.value.length >= MAX_FILES) {
      skipped += 1
      continue
    }
    const kind = uploadKind(file)
    if (!kind) {
      skipped += 1
      continue
    }
    const limit = kind === 'motion' ? MAX_VIDEO_BYTES : MAX_BYTES
    if (file.size > limit) {
      toast.error(t('“{name}” is larger than {limit} MB.', { name: file.name, limit: limit / 1024 / 1024 }))
      continue
    }
    const duplicate = files.value.some(
      (item) =>
        item.file.name === file.name &&
        item.file.size === file.size &&
        item.file.lastModified === file.lastModified,
    )
    if (duplicate) continue
    files.value.push({
      id: ++counter,
      file,
      kind,
      previewFailed: false,
      url: URL.createObjectURL(file),
    })
  }
  if (skipped) {
    toast.error(t('Skipped {files} (unsupported format or over the limit).', { files: pluralize(skipped, 'file') }))
  }
}

async function onPick(event) {
  if (uploading.value) return
  addFiles(event.target.files)
  event.target.value = ''
  if (mobileFlow.value && files.value.length) {
    emit('show-progress')
    await upload()
  } else if (mobileFlow.value) {
    mobileFlow.value = false
  }
}

function onPickerCancel() {
  if (mobileFlow.value && !uploading.value && !props.open) {
    reset()
    mobileFlow.value = false
  }
}

function openPicker(currentCategoryId = props.defaultCategoryId) {
  if (uploading.value || !fileInput.value) return
  reset()
  destination.value = captureUploadDestination(props.albumId, currentCategoryId, props.categories)
  categoryId.value = destination.value.categoryId == null ? '' : String(destination.value.categoryId)
  mobileFlow.value = true
  fileInput.value.value = ''
  // Keep this call in the upload button's original user-gesture stack. Waiting
  // for a modal/nextTick first can cause iOS to block the native picker.
  fileInput.value.click()
}

defineExpose({ openPicker })

function onDrop(event) {
  dragActive.value = false
  addFiles(event.dataTransfer.files)
}

function removeFile(item) {
  if (item.url) URL.revokeObjectURL(item.url)
  files.value = files.value.filter((entry) => entry.id !== item.id)
}

function pick() {
  if (!uploading.value) fileInput.value?.click()
}

async function upload() {
  if (!canUpload.value) return
  uploading.value = true
  progress.value = 0
  failures.value = []
  uploadError.value = ''
  finished.value = false
  completedPhotos.value = []
  try {
    const form = new FormData()
    form.append('album_id', String(mobileFlow.value ? destination.value.albumId : props.albumId))
    form.append('combine_live_photos', String(combineLivePhotos.value))
    if (categoryId.value) form.append('category_id', String(categoryId.value))
    for (const item of files.value) form.append('files', item.file)

    const { data } = await api.post('/photos/upload', form, {
      timeout: 0,
      onUploadProgress: (event) => {
        if (event.total) progress.value = Math.round((event.loaded / event.total) * 100)
      },
    })

    if (data.uploaded > 0) {
      toast.success(t('Uploaded {photos}.', { photos: pluralize(data.uploaded, 'item') }))
    }
    if (data.failed?.length) {
      failures.value = data.failed
      toast.error(t('{count} file(s) could not be uploaded.', { count: data.failed.length }))
    }

    emit('uploaded', data)
    completedPhotos.value = data.photos || []
    finished.value = true
    revokeAll()
    files.value = []
    progress.value = mobileFlow.value ? 100 : 0
    if (!mobileFlow.value && !data.failed?.length) emit('close')
  } catch (error) {
    uploadError.value = apiError(error)
    toast.error(uploadError.value)
    progress.value = 0
  } finally {
    uploading.value = false
  }
}

function close() {
  if (uploading.value) return
  revokeAll()
  emit('close')
}

onBeforeUnmount(revokeAll)
</script>

<template>
  <!-- Always mounted, not inside the conditional/teleported dialog. -->
  <input ref="fileInput" class="visually-hidden" type="file" tabindex="-1" aria-hidden="true"
    accept="image/*,video/*,.heic,.heif,.mov,.mp4,.m4v,.webm,.mkv,.avi" multiple
    @change="onPick" @cancel="onPickerCancel" />
  <BaseModal
    :open="open"
    :title="modalTitle"
    :subtitle="mobileFlow ? 'Uploads use the category selected when you opened the picker.' : 'Drop a few favourites or pick them from your device.'"
    size="lg"
    :close-on-backdrop="!uploading"
    @close="close"
  >
    <div class="uploader">
      <div v-if="mobileFlow" class="mobile-upload-summary">
        <strong>{{ $t('Destination: {category}', { category: destinationName }) }}</strong>
        <p v-if="finished" role="status">{{ completedPhotos.length
          ? $t('{count} added to {category}.', { count: pluralize(completedPhotos.length, 'item'), category: destinationName })
          : $t('No files were uploaded.') }}</p>
      </div>
      <template v-else>
      <div
        class="dropzone"
        :class="{ 'is-drag': dragActive, 'is-busy': uploading }"
        role="button"
        tabindex="0"
        :aria-label="$t('Choose photos and videos to upload')"
        @click="pick"
        @keydown.enter.prevent="pick"
        @keydown.space.prevent="pick"
        @dragover.prevent="dragActive = true"
        @dragleave.prevent="dragActive = false"
        @drop.prevent="onDrop"
      >
        <span class="dropzone__icon"><Icon name="upload" :size="26" :stroke-width="2.2" /></span>
        <strong>{{ $t(dragActive ? 'Drop them right here!' : 'Drag & drop photos and videos') }}</strong>
        <span>{{ $t('Images up to 30 MB · videos up to 200 MB and 10 minutes') }}</span>
      </div>

      <p class="field__hint">{{ $t('Supported videos: MP4, MOV, M4V, WEBM, MKV and AVI. Maximum 60 files per upload. Videos are processed for browser playback; please keep this window open until processing finishes.') }}</p>
      <label class="checkbox">
        <input v-model="combineLivePhotos" type="checkbox" :disabled="uploading" />
        {{ $t('Combine matching HEIC/JPEG and MOV/MP4 files as Live Photos') }}
      </label>
      <p class="field__hint">{{ $t('Select both original files for an iPhone Live Photo. Turn off combining to import a matching image and video separately. Videos without a matching image are uploaded as regular videos.') }}</p>
      <p v-if="combineLivePhotos" class="field__hint">{{ $t('Live Photo components remain limited to 30 MB each and 15 seconds of motion.') }}</p>

      <div class="field">
        <label for="upload-category">{{ $t('File them under') }}</label>
        <select id="upload-category" v-model="categoryId" class="select" :disabled="uploading">
          <option value="">{{ $t('Uncategorized') }}</option>
          <option v-for="category in categories" :key="category.id" :value="String(category.id)">
            {{ '— '.repeat(category.depth) }}{{ category.name }}
          </option>
        </select>
        <span class="field__hint">{{ $t('You can always move photos later — even by dragging them.') }}</span>
      </div>
      </template>

      <div v-if="uploading || (mobileFlow && finished)" class="progress" :class="{ 'mobile-upload-progress': mobileFlow }">
        <div class="progress__track" role="progressbar" :aria-label="$t('Upload progress')"
          aria-valuemin="0" aria-valuemax="100" :aria-valuenow="progress"
          :aria-valuetext="finished ? $t('Upload finished') : progress >= 100 ? $t('Processing uploaded files…') : `${progress}%`">
          <div class="progress__bar" :style="{ width: `${progress}%` }"></div>
        </div>
        <span role="status">{{ finished ? $t('Upload finished') : progress >= 100 ? $t('Processing uploaded files…') : `${progress}%` }}</span>
      </div>

      <div v-if="uploadError" class="alert alert--error" role="alert">{{ $t(uploadError) }}</div>

      <ul v-if="files.length" class="file-list">
        <li v-for="item in files" :key="item.id" class="file-row">
          <img v-if="item.kind !== 'motion' && !item.previewFailed" :src="item.url" :alt="item.file.name" @error="item.previewFailed = true" />
          <span v-else class="file-row__placeholder"><Icon :name="item.kind === 'motion' ? 'video' : 'image'" :size="28" /></span>
          <div class="file-row__text">
            <strong>{{ item.file.name }}</strong>
            <span>{{ formatBytes(item.file.size) }}</span>
          </div>
          <button
            class="icon-btn icon-btn--small"
            type="button"
            :disabled="uploading"
            :aria-label="$t('Remove file')"
            @click="removeFile(item)"
          >
            <Icon name="close" :size="15" />
          </button>
        </li>
      </ul>

      <ul v-if="mobileFlow && completedPhotos.length" class="file-list" :aria-label="$t('Newly added items')">
        <li v-for="photo in completedPhotos" :key="photo.id" class="file-row uploaded-file-row">
          <img v-if="!photo.previewFailed" :src="mediaUrl(photo.id, 'thumb')" :alt="photo.title || photo.original_name" @error="photo.previewFailed = true" />
          <span v-else class="file-row__placeholder"><Icon :name="photo.is_video ? 'video' : 'image'" :size="28" /></span>
          <div class="file-row__text"><strong>{{ photo.title || photo.original_name }}</strong><span>{{ $t('Uploaded') }}</span></div>
          <Icon name="check" :size="20" />
        </li>
      </ul>

      <div v-if="failures.length" class="alert alert--error">
        <Icon name="warning" :size="18" />
        <div>
          <strong>{{ $t('Some files were skipped:') }}</strong>
          <ul>
            <li v-for="failure in failures" :key="failure.name">
              {{ failure.name }} — {{ $t(failure.error) }}
            </li>
          </ul>
        </div>
      </div>

    </div>

    <template #footer>
      <span class="footer-summary">
        <template v-if="mobileFlow && finished">{{ $t('Upload finished') }}</template>
        <template v-else-if="files.length">{{ $t('{count} selected', { count: pluralize(files.length, 'file') }) }}</template>
        <template v-else>{{ $t('No files selected') }}</template>
      </span>
      <button class="btn btn--ghost" type="button" :disabled="uploading" @click="close">{{ $t(mobileFlow ? (finished ? 'Done' : 'Close') : 'Cancel') }}</button>
      <button v-if="!mobileFlow || uploadError" class="btn btn--primary" type="button" :disabled="!canUpload" @click="upload">
        <span v-if="uploading" class="spinner spinner--small"></span>
        <Icon v-else name="upload" :size="18" />
        {{ uploading ? (progress >= 100 ? $t('Processing…') : $t('Uploading {progress}%', { progress })) : $t(mobileFlow ? 'Try again' : 'Upload photos and videos') }}
      </button>
    </template>
  </BaseModal>
</template>

<style scoped>
.mobile-upload-summary p { margin: 6px 0 0; font-size: 0.85rem; color: var(--ink-soft); }
.mobile-upload-progress { position: sticky; top: -1px; z-index: 1; background: var(--paper); padding: 10px 0; }
.uploaded-file-row { background: var(--green-soft); }
.file-row__placeholder { display: grid; place-items: center; width: 58px; height: 48px; flex: none; border-radius: 8px; background: var(--yellow-soft); }
.uploader {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.dropzone {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 30px 20px;
  border: 3px dashed var(--ink);
  border-radius: 18px;
  background: var(--cream);
  text-align: center;
  cursor: pointer;
  transition: background 0.15s ease, transform 0.15s ease;
}

.dropzone:hover,
.dropzone:focus-visible {
  background: var(--yellow-soft);
}

.dropzone.is-drag {
  background: var(--green-soft);
  transform: scale(1.01);
  border-color: var(--ink);
}

.dropzone.is-busy {
  pointer-events: none;
  opacity: 0.75;
}

.dropzone__icon {
  display: grid;
  place-items: center;
  width: 54px;
  height: 54px;
  border: 2.5px solid var(--ink);
  border-radius: 16px;
  background: var(--pink);
  color: #fff;
  box-shadow: 3px 3px 0 var(--ink);
  transform: rotate(-3deg);
  margin-bottom: 6px;
}

.dropzone strong {
  font-family: var(--font-display);
  font-size: 1.05rem;
}

.dropzone > span:last-of-type {
  color: var(--ink-soft);
  font-size: 0.8rem;
}

.file-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 250px;
  overflow-y: auto;
}

.file-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 10px;
  border: 2px solid var(--ink);
  border-radius: 12px;
  background: var(--cream);
}

.file-row img {
  width: 46px;
  height: 46px;
  object-fit: cover;
  border: 2px solid var(--ink);
  border-radius: 8px;
  flex: none;
}

.file-row__text {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
  flex: 1;
}

.file-row__text strong {
  font-size: 0.82rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-row__text span {
  font-size: 0.72rem;
  color: var(--ink-soft);
}

.alert {
  display: flex;
  gap: 10px;
  padding: 11px 13px;
  border: 2px solid var(--ink);
  border-radius: 12px;
  background: var(--pink-soft);
  color: #8f1128;
  font-size: 0.84rem;
}

.alert strong {
  display: block;
  margin-bottom: 3px;
}

.alert ul {
  margin: 0;
  padding-left: 18px;
}

.progress {
  display: flex;
  align-items: center;
  gap: 10px;
  font-weight: 700;
  font-size: 0.82rem;
}

.progress__track {
  flex: 1;
  height: 14px;
  border: 2px solid var(--ink);
  border-radius: 999px;
  background: var(--paper);
  overflow: hidden;
}

.progress__bar {
  height: 100%;
  background: repeating-linear-gradient(
    135deg,
    var(--green) 0 10px,
    var(--green-soft) 10px 20px
  );
  transition: width 0.2s ease;
}

.footer-summary {
  margin-right: auto;
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--ink-soft);
  align-self: center;
}

.spinner--small {
  width: 16px;
  height: 16px;
  border-width: 2px;
  border-color: rgba(255, 255, 255, 0.4);
  border-top-color: #fff;
}

@media (max-width: 560px) {
  .dropzone {
    padding: 22px 14px;
  }

  .footer-summary {
    width: 100%;
    margin-bottom: 4px;
  }
}
</style>
