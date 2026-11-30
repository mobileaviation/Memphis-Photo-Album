<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { initials } from '../lib/format'
import BrandMark from './BrandMark.vue'
import Icon from './Icon.vue'
import SearchModal from './SearchModal.vue'
import NotificationCenter from './NotificationCenter.vue'
import LanguageSwitcher from './LanguageSwitcher.vue'
import ThemeSwitcher from './ThemeSwitcher.vue'

const auth = useAuthStore()
const router = useRouter()

const userMenu = ref(false)
const mobileMenu = ref(false)
const searchOpen = ref(false)

function openSearch() {
  closeMenus()
  searchOpen.value = true
}

const homeLink = computed(() => {
  if (auth.isAdmin) return { name: 'albums' }
  if (auth.albumId) return { name: 'album', params: { id: auth.albumId } }
  return { name: 'account' }
})

const navItems = computed(() => {
  const items = []
  if (auth.isAdmin) {
    items.push({ label: 'Albums', to: { name: 'albums' }, icon: 'albums' })
    items.push({ label: 'People', to: { name: 'users' }, icon: 'users' })
  } else if (auth.albumId) {
    items.push({
      label: 'My album',
      to: { name: 'album', params: { id: auth.albumId } },
      icon: 'albums',
    })
  }
  items.push({ label: 'Account', to: { name: 'account' }, icon: 'user' })
  return items
})

function closeMenus() {
  userMenu.value = false
  mobileMenu.value = false
}

function onDocumentClick(event) {
  if (!event.target.closest?.('.user-menu')) userMenu.value = false
}

function onKeydown(event) {
  if (event.key === 'Escape') closeMenus()
}

function signOut() {
  closeMenus()
  auth.logout()
  router.push({ name: 'login' })
}

