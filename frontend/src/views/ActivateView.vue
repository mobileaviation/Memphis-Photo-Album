<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import api, { apiError } from '../api'
import BrandMark from '../components/BrandMark.vue'
import LanguageSwitcher from '../components/LanguageSwitcher.vue'
import ThemeSwitcher from '../components/ThemeSwitcher.vue'
import InstallAppCard from '../components/InstallAppCard.vue'

const route = useRoute()
const token = new URLSearchParams(route.hash.slice(1)).get('token') || ''
const account = ref(null)
const loading = ref(true)
const submitting = ref(false)
const complete = ref(false)
const error = ref('')
const password = ref('')
const confirm = ref('')

onMounted(async () => {
  try {
    if (!token) {
      error.value = 'This activation link is invalid or has already been used.'
      return
    }
    const { data } = await api.post('/auth/activation-info', { token })
    account.value = data
  } catch (err) {
    error.value = apiError(err)
  } finally {
    loading.value = false
  }
})

async function activate() {
  error.value = ''
  if (password.value !== confirm.value) {
    error.value = 'The new passwords do not match.'
    return
  }
  submitting.value = true
  try {
    await api.post('/auth/activate', { token, password: password.value })
    password.value = ''
    confirm.value = ''
    complete.value = true
    // Keep the one-use secret out of the address bar after activation.
    window.history.replaceState(window.history.state, '', window.location.pathname)
  } catch (err) {
    error.value = apiError(err)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <main class="activation-page">
    <section class="panel panel--lg activation-card">
      <div class="row row--between row--wrap">
        <BrandMark :size="52" />
        <div class="row row--wrap"><LanguageSwitcher /><ThemeSwitcher compact /></div>
      </div>

      <template v-if="complete">
        <span class="eyebrow eyebrow--green">{{ $t('Welcome to MeMenTos') }}</span>
        <h1>{{ $t('Your account is activated!') }}</h1>
        <p>{{ $t('Your password is saved. Sign in to start enjoying your album.') }}</p>
        <InstallAppCard />
        <RouterLink class="btn btn--primary btn--lg btn--block" :to="{ name: 'login' }">{{ $t('Sign in') }}</RouterLink>
      </template>

      <template v-else>
        <h1>{{ $t('Activate account') }}</h1>
        <p>{{ $t('Choose a password to activate your MeMenTos account. Invitation links are valid for 5 days.') }}</p>
        <p v-if="loading" role="status">{{ $t('Checking invitation...') }}</p>
        <p v-if="account"><strong>{{ account.display_name }}</strong> (@{{ account.username }})</p>
        <div v-if="error" class="alert alert--error" role="alert">{{ $t(error) }}</div>
        <form v-if="account" class="stack" @submit.prevent="activate">
          <div class="field">
            <label for="activation-password">{{ $t('New password') }}</label>
            <input id="activation-password" v-model="password" class="input" type="password" autocomplete="new-password" minlength="8" maxlength="200" required :placeholder="$t('At least 8 characters')" />
          </div>
          <div class="field">
            <label for="activation-confirm">{{ $t('Confirm new password') }}</label>
            <input id="activation-confirm" v-model="confirm" class="input" type="password" autocomplete="new-password" minlength="8" maxlength="200" required />
          </div>
          <button class="btn btn--primary btn--lg" type="submit" :disabled="submitting">{{ $t(submitting ? 'Activating...' : 'Activate account') }}</button>
        </form>
        <p v-if="!loading && !account">{{ $t('Ask your administrator to resend the invitation for a new 5-day link.') }}</p>
        <RouterLink :to="{ name: 'login' }">{{ $t('Sign in') }}</RouterLink>
      </template>
    </section>
  </main>
</template>

<style scoped>
.activation-page { min-height: 100dvh; display: grid; place-items: center; padding: 32px 18px 100px; }
.activation-card { width: min(600px, 100%); padding: clamp(20px, 4vw, 36px); display: flex; flex-direction: column; gap: 18px; }
h1, p { margin: 0; }
h1 { font-size: clamp(1.6rem, 5vw, 2.3rem); }
.eyebrow { align-self: flex-start; margin-bottom: 0; }
</style>
