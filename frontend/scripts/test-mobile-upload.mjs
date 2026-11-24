import assert from 'node:assert/strict'
import { captureUploadDestination, useDirectMobilePicker } from '../src/lib/uploadFlow.js'

const desktop = { userAgent: 'Mozilla/5.0 Windows NT 10.0', platform: 'Win32', maxTouchPoints: 0 }
const finePointer = () => ({ matches: false })
assert.equal(useDirectMobilePicker(desktop, finePointer), false)
for (const device of [
  { userAgent: 'Mozilla/5.0 iPhone Mobile Safari' },
  { userAgent: 'Mozilla/5.0 Android Chrome' },
  { userAgent: 'Mozilla/5.0 iPad Safari' },
  { userAgent: 'Mozilla/5.0 Macintosh Safari', platform: 'MacIntel', maxTouchPoints: 5 },
  { userAgentData: { mobile: true } },
]) assert.equal(useDirectMobilePicker(device, finePointer), true)
assert.equal(useDirectMobilePicker(desktop, () => ({ matches: true })), true)
assert.equal(useDirectMobilePicker({}, null), false)

const categories = [{ id: 12, name: 'Selected category' }, { id: 13, name: 'Other category' }]
const snapshot = captureUploadDestination('3', '12', categories)
assert.deepEqual(snapshot, { albumId: 3, categoryId: 12, categoryName: 'Selected category' })
categories[0].name = 'Changed later'
assert.equal(snapshot.categoryName, 'Selected category', 'Picker destination must not drift during selection/upload')
assert.equal(snapshot.categoryId, 12)
for (const root of [null, undefined, '', 'root']) {
  assert.equal(captureUploadDestination(3, root, categories).categoryId, null)
}
assert.equal(captureUploadDestination(3, 13, categories).categoryName, 'Other category')
console.log('PASS: direct mobile/tablet picking, desktop fallback, captured category/album, and album-root uploads.')
