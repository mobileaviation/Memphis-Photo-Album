<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import api, { apiError } from '../api'
import { formatBytes, pluralize } from '../lib/format'
import { useToastStore } from '../stores/toast'
import BaseModal from './BaseModal.vue'
import Icon from './Icon.vue'
import { t } from '../i18n'

const props = defineProps({
  open: { type: Boolean, default: false },
  albumId: { type: [Number, String], required: true },
  categories: { type: Array, default: () => [] },
  defaultCategoryId: { type: [Number, String, null], default: null },
})
const emit = defineEmits(['close', 'uploaded'])

const toast = useToastStore()

const MAX_BYTES = 30 * 1024 * 1024
const MAX_FILES = 60

const fileInput = ref(null)
const files = ref([])
const categoryId = ref('')
const dragActive = ref(false)
const uploading = ref(false)
const progress = ref(0)
const failures = ref([])
let counter = 0

const canUpload = computed(() => files.value.length > 0 && !uploading.value)

function reset() {
  revokeAll()
  files.value = []
  failures.value = []
  progress.value = 0
  uploading.value = false
  categoryId.value = props.defaultCategoryId ? String(props.defaultCategoryId) : ''
}

watch(
  () => props.open,
  (open) => {
    if (open) reset()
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
    if (!file.type.startsWith('image/')) {
      skipped += 1
      continue
    }
    if (file.size > MAX_BYTES) {
      toast.error(t('“{name}” is larger than 30 MB.', { name: file.name }))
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
      url: URL.createObjectURL(file),
    })
  }
  if (skipped) {
    toast.error(t('Skipped {files} (not an image or over the limit).', { files: pluralize(skipped, 'file') }))
  }
}

function onPick(event) {
  addFiles(event.target.files)
  event.target.value = ''
}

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
  try {
    const form = new FormData()
    form.append('album_id', String(props.albumId))
    if (categoryId.value) form.append('category_id', String(categoryId.value))
    for (const item of files.value) form.append('files', item.file)

    const { data } = await api.post('/photos/upload', form, {
      timeout: 0,
      onUploadProgress: (event) => {
        if (event.total) progress.value = Math.round((event.loaded / event.total) * 100)
      },
    })

    if (data.uploaded > 0) {
      toast.success(t('Uploaded {photos}.', { photos: pluralize(data.uploaded, 'photo') }))
    }
    if (data.failed?.length) {
      failures.value = data.failed
      toast.error(t('{count} file(s) could not be uploaded.', { count: data.failed.length }))
    }

    emit('uploaded', data)
    revokeAll()
    files.value = []
    progress.value = 0
    if (!data.failed?.length) emit('close')
  } catch (error) {
    toast.error(apiError(error))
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
  <BaseModal
    :open="open"
    title="Upload photos"
    subtitle="Drop a few favourites or pick them from your device."
    size="lg"
    :close-on-backdrop="!uploading"
    @close="close"
  >
    <div class="uploader">
      <div
        class="dropzone"
        :class="{ 'is-drag': dragActive, 'is-busy': uploading }"
        role="button"
        tabindex="0"
        :aria-label="$t('Choose photos to upload')"
        @click="pick"
        @keydown.enter.prevent="pick"
        @keydown.space.prevent="pick"
        @dragover.prevent="dragActive = true"
        @dragleave.prevent="dragActive = false"
        @drop.prevent="onDrop"
      >
        <span class="dropzone__icon"><Icon name="upload" :size="26" :stroke-width="2.2" /></span>
        <strong>{{ $t(dragActive ? 'Drop them right here!' : 'Drag & drop photos') }}</strong>
        <span>{{ $t('or click to browse · JPG, PNG, WEBP, GIF · up to 30 MB each') }}</span>
        <input
          ref="fileInput"
          class="visually-hidden"
          type="file"
          accept="image/*"
          multiple
          @change="onPick"
        />
      </div>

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

      <ul v-if="files.length" class="file-list">
        <li v-for="item in files" :key="item.id" class="file-row">
          <img :src="item.url" :alt="item.file.name" />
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

      <div v-if="uploading" class="progress">
        <div class="progress__track">
          <div class="progress__bar" :style="{ width: `${progress}%` }"></div>
        </div>
        <span>{{ progress }}%</span>
      </div>
    </div>

    <template #footer>
      <span class="footer-summary">
        <template v-if="files.length">{{ $t('{count} selected', { count: pluralize(files.length, 'photo') }) }}</template>
        <template v-else>{{ $t('No photos selected') }}</template>
      </span>
      <button class="btn btn--ghost" type="button" :disabled="uploading" @click="close">{{ $t('Cancel') }}</button>
      <button class="btn btn--primary" type="button" :disabled="!canUpload" @click="upload">
        <span v-if="uploading" class="spinner spinner--small"></span>
        <Icon v-else name="upload" :size="18" />
        {{ uploading ? $t('Uploading {progress}%', { progress }) : $t('Upload photos') }}
      </button>
    </template>
  </BaseModal>
</template>

<style scoped>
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
