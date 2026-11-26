<script setup>
import { computed, reactive, ref, watch } from 'vue'
import api, { apiError } from '../api'
import { useAuthStore } from '../stores/auth'
import { useToastStore } from '../stores/toast'
import BaseModal from './BaseModal.vue'
import Icon from './Icon.vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  user: { type: Object, default: null },
  albums: { type: Array, default: () => [] },
})
const emit = defineEmits(['close', 'saved'])

const auth = useAuthStore()
const toast = useToastStore()
const saving = ref(false)

const form = reactive({
  username: '',
  displayName: '',
  email: '',
  password: '',
  role: 'editor',
  albumId: '',
  isActive: true,
})

const isEdit = computed(() => Boolean(props.user))
const isSelf = computed(() => props.user?.id === auth.user?.id)
const needsAlbum = computed(() => form.role !== 'admin')

const roleHelp = computed(
  () =>
    ({
      admin: 'Runs the whole studio: albums, people and every photo.',
      editor: 'Creates categories, uploads photos and organizes their album.',
      viewer: 'Browses categories and views photos in their album.',
    })[form.role],
)

watch(
  () => props.open,
  (open) => {
    if (!open) return
    if (props.user) {
      form.username = props.user.username
      form.displayName = props.user.display_name
      form.email = props.user.email || ''
      form.password = ''
      form.role = props.user.role
      form.albumId = props.user.album_id ? String(props.user.album_id) : ''
      form.isActive = props.user.is_active
    } else {
      form.username = ''
      form.displayName = ''
      form.email = ''
      form.password = ''
      form.role = 'editor'
      form.albumId = props.albums[0] ? String(props.albums[0].id) : ''
      form.isActive = true
    }
  },
)

