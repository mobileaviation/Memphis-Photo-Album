import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { computed, reactive, ref } from 'vue'

const source = readFileSync(new URL('../src/components/PhotoLightbox.vue', import.meta.url), 'utf8')
const script = source.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm, '')
const props = reactive({ open: true, editable: true, photos: [{ id: 21, category_id: 7 }], startIndex: 0 })
const patches = []
const events = []
const successes = []
const errors = []
let finishRequest
let fail = false
const deps = {
  ref, computed, watch: () => {}, onMounted: () => {}, onBeforeUnmount: () => {},
  defineProps: () => props, defineEmits: () => (...args) => events.push(args),
  useToastStore: () => ({ success: message => successes.push(message), error: message => errors.push(message) }),
  apiError: error => error.message, t: key => key,
  api: { patch: async (url, body) => {
    patches.push({ url, body })
    if (fail) throw new Error('Not allowed')
    await new Promise(resolve => { finishRequest = resolve })
  } },
}
const viewer = new Function(...Object.keys(deps), `${script}\nreturn { setCategoryThumbnail, thumbnailSaving }`)(...Object.values(deps))
const pending = viewer.setCategoryThumbnail()
assert.equal(viewer.thumbnailSaving.value, true)
assert.deepEqual(patches[0], { url: '/categories/7', body: { thumbnail_photo_ids: [21] } })
await viewer.setCategoryThumbnail()
assert.equal(patches.length, 1, 'Prevent duplicate requests while saving')
// Moving to another photo during the request must not change its target.
props.photos = [{ id: 22, category_id: 8 }]
finishRequest()
await pending
assert.equal(viewer.thumbnailSaving.value, false)
assert.deepEqual(events, [['thumbnail-changed']])
assert.deepEqual(successes, ['Category thumbnail updated.'])
props.editable = false
await viewer.setCategoryThumbnail()
props.editable = true
props.photos = [{ id: 23, category_id: null }]
await viewer.setCategoryThumbnail()
props.photos = []
await viewer.setCategoryThumbnail()
props.photos = [{ id: 24, category_id: 9 }]
props.open = false
await viewer.setCategoryThumbnail()
assert.equal(patches.length, 1, 'No requests for viewers, uncategorized/missing photos or a closed viewer')
props.open = true
fail = true
await viewer.setCategoryThumbnail()
assert.deepEqual(errors, ['Not allowed'])
assert.equal(events.length, 1, 'Do not report a changed thumbnail after an error')
assert.equal(viewer.thumbnailSaving.value, false)
assert.match(source, /v-if="editable && current.category_id"/)
const album = readFileSync(new URL('../src/views/AlbumView.vue', import.meta.url), 'utf8')
assert.match(album, /@thumbnail-changed="onCategorySaved"/, 'Refresh category cards after saving')
console.log('PASS: photo-to-category thumbnail action, exact target, permission guards, duplicate prevention, errors and category refresh.')
