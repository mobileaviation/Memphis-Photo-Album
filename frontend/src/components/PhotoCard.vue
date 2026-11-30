<script setup>
import { computed } from 'vue'
import { formatDate, formatDuration } from '../lib/format'
import { mediaUrl } from '../api'
import Icon from './Icon.vue'

const props = defineProps({
  photo: { type: Object, required: true },
  selectable: { type: Boolean, default: false },
  selected: { type: Boolean, default: false },
  editable: { type: Boolean, default: false },
})

const emit = defineEmits(['open', 'toggle-select', 'edit', 'delete'])

const label = computed(() => props.photo.title || props.photo.original_name)
const dateLabel = computed(() => formatDate(props.photo.taken_at || props.photo.created_at))

function activate() {
  if (props.selectable) emit('toggle-select', props.photo.id)
  else emit('open', props.photo)
}

function onKeydown(event) {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    activate()
  }
}

function onDragStart(event) {
  if (!props.editable) {
    event.preventDefault()
    return
  }
  event.dataTransfer.setData('text/photo-id', String(props.photo.id))
  event.dataTransfer.setData('text/plain', String(props.photo.id))
  event.dataTransfer.effectAllowed = 'move'
}
</script>

<template>
  <article
    class="photo-card"
    :class="{ 'is-selected': selected, 'is-selectable': selectable, 'is-editable': editable }"
    :draggable="editable"
    tabindex="0"
    role="button"
    :aria-label="$t(selectable ? (selected ? 'Deselect {name}' : 'Select {name}') : 'Open {name}', { name: label })"
    :aria-pressed="selectable ? selected : undefined"
    @click="activate"
    @keydown="onKeydown"
    @dragstart="onDragStart"
  >
    <div class="photo-card__frame">
      <img :src="mediaUrl(photo.id, 'thumb')" :alt="label" loading="lazy" draggable="false" />
      <span v-if="photo.is_live_photo && !selectable" class="photo-card__live" :title="$t('Live Photo')"><Icon name="livePhoto" :size="14" /> {{ $t('Live Photo') }}</span>
      <span v-if="photo.is_video && !selectable" class="photo-card__live" :title="$t('Video')"><Icon name="video" :size="14" /> {{ $t('Video') }} · {{ formatDuration(photo.duration_seconds) }}</span>
      <span v-if="dateLabel" class="photo-card__date">{{ dateLabel }}</span>

      <span v-if="selectable" class="photo-card__check" :class="{ 'is-on': selected }">
        <Icon v-if="selected" name="check" :size="15" :stroke-width="3" />
      </span>

      <div v-if="editable && !selectable" class="photo-card__tools">
        <button
          class="photo-tool"
          type="button"
          :aria-label="$t(photo.is_video ? 'Edit video' : 'Edit photo')"
          :title="$t(photo.is_video ? 'Edit video' : 'Edit photo')"
          @click.stop="emit('edit', photo)"
        >
          <Icon name="edit" :size="15" />
        </button>
        <button
          class="photo-tool photo-tool--danger"
          type="button"
          :aria-label="$t(photo.is_video ? 'Delete video' : 'Delete photo')"
          :title="$t(photo.is_video ? 'Delete video' : 'Delete photo')"
          @click.stop="emit('delete', photo)"
        >
          <Icon name="trash" :size="15" />
        </button>
      </div>

      <span v-if="photo.category_name" class="photo-card__category">{{ photo.category_name }}</span>
    </div>

    <div class="photo-card__meta">
      <div class="photo-card__text">
        <strong>{{ label }}</strong>
        <span v-if="photo.uploader_name">{{ photo.uploader_name }}</span>
        <span v-if="photo.people?.length">{{ photo.people.join(', ') }}</span>
      </div>
      <span
        v-if="photo.rating"
        class="photo-card__rating"
        :title="$t('Rated {rating} of 5 stars', { rating: photo.rating })"
        :aria-label="$t('Rated {rating} of 5 stars', { rating: photo.rating })"
      >
        <Icon name="star" :size="12" :stroke-width="2.2" /> {{ photo.rating }}
      </span>
    </div>
  </article>
