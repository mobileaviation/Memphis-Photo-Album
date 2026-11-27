<script setup>
import { computed, onMounted, ref } from 'vue'
import api, { apiError } from '../api'
import { initials, formatDate } from '../lib/format'
import { t } from '../i18n'
import { useAuthStore } from '../stores/auth'
import { useToastStore } from '../stores/toast'
import AppShell from '../components/AppShell.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import Icon from '../components/Icon.vue'
import TestMailModal from '../components/TestMailModal.vue'
import UserModal from '../components/UserModal.vue'

const auth = useAuthStore()
const toast = useToastStore()

const users = ref([])
const albums = ref([])
const loading = ref(true)
const search = ref('')
const roleFilter = ref('all')

const modalOpen = ref(false)
const testMailOpen = ref(false)
const editing = ref(null)
const deleteTarget = ref(null)
const deleting = ref(false)
const resending = ref(null)

const filtered = computed(() => {
  const term = search.value.trim().toLowerCase()
  return users.value.filter((user) => {
    if (roleFilter.value !== 'all' && user.role !== roleFilter.value) return false
    if (!term) return true
    return (
      user.username.toLowerCase().includes(term) ||
      (user.display_name || '').toLowerCase().includes(term) ||
      (user.email || '').toLowerCase().includes(term) ||
      (user.album_name || '').toLowerCase().includes(term)
    )
  })
})

const counts = computed(() => {
  const totals = { all: users.value.length }
  for (const role of ['admin', 'editor', 'viewer']) {
    totals[role] = users.value.filter((user) => user.role === role).length
  }
  totals.unassigned = users.value.filter(
    (user) => user.role !== 'admin' && !user.album_id,
  ).length
  return totals
})

const isSelf = (user) => user.id === auth.user?.id

