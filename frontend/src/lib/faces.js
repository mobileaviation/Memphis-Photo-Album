export function faceReviewParams({ albumId, photoIds = [], categoryId = null, uncategorized = false, page = 1, personId = null }) {
  const params = new URLSearchParams({ album_id: String(albumId), page: String(page) })
  for (const id of photoIds) params.append('photo_ids', String(id))
  if (categoryId) params.set('category_id', String(categoryId))
  if (uncategorized) params.set('uncategorized', 'true')
  if (personId) params.set('person_id', String(personId))
  if (photoIds.length !== 1 && !personId) params.set('unassigned', 'true')
  return params
}

export function scansPending(scans = {}) {
  return (scans.queued || 0) + (scans.running || 0)
}
