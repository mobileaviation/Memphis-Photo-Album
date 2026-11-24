export function selectedPiwigoCategories(categories, selectedIds, includeChildren) {
  const known = new Set(categories.map(category => category.id))
  const result = new Set(selectedIds.map(Number).filter(id => known.has(id)))
  if (includeChildren) {
    const children = new Map()
    for (const category of categories) {
      const siblings = children.get(category.parent_id) || []
      siblings.push(category.id)
      children.set(category.parent_id, siblings)
    }
    const pending = [...result]
    while (pending.length) {
      for (const id of children.get(pending.pop()) || []) {
        if (!result.has(id)) { result.add(id); pending.push(id) }
      }
    }
  }
  return [...result]
}

export function importIsActive(job) {
  return job?.status === 'queued' || job?.status === 'running'
}