onMounted(() => {
  document.addEventListener('click', onDocumentClick)
  document.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('click', onDocumentClick)
  document.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div class="shell">
    <div class="shell-bg" aria-hidden="true">
      <span class="bg-shape bg-shape--circle"></span>
      <span class="bg-shape bg-shape--triangle"></span>
      <span class="bg-shape bg-shape--zigzag"></span>
      <span class="bg-dots"></span>
    </div>

    <header class="topbar">
      <div class="topbar__inner">
        <RouterLink :to="homeLink" class="brand" :aria-label="$t('MeMenTos home')" @click="closeMenus">
          <BrandMark :size="42" />
          <span class="brand__text">
            <strong>MeMenTos</strong>
            <small>{{ $t('photo album') }}</small>
          </span>
        </RouterLink>

        <nav class="topnav" :aria-label="$t('Main navigation')">
          <RouterLink
            v-for="item in navItems"
            :key="item.label"
            :to="item.to"
            class="topnav__link"
            active-class="is-active"
          >
            <Icon :name="item.icon" :size="18" />
            <span>{{ $t(item.label) }}</span>
          </RouterLink>
          <button class="topnav__link nav-search" type="button" @click="openSearch">
            <Icon name="search" :size="18" /><span>{{ $t('Search') }}</span>
          </button>
        </nav>

        <div class="topbar__right">
          <NotificationCenter />
          <span class="role-pill" :class="`role-pill--${auth.user?.role}`">{{ $t(auth.roleLabel) }}</span>

          <div class="user-menu">
            <button
              class="user-chip"
              type="button"
              :aria-expanded="userMenu"
              aria-haspopup="menu"
              @click.stop="userMenu = !userMenu"
            >
              <span class="avatar" :class="`avatar--${auth.user?.role}`">{{ initials(auth.user?.display_name) }}</span>
              <span class="user-chip__name">{{ auth.user?.display_name }}</span>
              <Icon name="chevronDown" :size="16" :class="{ 'is-flipped': userMenu }" />
            </button>
            <Transition name="pop">
              <div v-if="userMenu" class="user-dropdown" role="menu">
                <div class="user-dropdown__meta">
                  <strong>{{ auth.user?.display_name }}</strong>
                  <span>@{{ auth.user?.username }}</span>
                  <span v-if="auth.user?.album_name" class="user-dropdown__album">
                    <Icon name="folder" :size="14" /> {{ auth.user.album_name }}
                  </span>
                </div>
                <div class="user-dropdown__language"><LanguageSwitcher /></div>
                <div class="user-dropdown__language"><ThemeSwitcher /></div>
                <RouterLink :to="{ name: 'account' }" class="user-dropdown__item" @click="closeMenus">
                  <Icon name="account" :size="18" /> {{ $t('Account settings') }}
                </RouterLink>
                <RouterLink v-if="auth.isAdmin" :to="{ name: 'piwigo-import' }" class="user-dropdown__item" @click="closeMenus">
                  <Icon name="download" :size="18" /> {{ $t('Import from Piwigo') }}
                </RouterLink>
                <RouterLink v-if="auth.isAdmin" :to="{ name: 'face-people' }" class="user-dropdown__item" @click="closeMenus">
                  <Icon name="image" :size="18" /> {{ $t('Face labels and references') }}
                </RouterLink>
                <button class="user-dropdown__item" type="button" @click="openSearch">
                  <Icon name="search" :size="18" /> {{ $t('Search') }}
                </button>
                <button class="user-dropdown__item user-dropdown__item--danger" type="button" @click="signOut">
                  <Icon name="logout" :size="18" /> {{ $t('Sign out') }}
                </button>
              </div>
            </Transition>
          </div>

          <button
            class="icon-btn mobile-only"
            type="button"
            :aria-label="$t('Open menu')"
            :aria-expanded="mobileMenu"
            @click="mobileMenu = true"
          >
            <Icon name="menu" :size="22" />
          </button>
        </div>
      </div>
    </header>

    <main class="shell-main">
      <slot />
    </main>

    <footer class="shell-footer">
      <div class="shell-footer__inner">
        <span><strong>MeMenTos</strong> {{ $t('· bold shapes, happy photos') }}</span>
        <LanguageSwitcher />
        <span class="shell-footer__roles">{{ $t('Admin · Member · Viewer') }}</span>
      </div>
    </footer>

    <Teleport to="body">
      <Transition name="drawer">
        <div v-if="mobileMenu" class="mobile-drawer" @click.self="mobileMenu = false">
          <div class="mobile-drawer__panel">
            <div class="mobile-drawer__top">
              <div class="brand">
                <BrandMark :size="40" />
                <span class="brand__text"><strong>MeMenTos</strong><small>{{ $t('photo album') }}</small></span>
              </div>
              <button class="icon-btn" type="button" :aria-label="$t('Close menu')" @click="mobileMenu = false">
                <Icon name="close" :size="22" />
              </button>
            </div>

            <div class="mobile-drawer__user">
              <span class="avatar avatar--lg" :class="`avatar--${auth.user?.role}`">{{ initials(auth.user?.display_name) }}</span>
              <div>
                <strong>{{ auth.user?.display_name }}</strong>
                <span>{{ $t(auth.roleLabel) }}<template v-if="auth.user?.album_name"> · {{ auth.user.album_name }}</template></span>
              </div>
            </div>

            <LanguageSwitcher />
            <ThemeSwitcher />
            <nav class="mobile-nav" :aria-label="$t('Mobile navigation')">
              <RouterLink
                v-for="item in navItems"
                :key="item.label"
                :to="item.to"
                class="mobile-nav__link"
                active-class="is-active"
                @click="closeMenus"
              >
                <Icon :name="item.icon" :size="22" />
                <span>{{ $t(item.label) }}</span>
                <Icon name="chevronRight" :size="18" />
              </RouterLink>
              <button class="mobile-nav__link nav-search" type="button" @click="openSearch">
                <Icon name="search" :size="22" /><span>{{ $t('Search') }}</span><Icon name="chevronRight" :size="18" />
              </button>
              <RouterLink v-if="auth.isAdmin" :to="{ name: 'piwigo-import' }" class="mobile-nav__link" @click="closeMenus">
                <Icon name="download" :size="22" /><span>{{ $t('Import from Piwigo') }}</span><Icon name="chevronRight" :size="18" />
              </RouterLink>
              <RouterLink v-if="auth.isAdmin" :to="{ name: 'face-people' }" class="mobile-nav__link" @click="closeMenus">
                <Icon name="image" :size="22" /><span>{{ $t('Face labels and references') }}</span><Icon name="chevronRight" :size="18" />
              </RouterLink>
            </nav>

            <button class="btn btn--danger btn--block" type="button" @click="signOut">
              <Icon name="logout" :size="18" /> {{ $t('Sign out') }}
            </button>
          </div>
        </div>
      </Transition>
    </Teleport>
    <SearchModal :open="searchOpen" @close="searchOpen = false" />
  </div>
</template>

<style scoped>
.user-dropdown__language { padding: 10px 14px; }
.nav-search { font-family: inherit; background: transparent; cursor: pointer; text-align: left; }
.shell {
  min-height: 100dvh;
  display: flex;
  flex-direction: column;
  position: relative;
  isolation: isolate;
}

.shell-bg {
  position: fixed;
  inset: 0;
  z-index: -1;
  overflow: hidden;
  pointer-events: none;
}

.bg-shape {
  position: absolute;
  opacity: 0.5;
}

.bg-shape--circle {
  width: 260px;
  height: 260px;
  border-radius: 50%;
  background: var(--pink);
  top: -120px;
  right: -80px;
  opacity: 0.16;
}

.bg-shape--triangle {
  width: 0;
  height: 0;
  border-left: 120px solid transparent;
  border-right: 120px solid transparent;
  border-bottom: 190px solid var(--blue);
  left: -100px;
  bottom: 8%;
  opacity: 0.1;
  transform: rotate(-12deg);
}

.bg-shape--zigzag {
  width: 220px;
  height: 28px;
  right: 4%;
  bottom: 12%;
  background: repeating-linear-gradient(
    135deg,
    var(--yellow) 0 12px,
    transparent 12px 24px
  );
  opacity: 0.5;
  border-radius: 4px;
  transform: rotate(-4deg);
}

.bg-dots {
  position: absolute;
  inset: 0;
  background-image: radial-gradient(rgba(27, 27, 31, 0.1) 1.4px, transparent 1.4px);
  background-size: 26px 26px;
  opacity: 0.6;
}

.topbar {
  position: sticky;
  top: 0;
  z-index: 40;
  background: rgba(255, 248, 231, 0.9);
  backdrop-filter: blur(10px);
  border-bottom: 3px solid var(--ink);
}

.topbar__inner {
  width: min(1440px, 100%);
  margin: 0 auto;
  display: flex;
  align-items: center;
  gap: 22px;
  padding: 12px clamp(16px, 3vw, 32px);
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  text-decoration: none;
  color: var(--ink);
  flex: none;
}

.brand__text {
  display: flex;
  flex-direction: column;
  line-height: 1;
}

.brand__text strong {
  font-family: var(--font-display);
  font-size: 1.2rem;
  letter-spacing: -0.03em;
}

.brand__text small {
  font-size: 0.62rem;
  text-transform: uppercase;
  letter-spacing: 0.22em;
  font-weight: 700;
  color: var(--ink-soft);
}

.topnav {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 1;
}

.topnav__link {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 8px 14px;
  border: 2.5px solid transparent;
  border-radius: 999px;
  color: var(--ink);
  text-decoration: none;
  font-weight: 700;
  font-size: 0.92rem;
  transition: transform 0.15s ease, background 0.15s ease, border-color 0.15s ease;
}

.topnav__link:hover {
  background: var(--paper);
  border-color: var(--ink);
  transform: translateY(-1px);
}

.topnav__link.is-active {
  background: var(--yellow);
  border-color: var(--ink);
  box-shadow: 3px 3px 0 var(--ink);
}

.topbar__right {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-left: auto;
}

.role-pill {
  font-size: 0.7rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.1em;
  padding: 5px 10px;
  border: 2px solid var(--ink);
  border-radius: 999px;
  background: var(--paper);
}

.role-pill--admin {
  background: var(--pink);
  color: #fff;
}

.role-pill--editor {
  background: var(--green);
}

.role-pill--viewer {
  background: var(--blue);
  color: #fff;
}

.user-menu {
  position: relative;
}

.user-chip {
  display: flex;
  align-items: center;
  gap: 8px;
  background: var(--paper);
  border: 2.5px solid var(--ink);
  border-radius: 999px;
  padding: 4px 10px 4px 4px;
  cursor: pointer;
  font-weight: 700;
  font-family: inherit;
  color: var(--ink);
  box-shadow: 3px 3px 0 var(--ink);
  transition: transform 0.15s ease, box-shadow 0.15s ease;
}

.user-chip:hover {
  transform: translate(-1px, -1px);
  box-shadow: 4px 4px 0 var(--ink);
}

.user-chip__name {
  max-width: 140px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 0.9rem;
}

.user-dropdown {
  position: absolute;
  right: 0;
  top: calc(100% + 10px);
  width: 240px;
  max-height: calc(100vh - 90px);
  max-height: calc(100dvh - 90px);
  background: var(--paper);
  border: 2.5px solid var(--ink);
  border-radius: 16px;
  box-shadow: 5px 5px 0 var(--ink);
  overflow-y: auto;
  z-index: 50;
}

.user-dropdown__meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 14px 16px;
  border-bottom: 2px dashed var(--ink);
  font-size: 0.85rem;
}

.user-dropdown__meta strong {
  font-size: 0.98rem;
}

.user-dropdown__meta span {
  color: var(--ink-soft);
}

.user-dropdown__album {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-top: 4px;
}

.user-dropdown__item {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 12px 16px;
  background: transparent;
  border: none;
  border-bottom: 2px solid transparent;
  color: var(--ink);
  text-decoration: none;
  font-family: inherit;
  font-weight: 600;
  font-size: 0.9rem;
  cursor: pointer;
  text-align: left;
}

.user-dropdown__item:hover {
  background: var(--cream);
}

.user-dropdown__item--danger {
  color: #b00020;
  border-top: 2px dashed var(--ink);
}

.user-chip .is-flipped {
  transform: rotate(180deg);
}

.icon-btn :deep(svg) {
  transition: transform 0.18s ease;
}

.shell-main {
  flex: 1;
  width: 100%;
}

.shell-footer {
  border-top: 3px solid var(--ink);
  background: var(--paper);
  margin-top: 48px;
}

.shell-footer__inner {
  width: min(1440px, 100%);
  margin: 0 auto;
  padding: 16px clamp(16px, 3vw, 32px);
  display: flex;
  justify-content: space-between;
  gap: 16px;
  font-size: 0.82rem;
  color: var(--ink-soft);
}

.shell-footer__roles {
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  font-size: 0.7rem;
}

.mobile-only {
  display: none;
}

.mobile-drawer {
  position: fixed;
  inset: 0;
  z-index: 90;
  background: rgba(27, 27, 31, 0.5);
  display: flex;
  justify-content: flex-end;
}

.mobile-drawer__panel {
  width: min(360px, 92vw);
  height: 100%;
  background: var(--cream);
  border-left: 3px solid var(--ink);
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 18px;
  overflow-y: auto;
}

.mobile-drawer__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.mobile-drawer__user {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px;
  background: var(--paper);
  border: 2.5px solid var(--ink);
  border-radius: 16px;
  box-shadow: 4px 4px 0 var(--ink);
}

.mobile-drawer__user div {
  display: flex;
  flex-direction: column;
  font-size: 0.86rem;
  gap: 2px;
}

.mobile-drawer__user span {
  color: var(--ink-soft);
}

.mobile-nav {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.mobile-nav__link {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  background: var(--paper);
  border: 2.5px solid var(--ink);
  border-radius: 14px;
  color: var(--ink);
  text-decoration: none;
  font-weight: 700;
  box-shadow: 3px 3px 0 var(--ink);
}

.mobile-nav__link span {
  flex: 1;
}

.mobile-nav__link.is-active {
  background: var(--yellow);
}

.pop-enter-active,
.pop-leave-active {
  transition: opacity 0.15s ease, transform 0.15s ease;
}

.pop-enter-from,
.pop-leave-to {
  opacity: 0;
  transform: translateY(-6px) scale(0.98);
}

.drawer-enter-active,
.drawer-leave-active {
  transition: opacity 0.2s ease;
}

.drawer-enter-active .mobile-drawer__panel,
.drawer-leave-active .mobile-drawer__panel {
  transition: transform 0.25s cubic-bezier(0.2, 0.8, 0.3, 1);
}

.drawer-enter-from,
.drawer-leave-to {
  opacity: 0;
}

.drawer-enter-from .mobile-drawer__panel,
.drawer-leave-to .mobile-drawer__panel {
  transform: translateX(100%);
}

@media (max-width: 900px) {
  .topnav,
  .role-pill {
    display: none;
  }

  .mobile-only {
    display: inline-flex;
  }

  .user-chip__name {
    display: none;
  }

  .user-chip {
    padding: 4px;
    border-radius: 50%;
  }

  .user-chip :deep(svg) {
    display: none;
  }
}

@media (max-width: 520px) {
  .brand__text small {
    display: none;
  }

  .topbar__inner {
    gap: 12px;
  }

  .shell-footer__inner {
    flex-direction: column;
    gap: 4px;
  }
}
</style>