async function load() {
  loading.value = true
  try {
    const [usersResponse, albumsResponse] = await Promise.all([api.get('/users'), api.get('/albums')])
    users.value = usersResponse.data
    albums.value = albumsResponse.data
  } catch (error) {
    toast.error(apiError(error))
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = null
  modalOpen.value = true
}

function openEdit(user) {
  editing.value = user
  modalOpen.value = true
}

function setRoleFilter(role) {
  roleFilter.value = role
}

function toggleActive(user) {
  api.patch(`/users/${user.id}`, { is_active: !user.is_active })
    .then(() => {
      toast.success(t(user.is_active ? 'Disabled {name}.' : 'Re-enabled {name}.', { name: user.display_name }))
      load()
    })
    .catch((error) => toast.error(apiError(error)))
}

async function resendInvitation(user) {
  resending.value = user.id
  try {
    const { data } = await api.post(`/users/${user.id}/invitation`)
    if (data.mail_sent) toast.success('Invitation e-mail sent. The new link is valid for 5 days.')
    else toast.error(data.detail)
    await load()
  } catch (error) {
    toast.error(apiError(error))
  } finally {
    resending.value = null
  }
}

function confirmDelete() {
  if (!deleteTarget.value) return
  deleting.value = true
  api
    .delete(`/users/${deleteTarget.value.id}`)
    .then((response) => {
      toast.success(response.data.detail || 'Account deleted.')
      deleteTarget.value = null
      load()
    })
    .catch((error) => toast.error(apiError(error)))
    .finally(() => {
      deleting.value = false
    })
}

function resetFilter() {
  search.value = ''
  roleFilter.value = 'all'
}

onMounted(load)
</script>

<template>
  <AppShell>
    <div class="page">
      <header class="page-head">
        <div class="page-head__text">
          <span class="eyebrow">{{ $t('People') }}</span>
          <h1 class="page-title">{{ $t('Everyone in the studio') }}</h1>
          <p class="page-sub">
            {{ $t('Administrators run the studio, members organize their album, and viewers look around.') }}
          </p>
        </div>
        <div class="row row--wrap">
          <button class="btn btn--ghost" type="button" @click="testMailOpen = true">
            <Icon name="mail" :size="18" /> {{ $t('Send test e-mail') }}
          </button>
          <button class="btn btn--primary" type="button" @click="openCreate">
            <Icon name="plus" :size="18" /> {{ $t('Add person') }}
          </button>
        </div>
      </header>

      <section class="user-tools" :aria-label="$t('Filters')">
        <div class="search-box">
          <Icon name="search" :size="17" class="search-icon" />
          <input
            v-model="search"
            class="input"
            type="search"
            :placeholder="$t('Search people or albums…')"
            :aria-label="$t('Search people')"
          />
        </div>

        <div class="role-chips" role="group" :aria-label="$t('Filter by role')">
          <button
            v-for="chip in [
              { key: 'all', label: 'All', count: counts.all },
              { key: 'admin', label: 'Admins', count: counts.admin },
              { key: 'editor', label: 'Members', count: counts.editor },
              { key: 'viewer', label: 'Viewers', count: counts.viewer },
            ]"
            :key="chip.key"
            class="role-chip"
            :class="{ 'is-active': roleFilter === chip.key }"
            type="button"
            :aria-pressed="roleFilter === chip.key"
            @click="setRoleFilter(chip.key)"
          >
            {{ $t(chip.label) }} <strong>{{ chip.count }}</strong>
          </button>
          <span v-if="search" class="role-chips__hint"><Icon name="close" :size="13" /> {{ $t('Clear search') }}</span>
        </div>

        <button v-if="search || roleFilter !== 'all'" class="btn btn--ghost btn--sm" type="button" @click="resetFilter">
          <Icon name="close" :size="14" /> {{ $t('Reset') }}
        </button>
      </section>

      <div v-if="loading" class="loading-block">
        <span class="spinner spinner--lg"></span>
        <span>{{ $t('Loading people…') }}</span>
      </div>

      <div v-else-if="filtered.length === 0" class="user-empty">
        <div class="user-empty__art"><Icon name="users" :size="28" /></div>
        <h3 v-if="search">{{ $t('No one matches that search') }}</h3>
        <h3 v-else>{{ $t('The studio is looking pretty empty') }}</h3>
        <p>{{ $t(search ? 'Try different words or clear the search.' : 'Add the first administrator or member to the album.') }}</p>
        <button v-if="!search" class="btn btn--primary" type="button" @click="openCreate">
          <Icon name="plus" :size="16" /> {{ $t('Add administrator') }}
        </button>
      </div>

      <div v-else class="user-table">
        <div class="user-header">
          <span>{{ $t('Person') }}</span>
          <span>{{ $t('Role') }}</span>
          <span>{{ $t('Album') }}</span>
          <span>{{ $t('Status') }}</span>
          <span class="align-end">{{ $t('Actions') }}</span>
        </div>

        <div
          v-for="user in filtered"
          :key="user.id"
          class="user-row"
          :class="{ 'is-self': isSelf(user), 'is-disabled': !user.is_active && !user.invitation_pending }"
        >
          <div class="user-cell user-cell--person">
            <span class="avatar avatar--lg" :class="`avatar--${user.role}`">{{ initials(user.display_name) }}</span>
            <div class="user-text">
              <div class="user-text__name">
                {{ user.display_name }} <span v-if="isSelf(user)"><Icon name="shield" :size="11" :stroke-width="2.8" /> {{ $t('Self') }}</span>
              </div>
              <span class="user-text__username">@{{ user.username }}</span>
              <span v-if="user.email" class="user-text__email">{{ user.email }}</span>
              <span v-else class="user-text__email">{{ $t('No e-mail · added') }} {{ user.created_at ? formatDate(user.created_at) : $t('a while ago') }}</span>
            </div>
          </div>

          <div class="user-cell">
            <span :class="`badge badge--${user.role}`">{{ $t({ admin: 'Administrator', editor: 'Member', viewer: 'Viewer' }[user.role]) }}</span>
          </div>

          <div class="user-cell">
            <span v-if="user.album_name" class="album-name">
              <Icon name="folder" :size="14" /> {{ user.album_name }}
            </span>
            <span v-else class="album-name album-name--muted">
              <Icon name="folderPlus" :size="14" /> {{ $t('Not assigned') }}
            </span>
          </div>

          <div class="user-cell">
            <span class="status-dot" :class="{ 'is-active': user.is_active }"></span>
            <span>{{ $t(user.invitation_pending ? 'Awaiting activation' : user.is_active ? 'Active' : 'Disabled') }}</span>
            <button
              v-if="user.invitation_pending"
              class="user-action link-btn"
              type="button"
              :disabled="resending !== null"
              @click="resendInvitation(user)"
            >{{ $t(resending === user.id ? 'Sending invitation...' : 'Resend invitation') }}</button>
            <button
              v-if="user.is_active && !isSelf(user)"
              class="user-action link-btn"
              type="button"
              @click="toggleActive(user)"
            >
              {{ $t('Disable') }}
            </button>
            <button
              v-if="!user.is_active && !user.invitation_pending && !isSelf(user)"
              class="user-action link-btn"
              type="button"
              @click="toggleActive(user)"
            >
              {{ $t('Re-enable') }}
            </button>
          </div>

          <div class="user-cell align-end">
            <button class="icon-btn icon-btn--small" type="button" :aria-label="$t('Edit person')" @click="openEdit(user)">
              <Icon name="edit" :size="16" />
            </button>
            <button
              class="icon-btn icon-btn--small icon-btn--danger"
              type="button"
              :disabled="isSelf(user)"
              :aria-label="$t('Delete {name}', { name: user.display_name })"
              @click="deleteTarget = user"
            >
              <Icon name="trash" :size="16" />
            </button>
          </div>
        </div>
      </div>
    </div>

    <UserModal
      :open="modalOpen"
      :user="editing"
      :albums="albums"
      @close="modalOpen = false"
      @saved="load"
    />

    <TestMailModal :open="testMailOpen" @close="testMailOpen = false" />

    <ConfirmDialog
      :open="Boolean(deleteTarget)"
      :title="$t('Delete {name}?', { name: deleteTarget?.display_name })"
      :message="
        deleteTarget
          ? $t('Delete account warning', { name: deleteTarget.display_name, username: deleteTarget.username })
          : ''
      "
      confirm-label="Delete account"
      :busy="deleting"
      @close="deleteTarget = null"
      @confirm="confirmDelete"
    />
  </AppShell>
