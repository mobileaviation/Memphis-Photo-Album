import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { computed, ref } from 'vue'

const source = readFileSync(new URL('../src/components/PhotoLocation.vue', import.meta.url), 'utf8')
const script = source.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm, '')
const props = { photo: { id: 1, latitude: 52.1, longitude: 5.1 } }
const deps = { computed, ref, watch: () => {}, defineProps: () => props, t: key => key, intlLocale: () => 'en' }
const map = new Function(...Object.keys(deps), `${script}\nreturn { tiles, openMap }`)(...Object.values(deps))
assert.deepEqual(map.tiles.value, [], 'Closed maps must not request tiles')
map.openMap()
assert.ok(map.tiles.value.length > 0 && map.tiles.value.length <= 9)
for (const tile of map.tiles.value) {
  assert.match(tile.url, /^https:\/\/tile\.openstreetmap\.org\/14\/\d+\/\d+\.png$/)
}
assert.match(source, /<img\b[^>]*referrerpolicy="origin"[\s\S]*?\/>/, 'Tiles explicitly send only the app origin as Referer')
assert.match(source, /https:\/\/www\.openstreetmap\.org\/copyright/, 'Keep visible OSM attribution')
const deploy = readFileSync(new URL('../../deploy/deploy-linux.sh', import.meta.url), 'utf8')
assert.doesNotMatch(deploy, /Referrer-Policy "same-origin"/)
assert.equal((deploy.match(/Referrer-Policy "strict-origin-when-cross-origin"/g) || []).length, 4)
assert.ok(!deploy.includes('\r'), 'Deployment script must retain LF line endings')
console.log('PASS: on-demand OSM tiles, origin-only referrers, attribution and deployment referrer policies.')
