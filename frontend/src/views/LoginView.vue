<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { useToastStore } from '../stores/toast'
import { apiError } from '../api'
import BrandMark from '../components/BrandMark.vue'
import Icon from '../components/Icon.vue'
import LanguageSwitcher from '../components/LanguageSwitcher.vue'
import ThemeSwitcher from '../components/ThemeSwitcher.vue'
import { t } from '../i18n'

const auth = useAuthStore()
const toast = useToastStore()
const router = useRouter()
const route = useRoute()

const username = ref('')
const password = ref('')
const showPassword = ref(false)
const error = ref('')
const submitting = ref(false)

const expired = computed(() => route.query.expired === '1')

const demoAccounts = [
  { label: 'Administrator', username: 'admin', password: 'Admin123!', role: 'admin' },
  { label: 'Member', username: 'mia', password: 'Member123!', role: 'editor' },
  { label: 'Viewer', username: 'vic', password: 'Viewer123!', role: 'viewer' },
]

function fillDemo(account) {
  username.value = account.username
  password.value = account.password
  error.value = ''
}

function destination() {
  if (auth.isAdmin) return { name: 'albums' }
  if (auth.albumId) return { name: 'album', params: { id: auth.albumId } }
  return { name: 'account' }
}

async function submit() {
  error.value = ''
  if (!username.value.trim() || !password.value) {
    error.value = 'Enter your username and password.'
    return
  }
  submitting.value = true
  try {
    await auth.login(username.value.trim(), password.value)
    toast.success(t('Welcome back, {name}!', { name: auth.user.display_name.split(' ')[0] }))
    const redirect = route.query.redirect
    if (typeof redirect === 'string' && redirect.startsWith('/') && !redirect.startsWith('/login')) {
      router.replace(redirect)
    } else {
      router.replace(destination())
    }
  } catch (err) {
    error.value = apiError(err)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="login">
    <section class="login-art" aria-hidden="true">
      <div class="art-top">
        <div class="brand brand--light">
          <BrandMark :size="46" />
          <span class="brand__text"><strong>MeMenTos</strong><small>{{ $t('photo album') }}</small></span>
        </div>
        <span class="art-sticker">EST. 2026</span>
      </div>

      <div class="art-copy">
        <h1>{{ $t('Keep your') }}<br />{{ $t('memories') }}<br /><span>{{ $t('loud.') }}</span></h1>
        <p>{{ $t('Bold albums, playful categories and one tidy home for every photo you love.') }}</p>
      </div>

      <div class="art-collage">
        <div class="art-card art-card--one">
          <span class="art-card__circle"></span>
          <span class="art-card__bar"></span>
        </div>
        <div class="art-card art-card--two">
          <span class="art-card__zigzag"></span>
          <span class="art-card__dot"></span>
        </div>
        <div class="art-card art-card--three">
          <span class="art-card__triangle"></span>
        </div>
        <svg class="art-squiggle" viewBox="0 0 220 60" fill="none">
          <path
            d="M4 38c22-34 40 26 62-4s40 30 62-2 40 24 62-4"
            stroke="#ffd23f"
            stroke-width="7"
            stroke-linecap="round"
          />
        </svg>
        <span class="art-dots"></span>
      </div>

      <div class="art-footer">
        <span class="art-chip">{{ $t('Admins manage') }}</span>
        <span class="art-chip">{{ $t('Members create') }}</span>
        <span class="art-chip">{{ $t('Viewers browse') }}</span>
      </div>
    </section>

    <section class="login-panel">
      <div class="login-card">
        <div class="login-language"><LanguageSwitcher /><ThemeSwitcher compact /></div>
        <div class="login-card__mobile-brand">
          <BrandMark :size="42" />
          <span><strong>MeMenTos</strong><small>{{ $t('photo album') }}</small></span>
        </div>

        <span class="eyebrow eyebrow--pink">{{ $t('Sign in') }}</span>
        <h2>{{ $t('Welcome back') }}</h2>
        <p class="login-sub">{{ $t('Use the account your album administrator created for you.') }}</p>

        <div v-if="expired" class="alert alert--info" role="status">
          <Icon name="info" :size="18" />
          <span>{{ $t('Your session ended. Please sign in again.') }}</span>
        </div>

        <form class="login-form" @submit.prevent="submit">
          <div class="field">
            <label for="username">{{ $t('Username or e-mail') }}</label>
            <div class="input-wrap">
              <Icon name="user" :size="18" class="input-icon" />
              <input
                id="username"
                v-model="username"
                class="input input--icon"
                type="text"
                autocomplete="username"
                placeholder="you@example.com"
                required
              />
            </div>
          </div>

          <div class="field">
            <label for="password">{{ $t('Password') }}</label>
            <div class="input-wrap">
              <Icon name="lock" :size="18" class="input-icon" />
              <input
                id="password"
                v-model="password"
                class="input input--icon input--icon-end"
                :type="showPassword ? 'text' : 'password'"
                autocomplete="current-password"
                :placeholder="$t('Your password')"
                required
              />
              <button
                type="button"
                class="input-action"
                :aria-label="$t(showPassword ? 'Hide password' : 'Show password')"
                @click="showPassword = !showPassword"
              >
                <Icon name="eye" :size="18" />
              </button>
            </div>
          </div>

          <div v-if="error" class="alert alert--error" role="alert">
            <Icon name="warning" :size="18" />
            <span>{{ $t(error) }}</span>
          </div>

          <button class="btn btn--primary btn--lg btn--block" type="submit" :disabled="submitting">
            <span v-if="submitting" class="spinner spinner--small"></span>
            <Icon v-else name="arrowRight" :size="20" />
            {{ $t(submitting ? 'Signing in…' : 'Sign in') }}
          </button>
        </form>

        <details class="demo">
          <summary><Icon name="sparkle" :size="16" /> {{ $t('Try a demo account') }}</summary>
          <div class="demo__grid">
            <button
              v-for="account in demoAccounts"
              :key="account.username"
              type="button"
              class="demo__account"
              :class="`demo__account--${account.role}`"
              @click="fillDemo(account)"
            >
              <strong>{{ $t(account.label) }}</strong>
              <span>{{ account.username }} / {{ account.password }}</span>
            </button>
          </div>
          <p class="demo__note">{{ $t('Seeded for the first run. Remove these accounts before going live.') }}</p>
        </details>
      </div>
    </section>
  </div>
</template>

<style scoped>
.login-language { display: flex; flex-wrap: wrap; gap: 8px; justify-content: flex-end; margin-bottom: 14px; }
.login {
  min-height: 100dvh;
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr);
  background: var(--cream);
}

.login-art {
  position: relative;
  overflow: hidden;
  padding: clamp(24px, 4vw, 54px);
  background: var(--pink);
  border-right: 3px solid var(--ink);
  color: #fff;
  display: flex;
  flex-direction: column;
  gap: 28px;
}

.login-art::before {
  content: '';
  position: absolute;
  inset: 0;
  background-image: radial-gradient(rgba(27, 27, 31, 0.28) 1.6px, transparent 1.6px);
  background-size: 24px 24px;
  opacity: 0.5;
  pointer-events: none;
}

.login-art > * {
  position: relative;
  z-index: 1;
}

.art-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
}