</template>

<style scoped>
.user-tools {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin: 2px 0 22px;
}

.search-box {
  position: relative;
  width: min(280px, 100%);
}

.search-box .search-icon {
  position: absolute;
  left: 12px;
  top: 50%;
  transform: translateY(-50%);
  color: var(--ink-soft);
  pointer-events: none;
}

.search-box .input {
  padding-left: 38px;
  border-width: 2.5px;
}

.role-chips {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.role-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border: 2px solid var(--ink);
  border-radius: 999px;
  background: var(--paper);
  color: var(--ink);
  font-size: 0.78rem;
  font-weight: 700;
  cursor: pointer;
  transition: transform 0.13s ease, background 0.13s ease;
}

.role-chip:hover {
  transform: translateY(-1px);
  background: var(--cream);
}

.role-chip.is-active {
  background: var(--ink);
  color: var(--paper);
  box-shadow: 2px 2px 0 var(--accent, var(--green));
}

.role-chip strong {
  font-size: 0.66rem;
  color: inherit;
  opacity: 0.85;
}

.role-chips__hint {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 0.72rem;
  color: var(--ink-soft);
  background: var(--cream);
  border: 1.5px dashed var(--ink);
  border-radius: 999px;
  padding: 4px 9px;
}

.user-table {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 6px 8px;
  border: 3px solid var(--ink);
  border-radius: 20px;
  background: var(--paper);
  box-shadow: 5px 5px 0 var(--ink);
}

.user-header,
.user-row {
  display: grid;
  align-items: center;
  grid-template-columns: minmax(240px, 1.4fr) 110px minmax(120px, 1fr) minmax(160px, 1fr) 90px;
  padding: 12px 8px;
}

.user-header {
  font-size: 0.68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--ink-soft);
  border-bottom: 2px dashed var(--ink);
  margin-bottom: 4px;
}

