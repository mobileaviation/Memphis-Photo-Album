// Some mobile/private browser contexts deny localStorage entirely.
// Keep the current session usable in memory instead of crashing at startup.
const memory = new Map()

export const storage = {
  getItem(key) {
    if (memory.has(key)) return memory.get(key)
    try { return window.localStorage.getItem(key) }
    catch { return memory.get(key) ?? null }
  },
  setItem(key, value) {
    try { window.localStorage.setItem(key, String(value)); memory.delete(key) }
    catch { memory.set(key, String(value)) }
  },
  removeItem(key) {
    try { window.localStorage.removeItem(key); memory.delete(key) }
    catch { memory.set(key, null) }
  },
}
