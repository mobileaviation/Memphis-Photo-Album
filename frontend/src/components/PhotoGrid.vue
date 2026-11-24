<script setup>
import PhotoCard from './PhotoCard.vue'
import CategoryCard from './CategoryCard.vue'
import EmptyState from './EmptyState.vue'
import Icon from './Icon.vue'

const props = defineProps({
  photos: { type: Array, default: () => [] },
  categories: { type: Array, default: () => [] },
  showCategoryUp: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  selectable: { type: Boolean, default: false },
  selectedIds: { type: [Array, Set], default: () => [] },
  editable: { type: Boolean, default: false },
  loadingMore: { type: Boolean, default: false },
  canLoadMore: { type: Boolean, default: false },
})

const emit = defineEmits(['open', 'toggle-select', 'edit', 'delete', 'load-more', 'open-category', 'edit-category', 'delete-category', 'drop-photo', 'category-up'])

function isSelected(id) {
  if (props.selectedIds instanceof Set) return props.selectedIds.has(id)
  return (props.selectedIds || []).includes(id)
}
</script>

<template>
  <div class="photo-grid-wrap">
    <div v-if="loading" class="photo-grid" aria-hidden="true">
      <div v-for="n in 8" :key="n" class="skeleton-card">
        <div class="skeleton skeleton-card__image"></div>
        <div class="skeleton skeleton-card__line"></div>
        <div class="skeleton skeleton-card__line skeleton-card__line--short"></div>
      </div>
    </div>

    <div v-else-if="!photos.length && !categories.length && !showCategoryUp">
      <slot name="empty">
        <EmptyState
          icon="image"
           title="No photos or videos here yet"
           message="Upload a few favourites or open another category."
        />
      </slot>
    </div>

    <template v-else>
      <div class="photo-grid">
        <button v-if="showCategoryUp" class="category-up" type="button" :aria-label="$t('Up to parent category')"
          @click="emit('category-up')">
          <span class="category-up__frame"><Icon name="arrowLeft" :size="64" /></span>
          <span class="category-up__label">{{ $t('Up one level') }}</span>
        </button>
        <CategoryCard
          v-for="category in categories"
          :key="`category-${category.id}`"
          :category="category"
          :editable="editable"
          @open="emit('open-category', $event)"
          @edit="emit('edit-category', $event)"
          @delete="emit('delete-category', $event)"
          @drop-photo="emit('drop-photo', $event)"
        />
        <PhotoCard
          v-for="(photo, index) in photos"
          :key="photo.id"
          :photo="photo"
          :selectable="selectable"
          :selected="isSelected(photo.id)"
          :editable="editable"
          @open="emit('open', photo, index)"
          @toggle-select="emit('toggle-select', $event)"
          @edit="emit('edit', $event)"
          @delete="emit('delete', $event)"
        />
      </div>

      <div v-if="canLoadMore" class="load-more">
        <button class="btn btn--yellow" type="button" :disabled="loadingMore" @click="emit('load-more')">
          <span v-if="loadingMore" class="spinner spinner--small"></span>
          <Icon v-else name="plus" :size="16" />
          {{ $t(loadingMore ? 'Loading…' : 'Load more') }}
        </button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.photo-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(185px, 1fr));
  gap: 18px;
}

.category-up {
  display: flex;
  flex-direction: column;
  padding: 0;
  border: 2.5px solid var(--ink);
  border-radius: 14px;
  overflow: hidden;
  background: var(--paper);
  color: var(--ink);
  font: inherit;
  text-align: left;
  cursor: pointer;
  box-shadow: 4px 4px 0 var(--ink);
  transition: transform 0.16s ease, box-shadow 0.16s ease;
}
.category-up:hover, .category-up:focus-visible {
  transform: translate(-2px, -2px);
  box-shadow: 7px 7px 0 var(--ink);
}
.category-up__frame {
  display: grid;
  place-items: center;
  width: 100%;
  aspect-ratio: 4 / 3;
  background: var(--cream);
  border-bottom: 2px solid var(--ink);
}
.category-up__label { padding: 12px; font-size: 0.88rem; font-weight: 700; }

.skeleton-card {
  background: var(--paper);
  border: 2.5px solid var(--ink);
  border-radius: 14px;
  padding: 8px;
  box-shadow: 4px 4px 0 rgba(27, 27, 31, 0.25);
}

.skeleton-card__image {
  aspect-ratio: 4 / 3;
  border-radius: 9px;
}

.skeleton-card__line {
  height: 11px;
  margin: 9px 2px 0;
}

.skeleton-card__line--short {
  width: 55%;
  margin-top: 6px;
}

.load-more {
  display: flex;
  justify-content: center;
  padding: 26px 0 4px;
}

.spinner--small {
  width: 16px;
  height: 16px;
  border-width: 2px;
}

@media (max-width: 700px) {
  .photo-grid {
    grid-template-columns: repeat(auto-fill, minmax(145px, 1fr));
    gap: 12px;
  }
}

@media (max-width: 380px) {
  .photo-grid {
    grid-template-columns: 1fr;
  }
}
</style>
