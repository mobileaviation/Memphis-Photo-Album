<script setup>
import { computed, reactive, ref, watch } from 'vue'
import api, { apiError } from '../api'
import { useToastStore } from '../stores/toast'
import BaseModal from './BaseModal.vue'
import Icon from './Icon.vue'
import CategoryThumbnailPicker from './CategoryThumbnailPicker.vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  albumId: { type: [Number, String], required: true },
  category: { type: Object, default: null },
  parentId: { type: [Number, String, null], default: null },
  parentOptions: { type: Array, default: () => [] },
})
const emit = defineEmits(['close', 'saved', 'request-delete'])

const toast = useToastStore()
const saving = ref(false)
const form = reactive({ name: '', description: '', parentId: '', sortOrder: 0, thumbnailPhotoIds: [] })

const isEdit = computed(() => Boolean(props.category))
const title = computed(() => (isEdit.value ? 'Edit category' : 'New category'))

watch(
  () => props.open,
  (open) => {
    if (!open) return
    if (props.category) {
      form.name = props.category.name
      form.description = props.category.description || ''
      form.parentId = props.category.parent_id ? String(props.category.parent_id) : ''
      form.sortOrder = props.category.sort_order || 0
      form.thumbnailPhotoIds = [...(props.category.thumbnail_photo_ids || [])]
    } else {
      form.name = ''
      form.description = ''
      form.parentId = props.parentId ? String(props.parentId) : ''
      form.sortOrder = 0
      form.thumbnailPhotoIds = []
    }
  },
)

async function save() {
  if (!form.name.trim()) {
    toast.error('Please give the category a name.')
    return
  }
  saving.value = true
  try {
    const payload = {
      name: form.name.trim(),
      description: form.description.trim() || null,
      parent_id: form.parentId ? Number(form.parentId) : null,
      sort_order: Number(form.sortOrder) || 0,
    }
    if (isEdit.value) {
      payload.thumbnail_photo_ids = [...form.thumbnailPhotoIds]
      await api.patch(`/categories/${props.category.id}`, payload)
      toast.success('Category updated.')
    } else {
      await api.post('/categories', { album_id: Number(props.albumId), ...payload })
      toast.success('Category created.')
    }
    emit('saved')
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
    :open="open"
    :title="title"
    :subtitle="isEdit ? 'Rename it, move it, or tweak its order.' : 'Categories can contain their own subcategories.'"
    @close="emit('close')"
  >
    <form class="stack" @submit.prevent="save">
      <div class="field">
        <label for="category-name">{{ $t('Name') }}</label>
        <input
          id="category-name"
          v-model="form.name"
          class="input"
          maxlength="140"
          :placeholder="$t('e.g. City Lights')"
          required
        />
      </div>

      <div class="field">
        <label for="category-parent">{{ $t('Parent category') }}</label>
        <select id="category-parent" v-model="form.parentId" class="select">
          <option value="">{{ $t('No parent (top level)') }}</option>
          <option v-for="option in parentOptions" :key="option.id" :value="String(option.id)">
            {{ '— '.repeat(option.depth) }}{{ option.name }}
          </option>
        </select>
        <span class="field__hint">
          {{ $t('Moving a category carries its subcategories and photos along with it.') }}
        </span>
      </div>

      <div class="field">
        <label for="category-description">{{ $t('Description') }} <span class="optional">{{ $t('(optional)') }}</span></label>
        <textarea
          id="category-description"
          v-model="form.description"
          class="textarea"
          maxlength="1000"
          :placeholder="$t('What belongs in this category?')"
        ></textarea>
      </div>

      <div class="field">
        <label for="category-order">{{ $t('Sort order') }}</label>
        <input id="category-order" v-model.number="form.sortOrder" class="input" type="number" min="0" max="9999" />
        <span class="field__hint">{{ $t('Lower numbers appear first. Leave 0 to add it at the end.') }}</span>
      </div>
      <CategoryThumbnailPicker v-if="open && isEdit" :key="category.id"
        v-model="form.thumbnailPhotoIds" :album-id="albumId" :category-id="category.id" :disabled="saving" />
    </form>

    <template #footer>
      <button
        v-if="isEdit"
        class="btn btn--danger btn--sm footer-delete"
        type="button"
        :disabled="saving"
        @click="emit('request-delete', category)"
      >
        <Icon name="trash" :size="16" /> {{ $t('Delete') }}
      </button>
      <button class="btn btn--ghost" type="button" :disabled="saving" @click="emit('close')">{{ $t('Cancel') }}</button>
      <button class="btn btn--primary" type="button" :disabled="saving" @click="save">
        <span v-if="saving" class="spinner spinner--small"></span>
        <Icon v-else name="check" :size="18" />
        {{ $t(isEdit ? 'Save changes' : 'Create category') }}
      </button>
    </template>
  </BaseModal>
</template>

<style scoped>
.optional {
  font-weight: 500;
  text-transform: none;
  letter-spacing: 0;
  color: var(--ink-soft);
}

.footer-delete {
  margin-right: auto;
}
</style>
