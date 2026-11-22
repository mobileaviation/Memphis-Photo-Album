<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import api, { apiError } from '../api'
import { formatDate, initials } from '../lib/format'
import { useAuthStore } from '../stores/auth'
import { useToastStore } from '../stores/toast'
import AppShell from '../components/AppShell.vue'
import Icon from '../components/Icon.vue'

const auth = useAuthStore()
const toast = useToastStore()

const profile = reactive({ displayName: '', email: '' })
const passwords = reactive({ current: '', next: '', confirm: '' })
const savingProfile = ref(false)
const savingPassword = ref(false)
const loading = ref(true)

const roleLabel = computed(
  () =>
    ({ admin: 'Administrator', editor: 'Member', viewer: 'Viewer' })[auth.user?.role] ||
    'Guest',
)
const roleBlurb = computed(
  () =>
    ({
      admin: 'You can manage every album, person and photo in the studio.',
      editor: 'You can create categories, upload photos and organize your album.',
      viewer: 'You can browse your album and enjoy the photos.',
    })[auth.user?.role] || '',
)
const homeLink = computed(() => {
  if (auth.isAdmin) return { name: 'albums' }
  if (auth.albumId) return { name: 'album', params: { id: auth.albumId } }
  return { name: 'albums' }
})

function fillProfile() {
  profile.displayName = auth.user?.display_name || ''
  profile.email = auth.user?.email || ''
}

async function saveProfile() {
  if (!profile.displayName.trim()) {
    toast.error('Please enter a display name.')
    return
  }
  savingProfile.value = true
  try {
    const { data } = await api.patch('/auth/profile', {
      display_name: profile.displayName.trim(),
      email: profile.email.trim() || null,
    })
    auth.setUser(data)
    fillProfile()
    toast.success('Profile updated.')
  } catch (error) {
    toast.error(apiError(error))
  } finally {
    savingProfile.value = false
  }
}

async function changePassword() {
  if (!passwords.current || !passwords.next) {
    toast.error('Fill in your current and new password.')
    return
  }
  if (passwords.next.length < 8) {
    toast.error('Your new password needs at least 8 characters.')
    return
  }
  if (passwords.next !== passwords.confirm) {
    toast.error('The new passwords do not match.')
    return
  }
  savingPassword.value = true
  try {
    await api.post('/auth/change-password', {
      current_password: passwords.current,
      new_password: passwords.next,
    })
    passwords.current = ''
    passwords.next = ''
    passwords.confirm = ''
    toast.success('Password changed.')
  } catch (error) {
    toast.error(apiError(error))
  } finally {
    savingPassword.value = false
  }
}

async function refresh() {
  loading.value = true
  try {
    await auth.fetchMe()
    fillProfile()
  } catch (error) {
    toast.error(apiError(error))
  } finally {
    loading.value = false
  }
}

onMounted(refresh)
</script>