async function save() {
  if (!form.displayName.trim()) {
    toast.error('Please enter a display name.')
    return
  }
  if ((!isEdit.value || props.user?.invitation_pending || form.email.trim()) && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(form.email.trim())) {
    toast.error('Please enter a valid e-mail address.')
    return
  }
  if (!isEdit.value) {
    if (!/^[A-Za-z0-9_.-]{3,64}$/.test(form.username.trim())) {
      toast.error('Usernames need 3–64 characters: letters, numbers, dot, dash or underscore.')
      return
    }
  } else if (form.password && form.password.length < 8) {
    toast.error('The new password must be at least 8 characters.')
    return
  }
  if (needsAlbum.value && !form.albumId) {
    toast.error('Members and viewers must be assigned to an album.')
    return
  }

  saving.value = true
  try {
    const payload = {
      display_name: form.displayName.trim(),
      email: form.email.trim() || null,
      role: form.role,
      album_id: form.role === 'admin' ? null : Number(form.albumId),
    }

    if (isEdit.value) {
      if (!props.user.invitation_pending) {
        payload.is_active = form.isActive
        if (form.password) payload.password = form.password
      }
      await api.patch(`/users/${props.user.id}`, payload)
      toast.success('Account updated.')
    } else {
      const { data } = await api.post('/users', {
        ...payload,
        username: form.username.trim(),
      })
      if (data.mail_sent) toast.success('Account created. Invitation e-mail sent; the link is valid for 5 days.')
      else {
        toast.info('Account created, but the invitation was not sent. Correct the mail settings, then resend the invitation.')
        toast.error(data.detail)
      }
    }
    emit('saved')
    emit('close')
  } catch (error) {
    toast.error(apiError(error))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <BaseModal
    :open="open"
    :title="isEdit ? 'Edit account' : 'Add a person'"
    :subtitle="isEdit ? `@${user?.username}` : 'Invite someone to activate their account and choose a password.'"
    @close="emit('close')"
  >
    <form class="stack" @submit.prevent="save">
      <div class="form-grid">
        <div class="field">
          <label for="user-username">{{ $t('Username') }}</label>
          <input
            id="user-username"
            v-model="form.username"
            class="input"
            :disabled="isEdit"
            maxlength="64"
            placeholder="alex"
            required
          />
          <span v-if="isEdit" class="field__hint">{{ $t('Usernames cannot be changed.') }}</span>
        </div>

        <div class="field">
          <label for="user-display">{{ $t('Display name') }}</label>
          <input
            id="user-display"
            v-model="form.displayName"
            class="input"
            maxlength="120"
            placeholder="Alex Morgan"
            required
          />
        </div>

        <div class="field span-2">
          <label for="user-email">{{ $t('E-mail') }} <span v-if="isEdit && !user?.invitation_pending" class="optional">{{ $t('(optional)') }}</span></label>
          <input
            id="user-email"
            v-model="form.email"
            class="input"
            type="email"
            maxlength="255"
            placeholder="alex@example.com"
            :required="!isEdit || user?.invitation_pending"
          />
        </div>

        <div class="field">
          <label for="user-role">{{ $t('Role') }}</label>
          <select id="user-role" v-model="form.role" class="select" :disabled="isSelf">
            <option value="admin">{{ $t('Administrator') }}</option>
            <option value="editor">{{ $t('Member') }}</option>
            <option value="viewer">{{ $t('Viewer') }}</option>
          </select>
        </div>

        <div class="field">
          <label for="user-album">{{ $t('Album') }}</label>
          <select
            id="user-album"
            v-model="form.albumId"
            class="select"
            :disabled="!needsAlbum || isSelf && form.role !== 'admin'"
          >
            <option value="">{{ $t('Choose an album…') }}</option>
            <option v-for="album in albums" :key="album.id" :value="String(album.id)">
              {{ album.name }}
            </option>
          </select>
        </div>

        <div class="field span-2 role-help">
          <Icon name="info" :size="16" />
          <span>{{ $t(roleHelp) }}</span>
        </div>

        <div v-if="isEdit && !user?.invitation_pending" class="field span-2">
          <label for="user-password">
            {{ $t(isEdit ? 'New password' : 'Password') }}
            <span v-if="isEdit" class="optional">{{ $t('(leave blank to keep current)') }}</span>
          </label>
          <input
            id="user-password"
            v-model="form.password"
            class="input"
            type="password"
            minlength="8"
            maxlength="200"
            :placeholder="isEdit ? '••••••••' : $t('At least 8 characters')"
            :required="!isEdit"
            autocomplete="new-password"
          />
        </div>
      </div>

      <p v-if="!isEdit || user?.invitation_pending" class="alert alert--info">
        {{ $t('The user receives an e-mail to activate the account and choose a password. The link is valid for 5 days.') }}
      </p>

      <label v-else class="checkbox">
        <input v-model="form.isActive" type="checkbox" :disabled="isSelf" />
        {{ $t('Account is active and can sign in') }}
      </label>

      <p v-if="isSelf" class="field__hint">
        {{ $t('You cannot change your own role or disable your own account.') }}
      </p>
    </form>

    <template #footer>
      <button class="btn btn--ghost" type="button" :disabled="saving" @click="emit('close')">{{ $t('Cancel') }}</button>
      <button class="btn btn--primary" type="button" :disabled="saving" @click="save">
        <span v-if="saving" class="spinner spinner--small"></span>
        <Icon v-else name="check" :size="18" />
        {{ $t(isEdit ? 'Save changes' : 'Send invitation') }}
      </button>
    </template>
  </BaseModal>
</template>

<style scoped>
.optional {
  font-weight: 500;
  text-transform: none;
  letter-spacing: 0;
  color: var(--ink-soft);
}

.role-help {
  flex-direction: row;
  align-items: center;
  gap: 8px;
  padding: 9px 12px;
  background: var(--yellow-soft);
  border: 2px dashed var(--ink);
  border-radius: 10px;
  font-size: 0.8rem;
  color: var(--ink-soft);
}

.spinner--small {
  width: 16px;
  height: 16px;
  border-width: 2px;
  border-color: rgba(255, 255, 255, 0.4);
  border-top-color: #fff;
}
</style>
