import assert from 'node:assert/strict'
import { importIsActive, selectedPiwigoCategories } from '../src/lib/piwigo.js'

const categories = [{ id: 1, parent_id: null }, { id: 2, parent_id: 1 }, { id: 3, parent_id: 2 }, { id: 4, parent_id: null }]
assert.deepEqual(selectedPiwigoCategories(categories, [1], true).sort(), [1, 2, 3])
assert.deepEqual(selectedPiwigoCategories(categories, [1, 2], true).sort(), [1, 2, 3])
assert.deepEqual(selectedPiwigoCategories(categories, [2, 4], false).sort(), [2, 4])
assert.deepEqual(selectedPiwigoCategories(categories, [999], true), [])
assert.equal(importIsActive({ status: 'running' }), true)
assert.equal(importIsActive({ status: 'queued' }), true)
assert.equal(importIsActive({ status: 'completed_with_errors' }), false)
assert.equal(importIsActive(null), false)
console.log('PASS: multiple Piwigo categories, optional descendants, overlap deduplication and import status.')
