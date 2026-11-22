<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import Icon from './Icon.vue'
import { lockScroll, unlockScroll } from '../lib/scrollLock'

const props = defineProps({
  open: { type: Boolean, default: false },
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  size: { type: String, default: 'md' },
  closeOnBackdrop: { type: Boolean, default: true },
  layer: { type: Number, default: 130 },
})
const emit = defineEmits(['close'])

const panel = ref(null)
let lastActive = null
const scrollOwner = Symbol('modal')

function close() {
  emit('close')
}

function onBackdrop() {
  if (props.closeOnBackdrop) close()
}

function focusables() {
  if (!panel.value) return []
  return Array.from(
    panel.value.querySelectorAll(
      'a[href], button:not([disabled]), textarea, input, select, [tabindex]:not([tabindex="-1"])',
    ),
  ).filter((el) => el.offsetParent !== null || el === document.activeElement)
}

function onKeydown(event) {
  if (!props.open) return
  if (event.key === 'Escape') {
    event.stopPropagation()
    close()
    return
  }
  if (event.key === 'Tab') {
    const nodes = focusables()
    if (!nodes.length) return
    const first = nodes[0]
    const last = nodes[nodes.length - 1]
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault()
      last.focus()
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault()
      first.focus()
    }
  }
}

watch(
  () => props.open,
  async (open) => {
    if (open) {
      lastActive = document.activeElement
      lockScroll(scrollOwner)
      await nextTick()
      panel.value?.focus()
    } else {
      unlockScroll(scrollOwner)
      if (lastActive && typeof lastActive.focus === 'function') lastActive.focus()
    }
  },
)

onBeforeUnmount(() => {
  unlockScroll(scrollOwner)
})
</script>

<template>
  <Teleport to="body">
    <Transition name="modal">
      <div v-if="open" class="modal-backdrop" :style="{ zIndex: layer }" @mousedown.self="onBackdrop">
        <div
          ref="panel"
          class="modal"
          :class="`modal--${size}`"
          role="dialog"
          aria-modal="true"
          :aria-label="$t(title || 'Dialog')"
          tabindex="-1"
          @keydown="onKeydown"
        >
          <header class="modal__header">
            <div class="modal__heading">
              <h2>{{ $t(title) }}</h2>
              <p v-if="subtitle">{{ $t(subtitle) }}</p>
            </div>
            <div class="modal__header-actions">
              <slot name="actions" />
              <button class="icon-btn icon-btn--small" type="button" :aria-label="$t('Close')" @click="close">
                <Icon name="close" :size="18" :stroke-width="2.4" />
              </button>
            </div>
          </header>
          <div class="modal__body">
            <slot />
          </div>
          <footer v-if="$slots.footer" class="modal__footer">
            <slot name="footer" />
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 130;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: rgba(27, 27, 31, 0.55);
  backdrop-filter: blur(3px);
  overflow-y: auto;
}

.modal {
  width: min(620px, 100%);
  max-height: calc(100dvh - 48px);
  display: flex;
  flex-direction: column;
  background: var(--paper);
  border: 3px solid var(--ink);
  border-radius: 22px;
  box-shadow: 10px 10px 0 var(--ink);
  outline: none;
}

.modal--sm {
  width: min(440px, 100%);
}

.modal--lg {
  width: min(820px, 100%);
}

.modal--xl {
  width: min(1080px, 100%);
}

.modal__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 20px 22px 14px;
  border-bottom: 2.5px dashed var(--ink);
}

.modal__heading h2 {
  margin: 0;
  font-family: var(--font-display);
  font-size: 1.35rem;
  letter-spacing: -0.02em;
}

.modal__heading p {
  margin: 4px 0 0;
  color: var(--ink-soft);
  font-size: 0.9rem;
}

.modal__header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.modal__body {
  padding: 20px 22px;
  overflow-y: auto;
}

.modal__footer {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 10px;
  padding: 16px 22px 20px;
  border-top: 2.5px dashed var(--ink);
}

.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.18s ease;
}

.modal-enter-active .modal,
.modal-leave-active .modal {
  transition: transform 0.22s cubic-bezier(0.2, 0.9, 0.3, 1.2), opacity 0.18s ease;
}

.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}

.modal-enter-from .modal,
.modal-leave-to .modal {
  transform: translateY(18px) scale(0.97);
  opacity: 0;
}

@media (max-width: 640px) {
  .modal-backdrop {
    padding: 0;
    align-items: flex-end;
  }

  .modal {
    width: 100%;
    max-height: 92dvh;
    border-radius: 22px 22px 0 0;
    border-bottom: none;
    box-shadow: 0 -8px 0 rgba(27, 27, 31, 0.18);
  }
}
</style>