</template>

<style scoped>
.photo-card__live { position: absolute; top: 7px; left: 7px; display: flex; align-items: center; gap: 4px; padding: 3px 6px; border: 1.5px solid var(--ink); border-radius: 999px; background: var(--paper); font-size: 0.62rem; font-weight: 700; }
.photo-card {
  position: relative;
  display: flex;
  flex-direction: column;
  background: var(--paper);
  border: 2.5px solid var(--ink);
  border-radius: 14px;
  overflow: hidden;
  cursor: pointer;
  box-shadow: 4px 4px 0 var(--ink);
  transition: transform 0.16s ease, box-shadow 0.16s ease;
  outline: none;
}

.photo-card:hover,
.photo-card:focus-visible {
  transform: translate(-2px, -2px) rotate(-0.6deg);
  box-shadow: 7px 7px 0 var(--ink);
}

.photo-card.is-selected {
  box-shadow: 0 0 0 3px var(--green), 5px 5px 0 var(--ink);
}

.photo-card.is-selected .photo-card__frame {
  background: var(--green-soft);
}

.photo-card__frame {
  position: relative;
  aspect-ratio: 4 / 3;
  background: #efe7d6;
  border-bottom: 2px solid var(--ink);
  overflow: hidden;
}

.photo-card__frame img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 0.35s ease;
}

.photo-card:hover .photo-card__frame img {
  transform: scale(1.05);
}

.photo-card__date {
  position: absolute;
  left: 7px;
  bottom: 7px;
  padding: 2px 7px;
  border: 1.5px solid var(--ink);
  border-radius: 999px;
  background: rgba(255, 253, 247, 0.92);
  font-size: 0.64rem;
  font-weight: 700;
  letter-spacing: 0.02em;
}

.photo-card__category {
  position: absolute;
  right: 7px;
  top: 7px;
  max-width: 60%;
  padding: 2px 7px;
  border: 1.5px solid var(--ink);
  border-radius: 999px;
  background: var(--yellow);
  font-size: 0.62rem;
  font-weight: 800;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.photo-card__check {
  position: absolute;
  left: 7px;
  top: 7px;
  width: 24px;
  height: 24px;
  border: 2px solid var(--ink);
  border-radius: 8px;
  background: var(--paper);
  display: grid;
  place-items: center;
  transition: background 0.12s ease;
}

.photo-card__check.is-on {
  background: var(--green);
}

.photo-card__tools {
  position: absolute;
  right: 7px;
  bottom: 7px;
  display: flex;
  gap: 5px;
  opacity: 0;
  transform: translateY(3px);
  transition: opacity 0.15s ease, transform 0.15s ease;
}

.photo-card:hover .photo-card__tools,
.photo-card:focus-within .photo-card__tools {
  opacity: 1;
  transform: none;
}

.photo-tool {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  padding: 0;
  border: 2px solid var(--ink);
  border-radius: 8px;
  background: var(--paper);
  color: var(--ink);
  cursor: pointer;
  box-shadow: 2px 2px 0 var(--ink);
}

.photo-tool:hover {
  background: var(--yellow);
}

.photo-tool--danger:hover {
  background: var(--pink);
  color: #fff;
}

.photo-card__meta {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px 9px;
}

.photo-card__text {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.photo-card__rating {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  flex: none;
  padding: 2px 6px;
  border: 1.5px solid var(--ink);
  border-radius: 999px;
  background: var(--orange-soft);
  color: var(--ink);
  font-size: 0.68rem;
  font-weight: 800;
}

.photo-card__rating :deep(svg) {
  fill: var(--orange);
  color: var(--orange);
}

.photo-card__text strong {
  font-size: 0.8rem;
  font-weight: 700;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.photo-card__text span {
  font-size: 0.68rem;
  color: var(--ink-soft);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (hover: none) {
  .photo-card__tools {
    opacity: 1;
    transform: none;
  }
}
</style>