.brand__text {
  display: flex;
  flex-direction: column;
  line-height: 1;
}

.brand__text strong {
  font-family: var(--font-display);
  font-size: 1.25rem;
  letter-spacing: -0.03em;
}

.brand__text small {
  font-size: 0.62rem;
  text-transform: uppercase;
  letter-spacing: 0.22em;
  font-weight: 700;
  opacity: 0.8;
}

.art-sticker {
  padding: 7px 13px;
  border: 2.5px solid var(--ink);
  border-radius: 999px;
  background: var(--yellow);
  color: var(--ink);
  font-size: 0.68rem;
  font-weight: 800;
  letter-spacing: 0.16em;
  transform: rotate(4deg);
  box-shadow: 3px 3px 0 var(--ink);
}

.art-copy h1 {
  margin: 0;
  font-size: clamp(2.6rem, 5.2vw, 4.6rem);
  line-height: 0.94;
  color: var(--ink);
  text-shadow: 3px 3px 0 rgba(255, 255, 255, 0.35);
}

.art-copy h1 span {
  display: inline-block;
  background: var(--yellow);
  color: var(--ink);
  padding: 0 14px 6px;
  border: 3px solid var(--ink);
  border-radius: 14px;
  transform: rotate(-2deg);
  box-shadow: 5px 5px 0 var(--ink);
  margin-top: 8px;
}

