<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import api, { apiError, faceCropUrl } from '../api'
import { bestSuggestion, faceReviewParams, matchPercent, scansPending } from '../lib/faces'
import BaseModal from './BaseModal.vue'
import { t } from '../i18n'

const props = defineProps({
  open: Boolean,
  albumId: { type: [Number, String], required: true },
  photoIds: { type: Array, default: () => [] },
  categoryId: { type: Number, default: null },
  uncategorized: Boolean,
})
const emit = defineEmits(['close', 'changed'])
const faces = ref([])
const people = ref([])
const scans = ref({})
const available = ref(true)
const recognition = ref(true)
const ignored = ref(new Set())
const loading = ref(false)
const error = ref('')
const page = ref(1)
const total = ref(0)
const saving = ref(false)
let timer
let generation = 0

async function load() {
  const seq = ++generation
  clearTimeout(timer)
  loading.value = true
  try {
    const params = faceReviewParams({ albumId: props.albumId, photoIds: props.photoIds,
      categoryId: props.categoryId, uncategorized: props.uncategorized, page: page.value })
    const [review, known] = await Promise.all([
      api.get('/faces', { params }), api.get('/face-people', { params: { album_id: props.albumId } }),
    ])
    if (seq !== generation || !props.open) return
    const previous = new Map(faces.value.map(face => [face.id, face]))
    faces.value = review.data.items.map(face => {
      const old = previous.get(face.id)
      return { ...face,
        choice: old && old.person_id === face.person_id ? old.choice : face.person_id ? String(face.person_id) : '',
        newName: old && old.person_id === face.person_id ? old.newName : '' }
    })
    scans.value = review.data.scans
    total.value = review.data.total
    available.value = review.data.detector_available
    recognition.value = review.data.recognition_available !== false
    people.value = known.data
    error.value = ''
    if (scansPending(scans.value)) timer = setTimeout(load, 2000)
  } catch (err) {
    if (seq === generation) error.value = apiError(err)
  } finally {
    if (seq === generation) loading.value = false
  }
}

function suggestionFor(face) {
  return ignored.value.has(face.id) ? null : bestSuggestion(face)
}

function ignoreSuggestion(face) {
  ignored.value.add(face.id)
}

async function assign(face, dismiss = false, personId = null) {
  if (saving.value) return
  if (!dismiss && !personId && face.choice === 'new' && !face.newName.trim()) {
    error.value = t('Enter a person name.')
    return
  }
  saving.value = true
  generation++
  clearTimeout(timer)
  try {
    const body = dismiss ? { dismissed: true } : personId ? { person_id: personId } : face.choice === 'new'
      ? { name: face.newName.trim() } : { person_id: face.choice ? Number(face.choice) : null }
    await api.patch(`/faces/${face.id}`, body)
    emit('changed')
    await load()
  } catch (err) { error.value = apiError(err) }
  finally { saving.value = false }
}

function confirmSuggestion(face) {
  const suggestion = suggestionFor(face)
  if (suggestion) return assign(face, false, suggestion.person_id)
}

watch(() => [props.open, props.albumId, props.categoryId, props.uncategorized, props.photoIds.join(',')], () => {
  generation++
  clearTimeout(timer)
  faces.value = []
  ignored.value = new Set()
  page.value = 1
  if (props.open) load()
}, { immediate: true })
onBeforeUnmount(() => { generation++; clearTimeout(timer) })
</script>

