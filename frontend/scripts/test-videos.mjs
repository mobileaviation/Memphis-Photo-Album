import assert from 'node:assert/strict'
import { uploadKind } from '../src/lib/livePhotos.js'
import { formatDuration } from '../src/lib/format.js'

for (const extension of ['MP4', 'MOV', 'M4V', 'WEBM', 'MKV', 'AVI']) {
  assert.equal(uploadKind({ name: `clip.${extension}`, type: '' }), 'motion')
}
assert.equal(uploadKind({ name: 'playlist.m3u8', type: 'application/x-mpegURL' }), null)
assert.equal(formatDuration(65.1), '1:05')
assert.equal(formatDuration(3605), '1:00:05')
assert.equal(formatDuration(null), '')
console.log('PASS: supported video selection, unsafe playlist rejection and video-duration display.')
