<script setup>
import { computed, reactive, ref, watch } from 'vue'
import api, { apiError, mediaUrl } from '../api'
import { formatBytes, formatDate, formatDuration } from '../lib/format'
import { useToastStore } from '../stores/toast'
import BaseModal from './BaseModal.vue'
import Icon from './Icon.vue'
import StarRating from './StarRating.vue'
import PhotoLocation from './PhotoLocation.vue'
import PhotoCameraInfo from './PhotoCameraInfo.vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  photo: { type: Object, default: null },
  categories: { type: Array, default: () => [] },
})
const emit = defineEmits(['close', 'saved', 'request-delete'])

const toast = useToastStore()
const saving = ref(false)
const form = reactive({ title: '', description: '', tags: '', categoryId: '', takenAt: '', rating: 0 })

const isOpen = computed(() => props.open && Boolean(props.photo))

function toLocalInput(value) {
  if (!value) return ''
  return String(value).slice(0, 16)
}

watch(
  () => [props.open, props.photo],
  () => {
    if (!props.open || !props.photo) return
    form.title = props.photo.title || ''
    form.description = props.photo.description || ''
    form.tags = props.photo.tags || ''
    form.categoryId = props.photo.category_id ? String(props.photo.category_id) : ''
    form.takenAt = toLocalInput(props.photo.taken_at)
    form.rating = Number(props.photo.rating) || 0
  },
)

