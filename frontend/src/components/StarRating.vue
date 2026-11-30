<script setup>
import { computed } from 'vue'
import { t } from '../i18n'
import Icon from './Icon.vue'

const props = defineProps({
  modelValue: { type: Number, default: 0 },
  editable: { type: Boolean, default: false },
  size: { type: [Number, String], default: 22 },
})
const emit = defineEmits(['update:modelValue'])

const rating = computed(() => Math.min(5, Math.max(0, Number(props.modelValue) || 0)))
const label = computed(() =>
  rating.value
    ? t('Rated {rating} of 5 stars', { rating: rating.value })
    : t('Not rated yet'),
)

function choose(value) {
  if (!props.editable) return
  emit('update:modelValue', rating.value === value ? 0 : value)
}
</script>

<template>
  <span
    class="stars"
    :class="{ 'stars--editable': editable }"
    :role="editable ? 'group' : 'img'"
    :aria-label="label"
  >
    <template v-if="editable">
      <button
        v-for="value in 5"
        :key="value"
        class="star"
        :class="{ 'star--on': value <= rating }"
        type="button"
        :aria-label="rating === value ? $t('Clear rating') : $t('Rate {rating} of 5 stars', { rating: value })"
        :aria-pressed="rating === value"
        :title="rating === value ? $t('Clear rating') : $t('Rate {rating} of 5 stars', { rating: value })"
        @click.stop="choose(value)"
      >
        <Icon name="star" :size="size" :stroke-width="1.8" />
      </button>
    </template>
    <template v-else>
      <span
        v-for="value in 5"
        :key="value"
        class="star star--readonly"
        :class="{ 'star--on': value <= rating }"
      >
        <Icon name="star" :size="size" :stroke-width="1.8" />
      </span>
    </template>
  </span>
</template>

<style scoped>
.stars {
  display: inline-flex;
  align-items: center;
  gap: 1px;
}

.star {
  display: inline-grid;
  place-items: center;
  padding: 1px;
  border: 0;
  background: transparent;
  color: var(--ink-soft);
  opacity: 0.45;
  line-height: 1;
}

.stars--editable .star {
  cursor: pointer;
  border-radius: 4px;
  transition: transform 0.12s ease, color 0.12s ease;
}

.stars--editable .star:hover,
.stars--editable .star:focus-visible {
  color: var(--orange);
  opacity: 1;
  transform: translateY(-1px);
}

.star--on {
  color: var(--orange);
  opacity: 1;
}

.stars--editable .star :deep(svg) {
  transition: fill 0.12s ease;
}

.star--on :deep(svg),
.stars--editable .star:hover :deep(svg),
.stars--editable .star:focus-visible :deep(svg) {
  fill: currentColor;
}

.star--readonly {
  cursor: default;
}
</style>
