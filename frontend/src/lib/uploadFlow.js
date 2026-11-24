export function useDirectMobilePicker(
  nav = typeof navigator === 'undefined' ? {} : navigator,
  media = typeof window === 'undefined' ? undefined : window.matchMedia?.bind(window),
) {
  if (nav.userAgentData?.mobile) return true
  if (/Android|iPhone|iPad|iPod/i.test(nav.userAgent || '')) return true
  if (nav.platform === 'MacIntel' && nav.maxTouchPoints > 1) return true
  return typeof media === 'function' && media('(pointer: coarse) and (max-width: 1024px)').matches
}

export function captureUploadDestination(albumId, categoryId, categories = []) {
  const category = Number(categoryId)
  const id = Number.isSafeInteger(category) && category > 0 ? category : null
  return {
    albumId: Number(albumId),
    categoryId: id,
    categoryName: categories.find(item => Number(item.id) === id)?.name || '',
  }
}