.art-copy p {
  max-width: 40ch;
  margin: 20px 0 0;
  color: #fff;
  font-weight: 500;
  font-size: clamp(0.95rem, 1.3vw, 1.1rem);
}

.art-collage {
  position: relative;
  flex: 1;
  min-height: 220px;
  margin-top: 8px;
}

.art-card {
  position: absolute;
  border: 3px solid var(--ink);
  border-radius: 18px;
  background: var(--paper);
  box-shadow: 7px 7px 0 var(--ink);
}

.art-card--one {
  width: 42%;
  aspect-ratio: 4 / 3;
  top: 6%;
  left: 4%;
  transform: rotate(-5deg);
  background: var(--yellow);
  display: grid;
  place-items: center;
}

.art-card__circle {
  width: 62%;
  aspect-ratio: 1;
  border-radius: 50%;
  background: var(--pink);
  border: 3px solid var(--ink);
}

.art-card__bar {
  position: absolute;
  width: 60%;
  height: 16px;
  background: var(--blue);
  border: 3px solid var(--ink);
  border-radius: 999px;
  bottom: 12%;
  transform: rotate(-4deg);
}

.art-card--two {
  width: 38%;
  aspect-ratio: 1;
  top: 22%;
  right: 2%;
  transform: rotate(6deg);
  background: var(--green);
  display: grid;
  place-items: center;
}

.art-card__zigzag {
  width: 60%;
  height: 22px;
  background: repeating-linear-gradient(135deg, var(--ink) 0 7px, transparent 7px 14px);
}

.art-card__dot {
  position: absolute;
  width: 22%;
  aspect-ratio: 1;
  border-radius: 50%;
  background: var(--purple);
  border: 3px solid var(--ink);
  right: 12%;
  bottom: 12%;
}

.art-card--three {
  width: 30%;
  aspect-ratio: 1;
  bottom: 4%;
  left: 26%;
  transform: rotate(-2deg);
  background: var(--blue);
  display: grid;
  place-items: center;
}

.art-card__triangle {
  width: 0;
  height: 0;
  border-left: 32px solid transparent;
  border-right: 32px solid transparent;
  border-bottom: 54px solid var(--yellow);
  filter: drop-shadow(0 0 0 var(--ink));
}

.art-squiggle {
  position: absolute;
  width: 42%;
  bottom: 8%;
  right: 4%;
  transform: rotate(-6deg);
}

.art-dots {
  position: absolute;
  width: 90px;
  height: 90px;
  top: 0;
  right: 38%;
  background-image: radial-gradient(var(--ink) 2px, transparent 2px);
  background-size: 14px 14px;
  opacity: 0.55;
  transform: rotate(8deg);
}

