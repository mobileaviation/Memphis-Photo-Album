import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import api, { TOKEN_KEY, USER_KEY } from '../api'
import { storage } from '../lib/storage'
import { detachPushOnLogout } from '../lib/push'

function readStoredUser() {
  try {
    return JSON.parse(storage.getItem(USER_KEY) || 'null')
  } catch {
    return null
  }
}

export const useAuthStore = defineStore('auth', () => {
  const token = ref(storage.getItem(TOKEN_KEY) || '')
  const user = ref(readStoredUser())
  const loading = ref(false)

  const isAuthenticated = computed(() => Boolean(token.value))
  const isAdmin = computed(() => user.value?.role === 'admin')
  const canEdit = computed(() => ['admin', 'editor'].includes(user.value?.role || ''))
  const albumId = computed(() => user.value?.album_id || null)
  const roleLabel = computed(
    () =>
      ({ admin: 'Administrator', editor: 'Member', viewer: 'Viewer' })[user.value?.role] ||
      'Guest',
  )

  function persist() {
    if (token.value) storage.setItem(TOKEN_KEY, token.value)
    else storage.removeItem(TOKEN_KEY)
    if (user.value) storage.setItem(USER_KEY, JSON.stringify(user.value))
    else storage.removeItem(USER_KEY)
  }

  function setUser(nextUser) {
    user.value = nextUser
    persist()
  }

  async function login(username, password) {
    loading.value = true
    try {
      const { data } = await api.post('/auth/login', { username, password })
      token.value = data.access_token
      user.value = data.user
      persist()
      return data.user
    } finally {
      loading.value = false
    }
  }

  async function fetchMe() {
    const { data } = await api.get('/auth/me')
    user.value = data
    persist()
    return data
  }

  function logout() {
    void detachPushOnLogout(token.value)
    token.value = ''
    user.value = null
    persist()
  }

  return {
    token,
    user,
    loading,
    isAuthenticated,
    isAdmin,
    canEdit,
    albumId,
    roleLabel,
    login,
    logout,
    fetchMe,
    setUser,
  }
})
