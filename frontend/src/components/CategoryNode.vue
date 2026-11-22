<script setup>
import { computed, ref } from 'vue'
import Icon from './Icon.vue'

const props = defineProps({
  node: { type: Object, required: true },
  depth: { type: Number, default: 0 },
  activeId: { type: [Number, String, null], default: null },
  editable: { type: Boolean, default: false },
  canDrop: { type: Boolean, default: false },
})

const emit = defineEmits(['select', 'create', 'edit', 'drop-photo'])

const expanded = ref(true)
const dragOver = ref(false)

const dotColors = ['pink', 'blue', 'green', 'purple', 'orange', 'yellow']
const dot = computed(() => dotColors[props.depth % dotColors.length])
const isActive = computed(() => Number(props.activeId) === props.node.id)
const hasChildren = computed(() => (props.node.children || []).length > 0)

function toggle() {
  expanded.value = !expanded.value
}

function onDragOver(event) {
  if (!props.canDrop) return
  event.preventDefault()
  event.dataTransfer.dropEffect = 'move'
  dragOver.value = true
}

function onDragLeave() {
  dragOver.value = false
}

function onDrop(event) {
  if (!props.canDrop) return
  event.preventDefault()
  dragOver.value = false
  const id = Number(event.dataTransfer.getData('text/photo-id') || event.dataTransfer.getData('text/plain'))
  if (id) emit('drop-photo', { photoId: id, categoryId: props.node.id })
}
</script>

<template>
  <li class="node">
    <div
      class="node__row"
      :class="{ 'is-active': isActive, 'is-drag-over': dragOver }"
      :style="{ paddingLeft: `${8 + depth * 14}px` }"
      @dragover="onDragOver"
      @dragleave="onDragLeave"
      @drop="onDrop"
    >
      <button
        v-if="hasChildren"
        class="node__toggle"
        type="button"
        :aria-label="$t(expanded ? 'Collapse category' : 'Expand category')"
        :aria-expanded="expanded"
        @click.stop="toggle"
      >
        <Icon name="chevronRight" :size="14" :class="{ 'is-open': expanded }" :stroke-width="2.6" />
      </button>
      <span v-else class="node__toggle-spacer"></span>

      <button class="node__main" type="button" @click="emit('select', node.id)">
        <span class="node__dot" :class="`node__dot--${dot}`"></span>
        <span class="node__name">{{ node.name }}</span>
        <span v-if="node.total_photos" class="node__count">{{ node.total_photos }}</span>
      </button>

      <div v-if="editable" class="node__actions">
        <button
          class="node__action"
          type="button"
          :aria-label="$t('Add subcategory to {name}', { name: node.name })"
          :title="$t('Add subcategory')"
          @click.stop="emit('create', node.id)"
        >
          <Icon name="plus" :size="13" :stroke-width="2.6" />
        </button>
        <button
          class="node__action"
          type="button"
          :aria-label="$t('Edit {name}', { name: node.name })"
          :title="$t('Edit category')"
          @click.stop="emit('edit', node)"
        >
          <Icon name="edit" :size="13" :stroke-width="2.2" />
        </button>
      </div>
    </div>

    <Transition name="tree">
      <ul v-if="hasChildren && expanded" class="node__children">
        <CategoryNode
          v-for="child in node.children"
          :key="child.id"
          :node="child"
          :depth="depth + 1"
          :active-id="activeId"
          :editable="editable"
          :can-drop="canDrop"
          @select="emit('select', $event)"
          @create="emit('create', $event)"
          @edit="emit('edit', $event)"
          @drop-photo="emit('drop-photo', $event)"
        />
      </ul>
    </Transition>
  </li>
</template>

<style scoped>
.node {
  list-style: none;
  margin: 0;
}

.node__row {
  display: flex;
  align-items: center;
  gap: 2px;
  padding-right: 6px;
  border-radius: 9px;
  transition: background 0.12s ease, box-shadow 0.12s ease;
}

.node__row:hover {
  background: var(--cream);
}

.node__row.is-active {
  background: var(--yellow);
  box-shadow: inset 0 0 0 2px var(--ink);
}

.node__row.is-drag-over {
  background: var(--green-soft);
  box-shadow: inset 0 0 0 2.5px var(--green);
}

.node__toggle,
.node__toggle-spacer {
  width: 20px;
  height: 24px;
  flex: none;
  display: grid;
  place-items: center;
  border: none;
  background: transparent;
  padding: 0;
  color: var(--ink-soft);
  cursor: pointer;
}

.node__toggle :deep(svg) {
  transition: transform 0.15s ease;
}

.node__toggle :deep(svg.is-open) {
  transform: rotate(90deg);
}

.node__main {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 7px 2px;
  border: none;
  background: transparent;
  font-family: inherit;
  font-size: 0.87rem;
  font-weight: 600;
  color: var(--ink);
  cursor: pointer;
  text-align: left;
}

.node__dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  border: 1.5px solid var(--ink);
  flex: none;
}

.node__dot--pink {
  background: var(--pink);
}
.node__dot--blue {
  background: var(--blue);
}
.node__dot--green {
  background: var(--green);
}
.node__dot--purple {
  background: var(--purple);
}
.node__dot--orange {
  background: var(--orange);
}
.node__dot--yellow {
  background: var(--yellow);
}

.node__name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.node__count {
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

.node__row.is-active .node__count {
  background: var(--paper);
  color: var(--ink);
}

.node__actions {
  display: flex;
  gap: 1px;
  opacity: 0;
  transition: opacity 0.12s ease;
}

.node__row:hover .node__actions,
.node__row:focus-within .node__actions {
  opacity: 1;
}

.node__action {
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  padding: 0;
  border: none;
  background: transparent;
  border-radius: 6px;
  color: var(--ink-soft);
  cursor: pointer;
}

.node__action:hover {
  background: var(--paper);
  color: var(--ink);
  box-shadow: 1px 1px 0 var(--ink);
}

.node__children {
  list-style: none;
  margin: 0;
  padding: 0;
}

.tree-enter-active,
.tree-leave-active {
  transition: opacity 0.12s ease;
}

.tree-enter-from,
.tree-leave-to {
  opacity: 0;
}

@media (hover: none) {
  .node__actions {
    opacity: 0.7;
  }
}
</style>
