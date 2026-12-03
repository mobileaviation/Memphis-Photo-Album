import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { ref, reactive } from 'vue'

const albums = readFileSync(new URL('../src/views/AlbumsView.vue', import.meta.url), 'utf8')
const recentLink = albums.match(/<RouterLink\s+v-for="photo in stats.recent"[\s\S]*?:to="([^"]+)"/)
assert.ok(recentLink, 'Recently added photos must have a direct link')
const photo = { id: 123, album_id: 7 }
const target = new Function('photo', `return (${recentLink[1]})`)(photo)
assert.deepEqual(target, { name: 'album', params: { id: 7 }, query: { photo: 123 } })

const album = readFileSync(new URL('../src/views/AlbumView.vue', import.meta.url), 'utf8')
const openLinkedPhoto = album.match(/async function openLinkedPhoto\(\) \{[\s\S]*?\n\}/)[0]
const closeLightbox = album.match(/function closeLightbox\(\) \{[\s\S]*?\n\}/)[0]
const linkedPhoto = ref(null)
const lightbox = reactive({ open: false, index: 5 })
const route = { query: target.query }
const requests = []
const replacements = []
const deps = {
  route, linkedPhoto, lightbox, albumId: ref(7),
  api: { get: async url => { requests.push(url); return { data: { ...photo, category_id: 42 } } } },
  router: { replace: value => replacements.push(value) },
  toast: { error: message => assert.fail(message) }, apiError: error => error.message,
  fetchPhotos: () => assert.fail('Closing an unchanged photo should not reload'),
}
const viewer = new Function(...Object.keys(deps), `let linkedRequestSeq = 0; let refreshAfterLightbox = false;\n${openLinkedPhoto}\n${closeLightbox}\nreturn { openLinkedPhoto, closeLightbox }`)(...Object.values(deps))
await viewer.openLinkedPhoto()
assert.deepEqual(requests, ['/photos/123'])
assert.equal(linkedPhoto.value.id, 123, 'Open the clicked photo even outside the loaded category/page')
assert.equal(lightbox.open, true)
assert.equal(lightbox.index, 0)
viewer.closeLightbox()
assert.equal(lightbox.open, false)
assert.equal(linkedPhoto.value, null)
assert.equal(replacements[0].query.photo, undefined, 'Closing removes the photo deep link')
console.log('PASS: recently added links open the exact photo directly and close cleanly.')