<template>
  <AppShell>
    <div class="page page--narrow">
      <header class="page-head">
        <div class="page-head__text">
          <span class="eyebrow">{{ $t('Account') }}</span>
          <h1 class="page-title">{{ $t('Your corner of the studio') }}</h1>
          <p class="page-sub">{{ $t('Update your details, change your password or jump back to your album.') }}</p>
        </div>
        <RouterLink :to="homeLink" class="btn btn--yellow">
          <Icon name="arrowRight" :size="18" />
          {{ $t(auth.isAdmin ? 'All albums' : 'My album') }}
        </RouterLink>
      </header>

      <div class="account-grid">
        <aside class="account-card panel panel--lg">
          <div class="account-card__top">
            <span class="avatar avatar--xl" :class="`avatar--${auth.user?.role}`">
              {{ initials(auth.user?.display_name) }}
            </span>
            <span class="badge" :class="`badge--${auth.user?.role}`">{{ $t(roleLabel) }}</span>
          </div>
          <h2>{{ auth.user?.display_name }}</h2>
          <p class="account-handle">@{{ auth.user?.username }}</p>
          <p class="account-blurb">{{ $t(roleBlurb) }}</p>

          <dl class="account-facts">
            <div>
              <dt>{{ $t('Album') }}</dt>
              <dd>
                <RouterLink v-if="auth.user?.album_id" :to="{ name: 'album', params: { id: auth.user.album_id } }">
                  {{ auth.user.album_name }}
                </RouterLink>
                <span v-else>{{ $t(auth.isAdmin ? 'All albums' : 'Not assigned') }}</span>
              </dd>
            </div>
            <div>
              <dt>{{ $t('E-mail') }}</dt>
              <dd>{{ auth.user?.email || $t('Not set') }}</dd>
            </div>
            <div>
              <dt>{{ $t('Member since') }}</dt>
              <dd>{{ formatDate(auth.user?.created_at) || '—' }}</dd>
            </div>
            <div>
              <dt>{{ $t('Last sign-in') }}</dt>
              <dd>{{ formatDate(auth.user?.last_login_at, true) || '—' }}</dd>
            </div>
          </dl>

          <button class="btn btn--danger btn--block" type="button" @click="auth.logout(); $router.push({ name: 'login' })">
            <Icon name="logout" :size="18" /> {{ $t('Sign out') }}
          </button>
        </aside>

        <div class="account-forms">
          <section class="panel account-form">
            <div class="account-form__head">
              <span class="account-form__icon account-form__icon--pink"><Icon name="user" :size="20" /></span>
              <div>
                <h2>{{ $t('Profile details') }}</h2>
                <p>{{ $t('How your name appears to the rest of the studio.') }}</p>
              </div>
            </div>
            <form class="stack" @submit.prevent="saveProfile">
              <div class="field">
                <label for="profile-name">{{ $t('Display name') }}</label>
                <input id="profile-name" v-model="profile.displayName" class="input" maxlength="120" required />
              </div>
              <div class="field">
                <label for="profile-email">{{ $t('E-mail') }}</label>
                <input id="profile-email" v-model="profile.email" class="input" type="email" maxlength="255" placeholder="you@example.com" />
              </div>
              <div class="form-actions">
                <button class="btn btn--primary" type="submit" :disabled="savingProfile">
                  <span v-if="savingProfile" class="spinner spinner--small"></span>
                  <Icon v-else name="check" :size="18" />
                  {{ $t('Save profile') }}
                </button>
              </div>
            </form>
          </section>

          <section class="panel account-form">
            <div class="account-form__head">
              <span class="account-form__icon account-form__icon--blue"><Icon name="lock" :size="20" /></span>
              <div>
                <h2>{{ $t('Password') }}</h2>
                <p>{{ $t('Use at least 8 characters. You stay signed in after changing it.') }}</p>
              </div>
            </div>
            <form class="stack" @submit.prevent="changePassword">
              <div class="field">
                <label for="current-password">{{ $t('Current password') }}</label>
                <input id="current-password" v-model="passwords.current" class="input" type="password" autocomplete="current-password" required />
              </div>
              <div class="form-grid">
                <div class="field">
                  <label for="new-password">{{ $t('New password') }}</label>
                  <input id="new-password" v-model="passwords.next" class="input" type="password" minlength="8" autocomplete="new-password" required />
                </div>
                <div class="field">
                  <label for="confirm-password">{{ $t('Confirm new password') }}</label>
                  <input id="confirm-password" v-model="passwords.confirm" class="input" type="password" minlength="8" autocomplete="new-password" required />
                </div>
              </div>
              <div class="form-actions">
                <button class="btn btn--blue" type="submit" :disabled="savingPassword">
                  <span v-if="savingPassword" class="spinner spinner--small"></span>
                  <Icon v-else name="shield" :size="18" />
                  {{ $t('Change password') }}
                </button>
              </div>
            </form>
          </section>

          <section v-if="auth.isAdmin" class="account-links">
            <RouterLink :to="{ name: 'albums' }" class="account-link panel">
              <span class="account-link__icon account-link__icon--yellow"><Icon name="albums" :size="20" /></span>
              <div><strong>{{ $t('Albums') }}</strong><span>{{ $t('Create and manage albums') }}</span></div>
              <Icon name="chevronRight" :size="18" />
            </RouterLink>
            <RouterLink :to="{ name: 'users' }" class="account-link panel">
              <span class="account-link__icon account-link__icon--green"><Icon name="users" :size="20" /></span>
              <div><strong>{{ $t('People') }}</strong><span>{{ $t('Accounts and access') }}</span></div>
              <Icon name="chevronRight" :size="18" />
            </RouterLink>
          </section>
        </div>
      </div>
    </div>
  </AppShell>
