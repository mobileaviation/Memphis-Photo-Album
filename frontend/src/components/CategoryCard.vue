<script setup>
import { ref } from 'vue'
import Icon from './Icon.vue'
import { pluralize } from '../lib/format'

const props = defineProps({
  category: { type: Object, required: true },
  editable: { type: Boolean, default: false },
})
const emit = defineEmits(['open', 'edit', 'delete', 'drop-photo'])
const dragOver = ref(false)

function onDragOver(event) {
  if (!props.editable || !event.dataTransfer.types.includes('text/photo-id')) return
  event.preventDefault()
  event.dataTransfer.dropEffect = 'move'
  dragOver.value = true
}

function onDrop(event) {
  dragOver.value = false
  if (!props.editable) return
  const photoId = Number(event.dataTransfer.getData('text/photo-id'))
  if (!photoId) return
  event.preventDefault()
  emit('drop-photo', { photoId, categoryId: props.category.id })
}
</script>

<template>
  <article class="category-card" :class="{ 'is-drag-over': dragOver }"
    @dragover="onDragOver" @dragleave="dragOver = false" @drop="onDrop">
    <button class="category-card__open" type="button" :aria-label="$t('Open category {name}', { name: category.name })"
      @click="emit('open', category.id)">
      <span class="category-card__frame"><Icon name="folder" :size="74" :stroke-width="1.8" /></span>
      <span class="category-card__meta">
        <strong>{{ category.name }}</strong>
        <span>{{ pluralize((category.children || []).length, 'subcategory', 'subcategories') }}</span>
        <span>{{ pluralize(category.photo_count || 0, 'photo') }}</span>
      </span>
    </button>
    <div v-if="editable" class="category-card__tools">
      <button class="icon-btn icon-btn--small" type="button" :aria-label="$t('Edit category {name}', { name: category.name })"
        @click="emit('edit', category)"><Icon name="edit" :size="15" /></button>
      <button class="icon-btn icon-btn--small icon-btn--danger" type="button" :aria-label="$t('Delete category {name}', { name: category.name })"
        @click="emit('delete', category)"><Icon name="trash" :size="15" /></button>
    </div>
  </article>
</template>

<style scoped>
.category-card {
  position: relative;
  background: var(--paper);
  border: 2.5px solid var(--ink);
  border-radius: 14px;
  overflow: hidden;
  box-shadow: 4px 4px 0 var(--ink);
  transition: transform 0.16s ease, box-shadow 0.16s ease;
}
.category-card:hover, .category-card:focus-within {
  transform: translate(-2px, -2px) rotate(-0.6deg);
  box-shadow: 7px 7px 0 var(--ink);
}
.category-card.is-drag-over { outline: 4px solid var(--green); }
.category-card__open {
  display: block;
  width: 100%;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--ink);
  text-align: left;
  font: inherit;
  cursor: pointer;
}
.category-card__frame {
  display: grid;
  place-items: center;
  aspect-ratio: 4 / 3;
  background: var(--yellow);
  border-bottom: 2px solid var(--ink);
}
.category-card__meta { display: flex; flex-direction: column; gap: 3px; padding: 12px; }
.category-card__meta strong { font-size: 0.88rem; overflow-wrap: anywhere; }
.category-card__meta > span { font-size: 0.72rem; color: var(--ink-soft); }
.category-card__tools { position: absolute; top: 7px; right: 7px; display: flex; gap: 5px; }
</style>
