<script setup>
import Icon from './Icon.vue'

defineProps({
  icon: { type: String, default: 'image' },
  title: { type: String, default: 'Nothing here yet' },
  message: { type: String, default: '' },
})
</script>

<template>
  <div class="empty">
    <span class="empty__icon"><Icon :name="icon" :size="30" /></span>
    <h3>{{ $t(title) }}</h3>
    <p v-if="message">{{ $t(message) }}</p>
    <div v-if="$slots.default" class="empty__actions">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 8px;
  padding: clamp(36px, 7vw, 70px) 20px;
  background: rgba(255, 253, 247, 0.55);
  border: 3px dashed var(--ink);
  border-radius: 20px;
}

.empty__icon {
  display: grid;
  place-items: center;
  width: 64px;
  height: 64px;
  border: 2.5px solid var(--ink);
  border-radius: 18px;
  background: var(--yellow);
  box-shadow: 4px 4px 0 var(--ink);
  transform: rotate(-3deg);
  margin-bottom: 4px;
}

.empty h3 {
  margin: 0;
  font-family: var(--font-display);
  font-size: 1.25rem;
}

.empty p {
  margin: 0;
  max-width: 42ch;
  color: var(--ink-soft);
  font-size: 0.9rem;
}

.empty__actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
  margin-top: 8px;
}
</style>