</template>

<style scoped>
.account-grid {
  display: grid;
  grid-template-columns: minmax(0, 300px) minmax(0, 1fr);
  gap: 22px;
  align-items: start;
}

.account-card {
  padding: 22px;
  position: sticky;
  top: 90px;
}

.account-card__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}

.avatar--xl {
  width: 64px;
  height: 64px;
  font-size: 1.25rem;
  border-width: 3px;
  box-shadow: 3px 3px 0 var(--ink);
}

.account-card h2 {
  margin: 0;
  font-size: 1.4rem;
}

.account-handle {
  margin: 2px 0 0;
  color: var(--ink-soft);
  font-size: 0.85rem;
  font-weight: 600;
}

.account-blurb {
  margin: 10px 0 16px;
  font-size: 0.86rem;
  color: var(--ink-soft);
  line-height: 1.5;
}

.account-facts {
  display: flex;
  flex-direction: column;
  gap: 9px;
  margin: 0 0 18px;
  padding: 14px 0;
  border-top: 2px dashed var(--ink);
  border-bottom: 2px dashed var(--ink);
}

.account-facts > div {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  font-size: 0.82rem;
}

.account-facts dt {
  font-size: 0.64rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--ink-soft);
}

.account-facts dd {
  margin: 0;
  font-weight: 600;
  text-align: right;
  overflow-wrap: anywhere;
}

.account-facts a {
  color: var(--blue);
}

.account-forms {
  display: flex;
  flex-direction: column;
  gap: 18px;
  min-width: 0;
}

.account-form {
  padding: 20px 22px 22px;
}

.account-form__head {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 16px;
}

.account-form__head h2 {
  margin: 0;
  font-size: 1.2rem;
}

.account-form__head p {
  margin: 3px 0 0;
  color: var(--ink-soft);
  font-size: 0.82rem;
}

.account-form__icon {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  border: 2.5px solid var(--ink);
  border-radius: 12px;
  flex: none;
  box-shadow: 2px 2px 0 var(--ink);
}

.account-form__icon--pink {
  background: var(--pink);
  color: #fff;
}

.account-form__icon--blue {
  background: var(--blue);
  color: #fff;
}

.account-links {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 12px;
}

.account-link {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px;
  text-decoration: none;
  color: var(--ink);
  transition: transform 0.15s ease, box-shadow 0.15s ease;
}

.account-link:hover {
  transform: translate(-1px, -1px);
  box-shadow: 5px 5px 0 var(--ink);
}

.account-link__icon {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border: 2.5px solid var(--ink);
  border-radius: 11px;
  flex: none;
}

.account-link__icon--yellow {
  background: var(--yellow);
}

.account-link__icon--green {
  background: var(--green);
}

.account-link div {
  display: flex;
  flex-direction: column;
  line-height: 1.25;
  flex: 1;
  min-width: 0;
}

.account-link strong {
  font-size: 0.92rem;
}

.account-link span {
  font-size: 0.74rem;
  color: var(--ink-soft);
}

.spinner--small {
  width: 16px;
  height: 16px;
  border-width: 2px;
  border-color: rgba(255, 255, 255, 0.4);
  border-top-color: #fff;
}

@media (max-width: 900px) {
  .account-grid {
    grid-template-columns: 1fr;
  }

  .account-card {
    position: static;
  }
}
</style>
