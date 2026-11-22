import { ref } from 'vue'
import { defineStore } from 'pinia'

let counter = 0

export const useToastStore = defineStore('toast', () => {
  const items = ref([])

  function remove(id) {
    items.value = items.value.filter((item) => item.id !== id)
  }

  function push(message, type = 'info', timeout = 4200) {
    const id = ++counter
    items.value.push({ id, message, type })
    if (timeout > 0) {
      window.setTimeout(() => remove(id), timeout)
    }
    return id
  }

  const success = (message) => push(message, 'success')
  const error = (message) => push(message, 'error', 6000)
  const info = (message) => push(message, 'info')

  return { items, push, remove, success, error, info }
})
