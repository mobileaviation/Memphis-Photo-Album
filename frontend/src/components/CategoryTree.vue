<script setup>
import { ref } from 'vue'
import CategoryNode from './CategoryNode.vue'
import Icon from './Icon.vue'

const props = defineProps({
  tree: { type: Array, default: () => [] },
  activeId: { type: [Number, String], default: 'all' },
  totalCount: { type: Number, default: 0 },
  uncategorizedCount: { type: Number, default: 0 },
  editable: { type: Boolean, default: false },
  canDrop: { type: Boolean, default: false },
})

const emit = defineEmits(['select', 'create', 'edit', 'drop-photo'])

const uncatDragOver = ref(false)

function onUncatDrop(event) {
  if (!props.canDrop) return
  event.preventDefault()
  uncatDragOver.value = false
  const id = Number(event.dataTransfer.getData('text/photo-id') || event.dataTransfer.getData('text/plain'))
  if (id) emit('drop-photo', { photoId: id, categoryId: null })
}
</script>

<template>
  <aside class="tree panel" :aria-label="$t('Categories')">
    <div class="tree__head">
      <div class="tree__title">
        <Icon name="folderTree" :size="18" />
        <h2>{{ $t('Categories') }}</h2>
      </div>
      <button
        v-if="editable"
        class="icon-btn icon-btn--small"
        type="button"
        :aria-label="$t('New top-level category')"
        :title="$t('New category')"
        @click="emit('create', null)"
      >
        <Icon name="plus" :size="16" :stroke-width="2.6" />
      </button>
    </div>

    <div class="tree__scroll">
      <button
        class="tree__all"
        :class="{ 'is-active': activeId === 'all' }"
        type="button"
        @click="emit('select', 'all')"
      >
        <span class="tree__all-icon"><Icon name="grid" :size="15" /></span>
        <span>{{ $t('All photos') }}</span>
        <span class="tree__count">{{ totalCount }}</span>
      </button>

      <div
        v-if="editable || uncategorizedCount > 0"
        class="tree__uncat"
        :class="{ 'is-active': activeId === 'uncat', 'is-drag-over': uncatDragOver }"
        @dragover.prevent="canDrop && (uncatDragOver = true)"
        @dragleave="uncatDragOver = false"
        @drop="onUncatDrop"
      >
        <button class="tree__uncat-btn" type="button" @click="emit('select', 'uncat')">
          <span class="tree__uncat-icon"><Icon name="image" :size="15" /></span>
          <span>{{ $t('Uncategorized') }}</span>
          <span class="tree__count">{{ uncategorizedCount }}</span>
        </button>
      </div>

      <ul v-if="tree.length" class="tree__list">
        <CategoryNode
          v-for="node in tree"
          :key="node.id"
          :node="node"
          :active-id="activeId"
          :editable="editable"
          :can-drop="canDrop"
          @select="emit('select', $event)"
          @create="emit('create', $event)"
          @edit="emit('edit', $event)"
          @drop-photo="emit('drop-photo', $event)"
        />
      </ul>

      <div v-else class="tree__empty">
        <span class="tree__empty-art"><Icon name="folderPlus" :size="24" /></span>
        <p>{{ $t('No categories yet.') }}</p>
        <button v-if="editable" class="btn btn--sm btn--yellow" type="button" @click="emit('create', null)">
          <Icon name="plus" :size="14" /> {{ $t('Add one') }}
        </button>
      </div>
    </div>

    <p v-if="editable" class="tree__hint">
      <Icon name="move" :size="14" /> {{ $t('Drag photos onto a category to file them.') }}
    </p>
  </aside>
</template>

<style scoped>
.tree {
  display: flex;
  flex-direction: column;
  padding: 14px 12px 10px;
  min-height: 320px;
}

.tree__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 0 4px 10px;
  border-bottom: 2px dashed var(--ink);
  margin-bottom: 8px;
}

.tree__title {
  display: flex;
  align-items: center;
  gap: 7px;
}

.tree__title h2 {
  margin: 0;
  font-family: var(--font-display);
  font-size: 0.98rem;
  letter-spacing: 0.01em;
}

.tree__scroll {
  flex: 1;
  overflow-y: auto;
  max-height: calc(100dvh - 300px);
  padding-right: 2px;
}

.tree__all,
.tree__uncat-btn {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px;
  border: none;
  background: transparent;
  border-radius: 9px;
  font-family: inherit;
  font-size: 0.88rem;
  font-weight: 700;
  color: var(--ink);
  cursor: pointer;
  text-align: left;
}

.tree__all:hover,
.tree__uncat-btn:hover {
  background: var(--cream);
}

.tree__all.is-active,
.tree__uncat.is-active .tree__uncat-btn {
  background: var(--yellow);
  box-shadow: inset 0 0 0 2px var(--ink);
}

.tree__all-icon,
.tree__uncat-icon {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border: 2px solid var(--ink);
  border-radius: 7px;
  background: var(--paper);
  flex: none;
}

.tree__all-icon {
  background: var(--pink);
  color: #fff;
}

.tree__uncat-icon {
  background: var(--orange);
}

.tree__count {
  margin-left: auto;
  font-size: 0.68rem;
  font-weight: 800;
  color: var(--ink-soft);
  background: var(--paper);
  border: 1.5px solid var(--ink);
  border-radius: 999px;
  padding: 0 6px;
  min-width: 20px;
  text-align: center;
}

.tree__uncat {
  border-radius: 9px;
  margin-bottom: 4px;
}

.tree__uncat.is-drag-over {
  background: var(--green-soft);
  box-shadow: inset 0 0 0 2.5px var(--green);
}

.tree__list {
  list-style: none;
  margin: 0;
  padding: 0;
}

.tree__empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 26px 12px;
  text-align: center;
  color: var(--ink-soft);
  font-size: 0.84rem;
}

.tree__empty p {
  margin: 0;
}

.tree__empty-art {
  display: grid;
  place-items: center;
  width: 48px;
  height: 48px;
  border: 2.5px dashed var(--ink);
  border-radius: 50%;
  color: var(--ink);
}

.tree__hint {
  display: flex;
  align-items: center;
  gap: 5px;
  margin: 10px 4px 0;
  padding-top: 8px;
  border-top: 2px dashed var(--ink);
  font-size: 0.72rem;
  color: var(--ink-soft);
}

@media (max-width: 1100px) {
  .tree__scroll {
    max-height: none;
  }
}
</style>