.art-footer {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.art-chip {
  padding: 6px 12px;
  border: 2px solid var(--ink);
  border-radius: 999px;
  background: rgba(255, 253, 247, 0.2);
  color: #fff;
  font-size: 0.75rem;
  font-weight: 700;
}

.login-panel {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: clamp(24px, 5vw, 56px);
  background-image: radial-gradient(rgba(27, 27, 31, 0.08) 1.3px, transparent 1.3px);
  background-size: 22px 22px;
}

.login-card {
  width: min(440px, 100%);
  background: var(--paper);
  border: 3px solid var(--ink);
  border-radius: 24px;
  box-shadow: 9px 9px 0 var(--ink);
  padding: clamp(22px, 4vw, 34px);
}

.login-card__mobile-brand {
  display: none;
  align-items: center;
  gap: 10px;
  margin-bottom: 18px;
}

.login-card__mobile-brand span {
  display: flex;
  flex-direction: column;
  line-height: 1;
}

.login-card__mobile-brand strong {
  font-family: var(--font-display);
  font-size: 1.2rem;
}

.login-card__mobile-brand small {
  font-size: 0.62rem;
  text-transform: uppercase;
  letter-spacing: 0.2em;
  color: var(--ink-soft);
  font-weight: 700;
}

.login-card h2 {
  margin: 0;
  font-size: clamp(1.7rem, 3vw, 2.1rem);
}

.login-sub {
  margin: 8px 0 20px;
  color: var(--ink-soft);
  font-size: 0.92rem;
}

.login-form {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.input-wrap {
  position: relative;
}

.input-icon {
  position: absolute;
  left: 13px;
  top: 50%;
  transform: translateY(-50%);
  color: var(--ink-soft);
  pointer-events: none;
}

.input--icon {
  padding-left: 40px;
}

.input--icon-end {
  padding-right: 44px;
}

.input-action {
  position: absolute;
  right: 8px;
  top: 50%;
  transform: translateY(-50%);
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border: none;
  background: transparent;
  border-radius: 8px;
  color: var(--ink-soft);
  cursor: pointer;
}

.input-action:hover {
  background: var(--cream);
  color: var(--ink);
}

.alert {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 10px 12px;
  border: 2px solid var(--ink);
  border-radius: 12px;
  font-size: 0.86rem;
  font-weight: 600;
}

.alert--error {
  background: var(--pink-soft);
  color: #8f1128;
}

.alert--info {
  background: var(--blue-soft);
  color: #173a91;
}

.spinner--small {
  width: 18px;
  height: 18px;
  border-width: 2.5px;
  border-top-color: #fff;
  border-color: rgba(255, 255, 255, 0.35);
  border-top-color: #fff;
}

.demo {
  margin-top: 22px;
  border-top: 2px dashed var(--ink);
  padding-top: 14px;
}

.demo summary {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  font-weight: 700;
  font-size: 0.85rem;
  list-style: none;
  color: var(--ink-soft);
}

.demo summary::-webkit-details-marker {
  display: none;
}

.demo summary:hover {
  color: var(--ink);
}

.demo__grid {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 12px;
}

.demo__account {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 9px 12px;
  border: 2px solid var(--ink);
  border-radius: 10px;
  background: var(--cream);
  cursor: pointer;
  font-family: inherit;
  color: var(--ink);
  text-align: left;
  transition: transform 0.12s ease, background 0.12s ease;
}

.demo__account:hover {
  transform: translateX(2px);
  background: var(--yellow-soft);
}

.demo__account strong {
  font-size: 0.82rem;
}

.demo__account span {
  font-size: 0.74rem;
  color: var(--ink-soft);
  font-family: ui-monospace, 'Cascadia Code', monospace;
}

.demo__account--admin {
  border-left: 6px solid var(--pink);
}

.demo__account--editor {
  border-left: 6px solid var(--green);
}

.demo__account--viewer {
  border-left: 6px solid var(--blue);
}

.demo__note {
  margin: 10px 0 0;
  font-size: 0.72rem;
  color: var(--ink-soft);
}

@media (max-width: 980px) {
  .login {
    grid-template-columns: 1fr;
  }

  .login-art {
    min-height: 260px;
    border-right: none;
    border-bottom: 3px solid var(--ink);
    padding: 24px;
    gap: 12px;
  }

  .art-copy h1 {
    font-size: clamp(2rem, 8vw, 3rem);
  }

  .art-copy p,
  .art-collage,
  .art-footer {
    display: none;
  }

  .login-panel {
    padding: 26px 16px 48px;
  }

  .login-card {
    box-shadow: 6px 6px 0 var(--ink);
  }
}

@media (max-width: 520px) {
  .login-art {
    min-height: 150px;
    padding: 18px;
  }

  .art-sticker {
    display: none;
  }

  .art-copy h1 {
    font-size: 2rem;
  }

  .art-copy h1 span {
    padding: 0 8px 3px;
    border-width: 2.5px;
    box-shadow: 3px 3px 0 var(--ink);
  }

  .login-card__mobile-brand {
    display: flex;
  }

  .login-card {
    border-radius: 20px;
  }
}
</style>
