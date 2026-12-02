import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { ref, reactive } from 'vue'
import { bestSuggestion, faceReviewParams, matchPercent, scansPending } from '../src/lib/faces.js'

const params = faceReviewParams({ albumId: 3, photoIds: [7, 9], page: 2 })
assert.deepEqual(params.getAll('photo_ids'), ['7', '9'])
assert.equal(params.get('album_id'), '3')
assert.equal(params.get('unassigned'), 'true')
assert.equal(params.get('page'), '2')
assert.equal(faceReviewParams({ albumId: 3, photoIds: [7] }).has('unassigned'), false)
assert.equal(faceReviewParams({ albumId: 3, personId: 4 }).get('person_id'), '4')
assert.equal(faceReviewParams({ albumId: 3, categoryId: 8 }).get('category_id'), '8')
assert.equal(faceReviewParams({ albumId: 3, uncategorized: true }).get('uncategorized'), 'true')
assert.equal(scansPending({ queued: 2, running: 1, done: 8 }), 3)
assert.equal(scansPending(), 0)
assert.equal(bestSuggestion({ suggestions: [{ person_id: 4, name: 'Jane' }] }).person_id, 4)
assert.equal(bestSuggestion({ suggestions: [] }), null)
assert.equal(bestSuggestion({}), null)
assert.equal(matchPercent(0.8234), 82)
assert.equal(matchPercent(undefined), 0)

const albumSource = readFileSync(new URL('../src/views/AlbumView.vue', import.meta.url), 'utf8')
const uploadedFunction = albumSource.match(/async function onUploaded\(result\) \{[\s\S]*?\n\}/)[0]
const closeUploadFunction = albumSource.match(/watch\(uploadOpen, \(open\) => \{([\s\S]*?)\n\}\)/)[1]
const uploadDeps = {
  uploadOpen: ref(true), reviewOpen: ref(false), reviewPhotoIds: ref([]),
  reviewCategory: ref(9), reviewUncategorized: ref(true),
  loadTree: async () => {}, loadAlbum: async () => {}, fetchPhotos: async () => {},
}
const uploadReview = new Function(...Object.keys(uploadDeps), `let pendingUploadReview = [];\n${uploadedFunction}\nreturn { onUploaded, closeUpload: (open) => {${closeUploadFunction}} }`)(...Object.values(uploadDeps))
await uploadReview.onUploaded({ photos: [{ id: 7, is_video: false }, { id: 8, is_video: true }] })
assert.equal(uploadDeps.reviewOpen.value, false, 'Upload progress is not covered by the review dialog')
uploadDeps.uploadOpen.value = false
uploadReview.closeUpload(false)
assert.equal(uploadDeps.reviewOpen.value, true)
assert.deepEqual(uploadDeps.reviewPhotoIds.value, [7], 'After uploads close, only uploaded stills are reviewed')
assert.equal(uploadDeps.reviewCategory.value, null)
assert.equal(uploadDeps.reviewUncategorized.value, false)

const source = readFileSync(new URL('../src/components/FaceReviewModal.vue', import.meta.url), 'utf8')
const script = source.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm, '')
const props = reactive({ open: true, albumId: 3, photoIds: [7], categoryId: null, uncategorized: false })
const patches = []
const events = []
let rows = [
  { id: 1, person_id: null, suggestions: [{ person_id: 4, name: 'Jane', score: 0.82, confidence: 'strong' }] },
  { id: 2, person_id: null },
]
let scheduled = 0
const deps = {
  ref, watch: () => {}, onBeforeUnmount: () => {},
  defineProps: () => props, defineEmits: () => (...args) => events.push(args),
  faceReviewParams, scansPending, bestSuggestion, matchPercent, clearTimeout: () => {},
  setTimeout: () => ++scheduled,
  t: key => key, apiError: error => error.message,
  api: {
    get: async url => ({ data: url === '/faces'
      ? { items: rows, total: rows.length, scans: { queued: 1 }, detector_available: true, recognition_available: true }
      : [{ id: 4, name: 'Jane' }] }),
    patch: async (url, body) => {
      patches.push({ url, body })
      const id = Number(url.split('/').pop())
      rows = rows.map(row => row.id === id
        ? { ...row, person_id: body.dismissed ? row.person_id : body.person_id ?? (body.name ? 4 : null),
            dismissed: body.dismissed || row.dismissed, suggestions: [] }
        : row)
    },
  },
}
const review = new Function(...Object.keys(deps), `${script}\nreturn { load, assign, confirmSuggestion, ignoreSuggestion, suggestionFor, ignored, faces, error }`)(...Object.values(deps))
await review.load()
assert.equal(review.faces.value.length, 2)
assert.equal(review.faces.value[0].choice, '', 'The frontend does not apply a suggestion without confirmation')
assert.equal(scheduled, 1, 'Pending jobs continue polling')
assert.equal(review.suggestionFor(review.faces.value[0]).name, 'Jane')
assert.equal(matchPercent(review.suggestionFor(review.faces.value[0]).score), 82)
review.ignoreSuggestion(review.faces.value[0])
assert.equal(review.suggestionFor(review.faces.value[0]), null, 'A dismissed suggestion stays hidden')
await review.load()
assert.equal(review.suggestionFor(review.faces.value[0]), null, 'Ignored suggestions survive polling')
review.ignored.value.clear()
await review.confirmSuggestion(review.faces.value[0])
assert.deepEqual(patches[0], { url: '/faces/1', body: { person_id: 4 } }, 'Confirmation assigns the suggested person')
assert.equal(review.faces.value[0].person_id, 4)
assert.equal(review.suggestionFor(review.faces.value[0]), null, 'Confirmed faces no longer show a suggestion')
review.faces.value[1].choice = 'new'
review.faces.value[1].newName = 'Unsaved name'
await review.load()
assert.equal(review.faces.value[1].newName, 'Unsaved name', 'Polling preserves entered names')
review.faces.value[1].choice = 'new'
review.faces.value[1].newName = ' Jane '
await review.assign(review.faces.value[1])
assert.deepEqual(patches[1], { url: '/faces/2', body: { name: 'Jane' } })
assert.equal(review.faces.value[1].choice, '4')
assert.ok(events.some(([event]) => event === 'changed'))
await review.assign(review.faces.value[1], true)
assert.deepEqual(patches[2].body, { dismissed: true })
props.open = false
await review.load()
assert.equal(review.faces.value.length, 2, 'Closed review ignores late responses')

console.log('PASS: album-scoped face-review queries, suggested matches with confirmation, manual names, dismissal, background polling and unsaved-name preservation.')
