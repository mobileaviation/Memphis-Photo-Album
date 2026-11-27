<script setup>
import { ref, watch } from 'vue'
import api, { apiError } from '../api'
import { t } from '../i18n'
import { useAuthStore } from '../stores/auth'
import BaseModal from './BaseModal.vue'
import Icon from './Icon.vue'

const props = defineProps({
  open: { type: Boolean, default: false },
})
const emit = defineEmits(['close'])

const auth = useAuthStore()
const email = ref('')
const includeLinks = ref(true)
const plainText = ref(false)
const customOnly = ref(false)
const customText = ref('')
const sending = ref(false)
const result = ref(null)
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

watch(
  () => props.open,
  (open) => {
    if (!open) return
    email.value = auth.user?.email || ''
    includeLinks.value = true
    plainText.value = false
    customOnly.value = false
    customText.value = ''
    result.value = null
  },
)

async function send() {
  if (sending.value) return
  result.value = null
  const address = email.value.trim()
  if (!EMAIL_RE.test(address)) {
    result.value = { ok: false, message: t('Please enter a valid e-mail address.') }
    return
  }
  if (customOnly.value && !customText.value.trim()) {
    result.value = { ok: false, message: t('Please enter custom message text.') }
    return
  }
  sending.value = true
  try {
    const { data } = await api.post('/users/test-email', {
      email: address,
      include_links: includeLinks.value,
      plain_text: plainText.value,
      custom_text: customOnly.value ? customText.value : null,
    })
    result.value = data.mail_sent
      ? {
          ok: true,
          message: t(
            "Test e-mail sent to {email}. If it does not arrive, check the spam folder and your mail provider's logs.",
            { email: address },
          ),
        }
      : { ok: false, message: data.detail }
  } catch (error) {
    result.value = { ok: false, message: apiError(error) }
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <BaseModal
    :open="open"
    title="Send test e-mail"
    subtitle="Check that invitations can be delivered before adding people."
    size="sm"
    :close-on-backdrop="!sending"
    @close="!sending && emit('close')"
  >
    <form id="test-mail-form" class="stack" @submit.prevent="send">
      <p class="test-note">
        <Icon name="info" :size="16" />
        <span>{{ $t('The test uses the same SMTP settings and public app URL as invitations. It does not create an account.') }}</span>
      </p>

      <div class="field">
        <label for="test-mail-email">{{ $t('E-mail') }}</label>
        <input
          id="test-mail-email"
          v-model="email"
          class="input"
          type="email"
          maxlength="255"
          placeholder="you@example.com"
          autocomplete="email"
          :disabled="sending"
          required
        />
      </div>

      <label class="checkbox">
        <input v-model="customOnly" type="checkbox" :disabled="sending" />
        {{ $t('Custom text only') }}
      </label>
      <div v-if="customOnly" class="field">
        <label for="test-mail-text">{{ $t('Custom message') }}</label>
        <textarea id="test-mail-text" v-model="customText" class="input" rows="5" maxlength="10000" :disabled="sending" required />
        <span class="field__hint">{{ $t('Sends only your text as plain text, without the template, app link or server details.') }}</span>
      </div>

      <label v-if="!customOnly" class="checkbox">
        <input v-model="includeLinks" type="checkbox" :disabled="sending" />
        {{ $t('Include application link') }}
      </label>
      <label v-if="!customOnly" class="checkbox">
        <input v-model="plainText" type="checkbox" :disabled="sending" />
        {{ $t('Plain text only (no HTML)') }}
      </label>

      <p
        v-if="result"
        class="test-result"
        :class="result.ok ? 'test-result--ok' : 'test-result--error'"
        :role="result.ok ? 'status' : 'alert'"
      >{{ result.message }}</p>
    </form>

    <template #footer>
      <button class="btn btn--ghost" type="button" :disabled="sending" @click="emit('close')">
        {{ $t('Close') }}
      </button>
      <button class="btn btn--primary" type="submit" form="test-mail-form" :disabled="sending">
        <span v-if="sending" class="spinner spinner--small"></span>
        <Icon v-else name="mail" :size="18" />
        {{ $t(sending ? 'Sending test e-mail…' : 'Send test e-mail') }}
      </button>
    </template>
  </BaseModal>
</template>

<style scoped>
.test-note {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0;
  padding: 9px 12px;
  background: var(--yellow-soft);
  border: 2px dashed var(--ink);
  border-radius: 10px;
  font-size: 0.8rem;
  line-height: 1.5;
  color: var(--ink-soft);
}

.test-note svg {
  flex: none;
  margin-top: 1px;
}

.test-result {
  margin: 0;
  padding: 10px 12px;
  border: 2px solid var(--ink);
  border-radius: 10px;
  font-size: 0.84rem;
  line-height: 1.5;
}

.test-result--ok {
  background: var(--green-soft);
}

.test-result--error {
  background: var(--pink-soft);
}

.spinner--small {
  width: 16px;
  height: 16px;
  border-width: 2px;
  border-color: rgba(255, 255, 255, 0.4);
  border-top-color: #fff;
}
</style>