.user-row {
  border-bottom: 2px dashed #d4cfc6;
}

.user-row:last-of-type {
  border-bottom: none;
}

.user-row.is-disabled {
  opacity: 0.55;
}

.user-cell {
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 0.86rem;
  font-weight: 600;
  color: var(--ink);
}

.user-cell:nth-child(4) { flex-wrap: wrap; }

.user-cell--person {
  gap: 12px;
}

.user-cell--person .avatar--lg {
  width: 42px;
  height: 42px;
  font-size: 0.86rem;
}

.user-cell--person .user-text {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.user-cell--person .user-text__name {
  font-size: 0.88rem;
  line-height: 1.2;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  display: flex;
  align-items: center;
  gap: 6px;
}

.user-text__username,
.user-text__email {
  font-size: 0.66rem;
  color: var(--ink-soft);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.user-text__email {
  font-weight: 500;
}

.album-name {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 0.8rem;
  color: var(--ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
}

.album-name--muted {
  color: var(--ink-soft);
}

.status-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  border: 2px solid var(--ink);
  background: #c7c3cf;
  flex: none;
}

.status-dot.is-active {
  background: var(--green);
}

.user-action {
  padding: 0;
  background: transparent;
  border: none;
  font: inherit;
  font-size: 0.74rem;
  font-weight: 700;
  color: var(--blue);
  cursor: pointer;
  text-decoration: underline;
  margin-left: auto;
}

.user-action:hover {
  text-decoration: none;
}

.user-cell.align-end {
  justify-content: flex-end;
}

.user-empty {
  text-align: center;
  padding: 60px 20px;
}

.user-empty__art {
  display: grid;
  place-items: center;
  width: 64px;
  height: 64px;
  border: 3px dashed var(--ink);
  border-radius: 18px;
  background: var(--yellow);
  color: var(--ink);
  margin: 0 auto 14px;
  transform: rotate(-3deg);
}

.user-empty h3 {
  margin: 0 0 6px;
}

.user-empty p {
  margin: 0 0 14px;
  color: var(--ink-soft);
  font-size: 0.88rem;
}

.spinner--lg {
  width: 38px;
  height: 38px;
}

@media (max-width: 900px) {
  .user-table {
    display: flex;
    flex-direction: column;
    gap: 0;
    overflow: visible;
  }

  .user-header {
    display: none;
  }

  .user-row {
    display: grid;
    grid-template-columns: 1fr auto;
    grid-template-areas:
      'person role'
      'album album'
      'status actions';
    align-items: center;
    gap: 10px 12px;
    padding: 14px;
  }

  .user-row > .user-cell:nth-child(1) {
    grid-area: person;
  }

  .user-row > .user-cell:nth-child(2) {
    grid-area: role;
    justify-self: end;
  }

  .user-row > .user-cell:nth-child(3) {
    grid-area: album;
    padding-left: 50px;
  }

  .user-row > .user-cell:nth-child(4) {
    grid-area: status;
  }

  .user-row > .user-cell:nth-child(5) {
    grid-area: actions;
    justify-self: end;
  }

  .user-row .user-cell--person .avatar--lg {
    width: 38px;
    height: 38px;
  }
}

@media (max-width: 640px) {
  .user-table {
    border: none;
    padding: 0;
    box-shadow: none;
    background: transparent;
    display: block;
  }

  .user-row {
    background: var(--paper);
    border: 3px solid var(--ink);
    border-radius: 18px;
    box-shadow: 3px 3px 0 var(--ink);
    display: grid;
    grid-template-columns: 1fr;
    grid-template-areas:
      'person'
      'role'
      'album'
      'status'
      'actions';
    gap: 8px;
  }

  .user-row + .user-row {
    margin-top: 14px;
  }

  .user-row > .user-cell:nth-child(2),
  .user-row > .user-cell:nth-child(3),
  .user-row > .user-cell:nth-child(4) {
    justify-self: start;
    padding-left: 14px;
  }

  .user-row > .user-cell:nth-child(5) {
    justify-self: stretch;
    justify-content: flex-end;
    padding: 0 14px 12px;
  }
}
</style>
