<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import api, { apiError, faceCropUrl } from '../api'
import { faceReviewParams } from '../lib/faces'
import AppShell from '../components/AppShell.vue'
import FaceReviewModal from '../components/FaceReviewModal.vue'
import BaseModal from '../components/BaseModal.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'

const route = useRoute()
const albums = ref([])
const albumId = ref('')
const people = ref([])
const personId = ref('')
const person = computed(() => people.value.find(row => String(row.id) === String(personId.value)))
const name = ref('')
const faces = ref([])
const total = ref(0)
const page = ref(1)
const error = ref('')
const busy = ref(false)
const reviewOpen = ref(false)
const crop = ref(null)
const deleting = ref(false)
const imageVersion = ref(0)
let generation = 0

async function loadPeople() {
  if (!albumId.value) return
  const expected = albumId.value
  try {
    const { data } = await api.get('/face-people', { params: { album_id: expected } })
    if (albumId.value !== expected) return
    people.value = data
    if (!data.some(row => String(row.id) === String(personId.value))) personId.value = data.length ? String(data[0].id) : ''
    name.value = person.value?.name || ''
  } catch (err) { error.value = apiError(err) }
}

async function loadFaces() {
  const seq = ++generation
  if (!personId.value || !albumId.value) { faces.value = []; total.value = 0; return }
  try {
    const { data } = await api.get('/faces', { params: faceReviewParams({
      albumId: albumId.value, personId: personId.value, page: page.value,
    }) })
    if (seq !== generation) return
    faces.value = data.items
    total.value = data.total
  } catch (err) { if (seq === generation) error.value = apiError(err) }
}

async function action(fn) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try { await fn(); await loadPeople(); await loadFaces(); imageVersion.value++ }
  catch (err) { error.value = apiError(err) }
  finally { busy.value = false }
}

function reference(face, enabled) {
  action(() => api.put(`/faces/${face.id}/reference`, { enabled }))
}
function rename() { action(() => api.patch(`/face-people/${personId.value}`, { name: name.value })) }
function remove() {
  action(async () => { await api.delete(`/face-people/${personId.value}`); deleting.value = false })
}
function saveCrop() {
  action(async () => {
    const { id, x, y, width, height } = crop.value
    await api.patch(`/faces/${id}/box`, { x, y, width, height })
    crop.value = null
  })
}

watch(albumId, () => { generation++; people.value = []; personId.value = ''; faces.value = []; loadPeople() })
watch(personId, () => { page.value = 1; name.value = person.value?.name || ''; loadFaces() })
onMounted(async () => {
  try {
    const { data } = await api.get('/albums')
    albums.value = data
    albumId.value = String(data.find(row => row.id === Number(route.query.album))?.id || data[0]?.id || '')
  } catch (err) { error.value = apiError(err) }
})
</script>