async function save() {
  if (!props.photo) return
  saving.value = true
  try {
    const payload = {
      title: form.title.trim() || null,
      description: form.description.trim() || null,
      tags: form.tags.trim() || null,
      category_id: form.categoryId ? Number(form.categoryId) : null,
      taken_at: form.takenAt ? `${form.takenAt}:00` : null,
      rating: Number(form.rating) || 0,
    }
    const { data } = await api.patch(`/photos/${props.photo.id}`, payload)
    toast.success(props.photo.is_video ? 'Video details saved.' : 'Photo details saved.')
    emit('saved', data)
    emit('close')
  } catch (error) {
    toast.error(apiError(error))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <BaseModal
    :open="isOpen"
    :title="photo?.is_video ? 'Edit video' : 'Edit photo'"
    subtitle="Give it a name, file it away, or add a little context."
    size="lg"
    @close="emit('close')"
  >
    <div v-if="photo" class="edit-layout">
      <div class="edit-preview">
        <img :src="mediaUrl(photo.id, 'thumb')" :alt="photo.title || photo.original_name" />
        <dl class="edit-facts">
          <div v-if="photo.is_video"><dt>{{ $t('Duration') }}</dt><dd>{{ formatDuration(photo.duration_seconds) }}</dd></div>
          <div>
            <dt>{{ $t('Original') }}</dt>
            <dd class="mono">{{ photo.original_name }}</dd>
          </div>
          <div>
            <dt>{{ $t('Dimensions') }}</dt>
            <dd>{{ photo.width && photo.height ? `${photo.width} × ${photo.height}` : '—' }}</dd>
          </div>
          <div>
            <dt>{{ $t('Size') }}</dt>
            <dd>{{ formatBytes(photo.size_bytes) }}</dd>
          </div>
          <div>
            <dt>{{ $t('Uploaded') }}</dt>
            <dd>{{ formatDate(photo.created_at) || '—' }}</dd>
          </div>
          <div>
            <dt>{{ $t('By') }}</dt>
            <dd>{{ photo.uploader_name || $t('Unknown') }}</dd>
          </div>
        </dl>
        <PhotoCameraInfo v-if="!photo.is_video" :photo="photo" />
        <div v-if="!photo.is_video" class="edit-location">
          <strong>{{ $t('Location (GPS)') }}</strong>
          <PhotoLocation :photo="photo" />
        </div>
      </div>

      <form class="stack edit-form" @submit.prevent="save">
        <div class="field">
          <label for="photo-title">{{ $t('Title') }}</label>
          <input id="photo-title" v-model="form.title" class="input" maxlength="200" :placeholder="$t(photo.is_video ? 'Give this video a name' : 'Give this photo a name')" />
        </div>

        <div class="field">
          <label for="photo-category">{{ $t('Category') }}</label>
          <select id="photo-category" v-model="form.categoryId" class="select">
            <option value="">{{ $t('Uncategorized') }}</option>
            <option v-for="category in categories" :key="category.id" :value="String(category.id)">
              {{ '— '.repeat(category.depth) }}{{ category.name }}
            </option>
          </select>
        </div>

        <div class="field">
          <label for="photo-taken">{{ $t('Date taken') }}</label>
          <input id="photo-taken" v-model="form.takenAt" class="input" type="datetime-local" />
        </div>

        <div class="field">
          <span class="field-label">{{ $t('Rating') }}</span>
          <StarRating v-model="form.rating" editable :size="26" />
          <span class="field__hint">{{ $t('Select the same star again to clear the rating.') }}</span>
        </div>

        <div v-if="photo.people?.length" class="field">
          <span class="field-label">{{ $t('People in photo') }}</span>
          <span>{{ photo.people.join(', ') }}</span>
        </div>

        <div class="field">
          <label for="photo-tags">{{ $t('Tags') }}</label>
          <input id="photo-tags" v-model="form.tags" class="input" maxlength="300" :placeholder="$t('summer, friends, golden hour')" />
          <span class="field__hint">{{ $t('Separate tags with commas.') }}</span>
        </div>

        <div class="field">
          <label for="photo-description">{{ $t('Description') }}</label>
          <textarea
            id="photo-description"
            v-model="form.description"
            class="textarea"
            maxlength="4000"
            :placeholder="$t('A memory, a place, a story…')"
          ></textarea>
        </div>
      </form>
    </div>

    <template #footer>
      <button class="btn btn--danger btn--sm footer-delete" type="button" :disabled="saving" @click="emit('request-delete', photo)">
        <Icon name="trash" :size="16" /> {{ $t(photo?.is_video ? 'Delete video' : 'Delete photo') }}
      </button>
      <button class="btn btn--ghost" type="button" :disabled="saving" @click="emit('close')">{{ $t('Cancel') }}</button>
      <button class="btn btn--primary" type="button" :disabled="saving" @click="save">
        <span v-if="saving" class="spinner spinner--small"></span>
        <Icon v-else name="check" :size="18" />
        {{ $t('Save details') }}
      </button>
    </template>
  </BaseModal>
</template>

<style scoped>
.edit-location { margin-top: 14px; font-size: 0.8rem; }
.edit-location > strong { display: block; margin-bottom: 6px; }
.edit-layout {
  display: grid;
  grid-template-columns: 240px minmax(0, 1fr);
  gap: 22px;
}

.edit-preview img {
  width: 100%;
  aspect-ratio: 4 / 3;
  object-fit: cover;
  border: 2.5px solid var(--ink);
  border-radius: 14px;
  box-shadow: 3px 3px 0 var(--ink);
}

.edit-facts {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin: 14px 0 0;
  padding-top: 12px;
  border-top: 2px dashed var(--ink);
}

.edit-facts > div {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  font-size: 0.76rem;
}

.edit-facts dt {
  color: var(--ink-soft);
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  font-size: 0.64rem;
}

.edit-facts dd {
  margin: 0;
  text-align: right;
  font-weight: 600;
  overflow-wrap: anywhere;
}

.mono {
  font-family: ui-monospace, 'Cascadia Code', monospace;
  font-size: 0.7rem;
}

.edit-form {
  gap: 14px;
}

.footer-delete {
  margin-right: auto;
}

@media (max-width: 760px) {
  .edit-layout {
    grid-template-columns: 1fr;
    gap: 16px;
  }

  .edit-preview {
    display: grid;
    grid-template-columns: 120px minmax(0, 1fr);
    gap: 14px;
    align-items: start;
  }

  .edit-preview img {
    aspect-ratio: 1;
  }

  .edit-facts {
    margin: 0;
    padding-top: 0;
    border-top: none;
  }

  .footer-delete {
    width: 100%;
    margin-right: 0;
    margin-bottom: 4px;
  }
}
</style>
