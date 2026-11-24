import assert from 'node:assert/strict'
import { uploadKind } from '../src/lib/livePhotos.js'

assert.equal(uploadKind({ name: 'IMG_1234.HEIC', type: '' }), 'image')
assert.equal(uploadKind({ name: 'IMG_1234.HEIF', type: 'application/octet-stream' }), 'image')
assert.equal(uploadKind({ name: 'IMG_1234.MOV', type: 'video/quicktime' }), 'motion')
assert.equal(uploadKind({ name: 'IMG_1234.mp4', type: '' }), 'motion')
assert.equal(uploadKind({ name: 'test.jpg', type: 'image/jpeg' }), 'image')
assert.equal(uploadKind({ name: 'unknown', type: 'image/png' }), 'image')
assert.equal(uploadKind({ name: 'test.txt', type: 'text/plain' }), null)
console.log('PASS: HEIC/HEIF stills and Live Photo motion sidecars are selectable.')