<template>
  <BaseModal :open="open" title="Review detected faces" size="lg" @close="emit('close')">
    <p>{{ $t('Face matching suggests a person from the named faces in this album. Suggestions are never saved automatically; confirm one to apply the name.') }}</p>
    <p v-if="!available" class="alert" role="alert">{{ $t('Face detector unavailable. Install the backend requirements and restart the API.') }}</p>
    <p v-if="!recognition" class="alert" role="alert">{{ $t('Face matching model unavailable. Detection still works; install the optional ONNX models to show suggestions.') }}</p>
    <p v-if="error" class="alert" role="alert">{{ error }}</p>
    <p v-if="scansPending(scans)" role="status">{{ $t('Face detection is running in the background.') }}</p>
    <p v-if="scans.failed" role="alert">{{ $t('Some photos could not be scanned. Check the detector installation and retry.') }}</p>
    <div class="review-tools">
      <button type="button" class="btn btn--sm" :disabled="loading || saving" @click="load">{{ $t('Refresh') }}</button>
      <span>{{ $t('{count} face regions', { count: total }) }}</span>
    </div>
    <p v-if="!loading && !faces.length && !scansPending(scans)">{{ $t('No face regions to review. Detection can miss faces; suggestions only appear when a named face is similar.') }}</p>
    <div class="face-review-grid">
      <article v-for="face in faces" :key="face.id" class="face-review-card">
        <img :src="faceCropUrl(face.id)" :alt="$t('Detected face region')" />
        <div v-if="suggestionFor(face)" class="face-suggestion">
          <p>
            {{ $t('Likely {name}', { name: suggestionFor(face).name }) }}
            <span class="face-suggestion__score">{{ matchPercent(suggestionFor(face).score) }}%</span>
          </p>
          <div class="face-suggestion__actions">
            <button type="button" class="btn btn--sm btn--green" :disabled="saving" @click="confirmSuggestion(face)">{{ $t('Confirm {name}', { name: suggestionFor(face).name }) }}</button>
            <button type="button" class="btn btn--sm btn--ghost" :disabled="saving" @click="ignoreSuggestion(face)">{{ $t('Not this person') }}</button>
          </div>
        </div>
        <label :for="`face-choice-${face.id}`">{{ $t('Person in photo') }}</label>
        <select :id="`face-choice-${face.id}`" v-model="face.choice" class="select" :disabled="saving">
          <option value="">{{ $t('Unnamed') }}</option>
          <option v-for="person in people" :key="person.id" :value="String(person.id)">{{ person.name }}</option>
          <option value="new">{{ $t('New person…') }}</option>
        </select>
        <input v-if="face.choice === 'new'" v-model="face.newName" class="input" maxlength="160" :aria-label="$t('New person name')" :disabled="saving" />
        <button type="button" class="btn btn--sm btn--green" :disabled="saving" @click="assign(face)">{{ $t('Save name') }}</button>
        <button type="button" class="btn btn--sm btn--ghost" :disabled="saving" @click="assign(face, true)">{{ $t('Not a face / dismiss') }}</button>
      </article>
    </div>
    <div class="review-tools">
      <button v-if="page > 1" class="btn btn--sm" type="button" :disabled="saving || loading" @click="page--; load()">{{ $t('Previous') }}</button>
      <button v-if="page * 60 < total" class="btn btn--sm" type="button" :disabled="saving || loading" @click="page++; load()">{{ $t('Next') }}</button>
    </div>
    <template #footer><button type="button" class="btn" @click="emit('close')">{{ $t('Done') }}</button></template>
  </BaseModal>
</template>

<style scoped>
.face-review-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 16px; }
.face-review-card { display: flex; flex-direction: column; gap: 8px; padding: 12px; border: 2px solid var(--ink); border-radius: 12px; background: var(--paper); }
.face-review-card img { width: 100%; height: 150px; object-fit: contain; background: var(--paper-alt); }
.face-suggestion { padding: 8px; border: 2px solid var(--green); border-radius: 8px; background: var(--paper-alt); }
.face-suggestion p { margin: 0 0 6px; font-weight: 600; }
.face-suggestion__score { font-variant-numeric: tabular-nums; opacity: 0.75; }
.face-suggestion__actions { display: flex; flex-wrap: wrap; gap: 6px; }
.review-tools { display: flex; align-items: center; gap: 12px; margin: 16px 0; }
</style>
