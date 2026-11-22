<script setup>
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import AppShell from '../components/AppShell.vue'
import Icon from '../components/Icon.vue'

const auth = useAuthStore()

const home = computed(() => {
  if (auth.isAdmin) return { name: 'albums' }
  if (auth.albumId) return { name: 'album', params: { id: auth.albumId } }
  return { name: 'account' }
})
</script>

<template>
  <AppShell>
    <div class="page page--narrow">
      <div class="notfound">
        <div class="notfound__art" aria-hidden="true">
          <span class="nf-circle"></span>
          <span class="nf-triangle"></span>
          <span class="nf-zigzag"></span>
          <strong>404</strong>
        </div>
        <span class="eyebrow eyebrow--pink">{{ $t('Lost in the album') }}</span>
        <h1>{{ $t('This page went wandering') }}</h1>
        <p>
          {{ $t('The page you were looking for isn’t in this album. It may have moved, been renamed, or never existed at all.') }}
        </p>
        <div class="notfound__actions">
          <RouterLink :to="home" class="btn btn--primary">
            <Icon name="arrowRight" :size="18" /> {{ $t('Take me back') }}
          </RouterLink>
          <RouterLink v-if="auth.isAdmin" :to="{ name: 'users' }" class="btn btn--yellow">
            <Icon name="users" :size="18" /> {{ $t('Manage people') }}
          </RouterLink>
        </div>
      </div>
    </div>
  </AppShell>
</template>

<style scoped>
.notfound {
  text-align: center;
  padding: clamp(30px, 6vw, 60px) 20px;
  background: var(--paper);
  border: 3px solid var(--ink);
  border-radius: 24px;
  box-shadow: 8px 8px 0 var(--pink);
  margin-top: 20px;
}

.notfound__art {
  position: relative;
  width: 190px;
  height: 150px;
  margin: 0 auto 22px;
}

.notfound__art strong {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  font-family: var(--font-display);
  font-size: 4.6rem;
  letter-spacing: -0.04em;
  color: var(--ink);
  text-shadow: 4px 4px 0 var(--yellow);
  z-index: 2;
}

.nf-circle {
  position: absolute;
  width: 86px;
  height: 86px;
  border-radius: 50%;
  background: var(--pink);
  border: 3px solid var(--ink);
  left: 0;
  top: 6px;
  opacity: 0.8;
}

.nf-triangle {
  position: absolute;
  width: 0;
  height: 0;
  border-left: 52px solid transparent;
  border-right: 52px solid transparent;
  border-bottom: 84px solid var(--green);
  right: 0;
  bottom: 0;
  transform: rotate(10deg);
}

.nf-zigzag {
  position: absolute;
  width: 120px;
  height: 14px;
  background: repeating-linear-gradient(135deg, var(--blue) 0 8px, transparent 8px 16px);
  border-radius: 4px;
  right: 12px;
  top: 16px;
  transform: rotate(-6deg);
}

.notfound h1 {
  margin: 0;
  font-size: clamp(1.6rem, 4vw, 2.3rem);
}

.notfound p {
  max-width: 48ch;
  margin: 10px auto 22px;
  color: var(--ink-soft);
}

.notfound__actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
}
</style>