<template>
  <AppShell>
    <section class="face-admin">
      <h1>{{ $t('Face labels and references') }}</h1>
      <p>{{ $t('Face matching compares unnamed regions with the named faces in this album. Strong, unambiguous matches are labelled automatically; weaker suggestions must be confirmed in Review faces.') }}</p>
      <p v-if="error" role="alert" class="alert">{{ error }}</p>
      <div class="face-admin-tools panel">
        <label for="face-album">{{ $t('Album') }}</label>
        <select id="face-album" v-model="albumId" class="select" :disabled="busy">
          <option v-for="album in albums" :key="album.id" :value="String(album.id)">{{ album.name }}</option>
        </select>
        <label for="known-person">{{ $t('Person in photo') }}</label>
        <select id="known-person" v-model="personId" class="select" :disabled="busy">
          <option value="">{{ $t('Choose a person') }}</option>
          <option v-for="row in people" :key="row.id" :value="String(row.id)">{{ row.name }}</option>
        </select>
        <button type="button" class="btn" :disabled="!albumId || busy" @click="reviewOpen = true">{{ $t('Review faces') }}</button>
      </div>
      <section v-if="person" class="panel face-person">
        <form class="face-admin-tools" @submit.prevent="rename">
          <label for="person-name">{{ $t('Name') }}</label>
          <input id="person-name" v-model="name" class="input" maxlength="160" required :disabled="busy" />
          <button class="btn btn--green" :disabled="busy">{{ $t('Save name') }}</button>
          <button type="button" class="btn btn--danger" :disabled="busy" @click="deleting = true">{{ $t('Delete person label') }}</button>
        </form>
        <h2>{{ $t('Reference images') }} ({{ person.references.length }}/5)</h2>
        <p>{{ $t('Select up to five named face crops as a curated reference gallery. All named faces in this album are used for local matching; originals are not modified.') }}</p>
        <div class="reference-grid">
          <article v-for="face in person.references" :key="face.id" class="face-reference">
            <img :src="faceCropUrl(face.id) + '&v=' + imageVersion" :alt="person.name" />
            <button class="btn btn--sm" type="button" :disabled="busy" @click="reference(face, false)">{{ $t('Remove reference') }}</button>
            <button class="btn btn--sm" type="button" :disabled="busy" @click="crop = { ...face }">{{ $t('Edit crop') }}</button>
          </article>
        </div>
        <h2>{{ $t('Named face regions') }} ({{ total }})</h2>
        <div class="reference-grid">
          <article v-for="face in faces" :key="face.id" class="face-reference">
            <img :src="faceCropUrl(face.id) + '&v=' + imageVersion" :alt="person.name" />
            <button type="button" class="btn btn--sm" :aria-pressed="face.is_reference" :disabled="busy || (!face.is_reference && person.references.length >= 5)" @click="reference(face, !face.is_reference)">{{ $t(face.is_reference ? 'Remove reference' : 'Use as reference') }}</button>
            <button class="btn btn--sm" type="button" :disabled="busy" @click="crop = { ...face }">{{ $t('Edit crop') }}</button>
            <RouterLink :to="{ name: 'album', params: { id: albumId }, query: { photo: face.photo_id } }">{{ $t('Open photo') }}</RouterLink>
          </article>
        </div>
        <div class="face-admin-tools">
          <button v-if="page > 1" class="btn btn--sm" type="button" :disabled="busy" @click="page--; loadFaces()">{{ $t('Previous') }}</button>
          <button v-if="page * 60 < total" class="btn btn--sm" type="button" :disabled="busy" @click="page++; loadFaces()">{{ $t('Next') }}</button>
        </div>
      </section>
      <p v-else>{{ $t('Name a detected face to start a person list for this album.') }}</p>
    </section>
    <FaceReviewModal v-if="albumId" :open="reviewOpen" :album-id="albumId" @close="reviewOpen = false; loadPeople(); loadFaces()" />
    <BaseModal :open="Boolean(crop)" title="Edit crop" @close="crop = null">
      <form v-if="crop" class="crop-form" @submit.prevent="saveCrop">
        <p>{{ $t('Crop coordinates are fractions from 0 to 1. The crop must stay inside the image.') }}</p>
        <label v-for="key in ['x', 'y', 'width', 'height']" :key="key">{{ key }}
          <input v-model.number="crop[key]" class="input" type="number" min="0" max="1" step="0.0001" required :disabled="busy" />
        </label>
        <button class="btn btn--green" :disabled="busy">{{ $t('Save crop') }}</button>
      </form>
    </BaseModal>
    <ConfirmDialog :open="deleting" title="Delete person label" message="Remove this name and its reference selections? Photos are kept." :busy="busy" @close="deleting = false" @confirm="remove" />
  </AppShell>
</template>

<style scoped>
.face-admin { max-width: 1200px; padding: 24px; margin: auto; }
.face-admin-tools { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; padding: 16px; }
.face-admin-tools .select, .face-admin-tools .input { width: auto; max-width: 100%; }
.face-person { padding: 20px; margin-top: 24px; }
.reference-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 16px; }
.face-reference { display: flex; flex-direction: column; gap: 10px; padding: 12px; border: 2px solid var(--ink); border-radius: 12px; }
.face-reference img { width: 100%; height: 150px; object-fit: contain; }
.crop-form { display: grid; gap: 12px; }
</style>
