import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { computed, reactive, ref } from 'vue'

function script(name) {
  return readFileSync(new URL(`../src/components/${name}.vue`, import.meta.url), 'utf8')
    .match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm, '')
}
const props = reactive({ modelValue: [], albumId: '4', categoryId: 7, maxSelection: 3, disabled: false })
const requests = []
let onUnmount
let fail = false
const deps = {
  ref, defineProps: () => props,
  defineEmits: () => (event, ids) => { assert.equal(event, 'update:modelValue'); props.modelValue = ids },
  onBeforeUnmount: fn => { onUnmount = fn }, apiError: error => error.message,
  api: { get: async (url, options) => {
    requests.push({ url, ...options })
    if (fail) throw new Error('Try again')
    return { data: { items: [{ id: 21, title: 'Beach' }], page: options.params.page, pages: 3 } }
  } },
}
const picker = new Function(...Object.keys(deps), `${script('CategoryThumbnailPicker')}\nreturn { toggle, reset, expand, load, photos, search, page, pages, loading, error }`)(...Object.values(deps))
assert.equal(requests.length, 0, 'Do not load photos until the picker is opened')
picker.toggle(21)
picker.toggle(22)
picker.toggle(23)
picker.toggle(24)
assert.deepEqual([...props.modelValue], [21, 22, 23], 'Choose at most three thumbnails in order')
picker.toggle(22)
picker.toggle(24)
assert.deepEqual([...props.modelValue], [21, 23, 24])
props.disabled = true
picker.reset()
picker.toggle(21)
assert.deepEqual([...props.modelValue], [21, 23, 24], 'Do not modify selection while saving')
props.disabled = false
picker.reset()
assert.deepEqual([...props.modelValue], [], 'Empty means automatic previews')
picker.search.value = ' beach '
await picker.load(2)
assert.deepEqual(requests[0], { url: '/photos', params: {
  album_id: 4, category_id: 7, include_descendants: true, page: 2, page_size: 24, sort: 'rating', q: 'beach',
} })
assert.equal(picker.page.value, 2)
assert.equal(picker.pages.value, 3)
assert.equal(picker.photos.value[0].id, 21)
fail = true
await picker.load()
assert.equal(picker.error.value, 'Try again')
assert.equal(picker.loading.value, false)
fail = false
// An unmounted picker must ignore late network responses.
const pending = picker.load(3)
onUnmount()
await pending
assert.equal(picker.page.value, 2)

const category = { id: 7, name: 'Trips', thumbnail_photo_ids: [22, 21] }
const modalProps = reactive({ open: true, albumId: 4, category, parentId: null })
let openWatcher
const writes = []
const modalDeps = {
  ref, reactive, computed, defineProps: () => modalProps,
  defineEmits: () => () => {}, watch: (source, callback) => { openWatcher = callback },
  useToastStore: () => ({ success: () => {}, error: message => assert.fail(message) }),
  apiError: error => error.message,
  api: {
    patch: async (url, payload) => writes.push({ url, payload }),
    post: async (url, payload) => writes.push({ url, payload }),
  },
}
const modal = new Function(...Object.keys(modalDeps), `${script('CategoryModal')}\nreturn { form, save }`)(...Object.values(modalDeps))
openWatcher(true)
assert.deepEqual([...modal.form.thumbnailPhotoIds], [22, 21], 'Restore the saved thumbnail order')
modal.form.thumbnailPhotoIds = [21]
assert.deepEqual(category.thumbnail_photo_ids, [22, 21], 'Unsaved edits must not change the category card')
await modal.save()
assert.equal(writes[0].url, '/categories/7')
assert.deepEqual(writes[0].payload.thumbnail_photo_ids, [21])
modal.form.thumbnailPhotoIds = []
await modal.save()
assert.deepEqual(writes[1].payload.thumbnail_photo_ids, [], 'Persist reset to automatic')
modalProps.category = null
openWatcher(true)
await Promise.resolve()
modal.form.name = 'New category'
await modal.save()
assert.equal(writes[2].url, '/categories')
assert.equal(writes[2].payload.album_id, 4)
assert.equal('thumbnail_photo_ids' in writes[2].payload, false)
console.log('PASS: category thumbnail selection, order/limit, reset, paginated subtree browsing, save/cancel isolation and request cleanup.')
