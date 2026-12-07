import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { computed, reactive, ref } from 'vue'

const source = path => readFileSync(new URL(path, import.meta.url), 'utf8')
const script = text => text.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm, '')
const props = reactive({ modelValue: [], albumId: 7, categoryId: null, maxSelection: 1, disabled: false })
const requests = []
const pickerDeps = {
  ref, defineProps: () => props, onBeforeUnmount: () => {}, apiError: error => error.message,
  defineEmits: () => (event, ids) => { props.modelValue = ids },
  api: { get: async (url, options) => {
    requests.push({ url, ...options })
    return { data: { items: [], page: 1, pages: 1 } }
  } },
}
const picker = new Function(...Object.keys(pickerDeps), `${script(source('../src/components/CategoryThumbnailPicker.vue'))}\nreturn { toggle, reset, load }`)(...Object.values(pickerDeps))
picker.toggle(20)
picker.toggle(21)
assert.deepEqual([...props.modelValue], [21], 'Selecting a cover replaces the previous single cover')
picker.toggle(21)
assert.deepEqual([...props.modelValue], [], 'Click the selected cover to restore automatic selection')
await picker.load()
assert.equal(requests[0].params.album_id, 7)
assert.equal(requests[0].params.category_id, undefined, 'Search all categories and uncategorized photos in the album')

const album = { id: 7, name: 'Trips', thumbnail_photo_id: 20 }
const modalProps = reactive({ open: true, album })
let openWatcher
const writes = []
const events = []
const deps = {
  ref, defineProps: () => modalProps,
  watch: (fn, callback) => { openWatcher = callback; callback(true) },
  defineEmits: () => (...args) => events.push(args),
  useToastStore: () => ({ error: message => assert.fail(message) }), apiError: error => error.message,
  api: { patch: async (url, payload) => { writes.push({ url, payload }); return { data: { ...album, ...payload } } } },
}
const modal = new Function(...Object.keys(deps), `${script(source('../src/components/AlbumCoverModal.vue'))}\nreturn { selected, save }`)(...Object.values(deps))
assert.deepEqual([...modal.selected.value], [20])
modal.selected.value = [21]
assert.equal(album.thumbnail_photo_id, 20, 'Unsaved choices do not change the album')
await modal.save()
assert.deepEqual(writes[0], { url: '/albums/7/cover', payload: { thumbnail_photo_id: 21 } })
assert.equal(events[0][0], 'saved')
assert.equal(events[0][1].thumbnail_photo_id, 21)
assert.equal(events[1][0], 'close')
modal.selected.value = []
await modal.save()
assert.equal(writes[1].payload.thumbnail_photo_id, null)
openWatcher(true)
assert.deepEqual([...modal.selected.value], [20], 'Reopening discards unsaved choices')

const adminSource = source('../src/views/AlbumsView.vue')
const adminWrites = []
const adminDeps = {
  ref, computed, reactive, onMounted: () => {}, useToastStore: () => ({ error: message => assert.fail(message), success: () => {} }),
  formatBytes: () => '', apiError: error => error.message,
  api: {
    get: async url => ({ data: url === '/albums' ? [] : {} }),
    patch: async (url, payload) => adminWrites.push({ url, payload }),
    post: async (url, payload) => adminWrites.push({ url, payload }),
  },
}
const admin = new Function(...Object.keys(adminDeps), `${script(adminSource)}\nreturn { openEdit, openCreate, form, save }`)(...Object.values(adminDeps))
admin.openEdit(album)
assert.deepEqual([...admin.form.thumbnailPhotoIds], [20])
admin.form.thumbnailPhotoIds = [21]
await admin.save()
assert.equal(adminWrites[0].payload.thumbnail_photo_id, 21)
admin.openCreate()
assert.deepEqual([...admin.form.thumbnailPhotoIds], [])
admin.form.name = 'New album'
await admin.save()
assert.equal('thumbnail_photo_id' in adminWrites[1].payload, false)
const albumView = source('../src/views/AlbumView.vue')
assert.match(albumView, /<button v-if="canEdit"[^>]+@click="albumCoverOpen = true"/)
assert.match(albumView, /<AlbumCoverModal v-if="album && canEdit"/)
console.log('PASS: album-scoped single-cover picker, replace/reset, save/cancel isolation, admin editing and member access.')
