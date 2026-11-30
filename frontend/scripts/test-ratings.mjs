import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { computed, reactive, ref } from 'vue'

function setup(file, dependencies, exports) {
  const source = readFileSync(new URL(`../src/${file}`, import.meta.url), 'utf8')
  const script = source.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm, '')
  return new Function(...Object.keys(dependencies), `${script}\nreturn { ${exports.join(', ')} }`)(...Object.values(dependencies))
}

const starEmits = []
const starProps = reactive({ modelValue: 3, editable: true, size: 24 })
const star = setup('components/StarRating.vue', {
  computed,
  defineProps: () => starProps,
  defineEmits: () => (event, value) => starEmits.push([event, value]),
  t: (key, vars) => (vars ? key.replace('{rating}', vars.rating) : key),
}, ['rating', 'label', 'choose'])

assert.equal(star.rating.value, 3)
assert.equal(star.label.value, 'Rated 3 of 5 stars')
star.choose(4)
assert.deepEqual(starEmits.pop(), ['update:modelValue', 4])
star.choose(3)
assert.deepEqual(starEmits.pop(), ['update:modelValue', 0], 'Choosing the active star clears the rating')
starProps.modelValue = 9
assert.equal(star.rating.value, 5, 'Ratings are capped at five stars')
starProps.modelValue = -2
assert.equal(star.rating.value, 0)
assert.equal(star.label.value, 'Not rated yet')
starProps.editable = false
star.choose(2)
assert.equal(starEmits.length, 0, 'Read-only ratings cannot be changed')

const patches = []
const notifications = []
const events = []
const modalProps = {
  open: true,
  photo: {
    id: 7, rating: 2, title: 'Sunset', description: '', tags: '', category_id: null,
    taken_at: null, is_video: false, original_name: 'sunset.jpg', size_bytes: 100,
    width: 100, height: 100, created_at: null, uploader_name: 'Mia',
  },
  categories: [],
}
const modal = setup('components/PhotoEditModal.vue', {
  ref, computed, reactive, watch: () => {},
  defineProps: () => modalProps,
  defineEmits: () => (...args) => events.push(args),
  api: {
    patch: async (url, body) => {
      patches.push({ url, body })
      return { data: { ...modalProps.photo, ...body } }
    },
  },
  apiError: error => error.message,
  useToastStore: () => ({
    success: message => notifications.push(message),
    error: message => notifications.push(message),
  }),
  formatBytes: () => '100 B',
  formatDate: () => '',
  formatDuration: () => '',
}, ['form', 'isOpen', 'save'])

assert.equal(modal.isOpen.value, true)
modal.form.title = 'Golden hour'
modal.form.rating = 4
await modal.save()
assert.deepEqual(patches[0], {
  url: '/photos/7',
  body: {
    title: 'Golden hour', description: null, tags: null, category_id: null,
    taken_at: null, rating: 4,
  },
})
assert.ok(events.some(([event]) => event === 'saved'))
assert.equal(notifications[0], 'Photo details saved.')

modal.form.rating = 0
await modal.save()
assert.equal(patches[1].body.rating, 0, 'Clearing a rating sends zero')

console.log('PASS: five-star limits, clearing a rating, read-only stars and rating persistence.')
