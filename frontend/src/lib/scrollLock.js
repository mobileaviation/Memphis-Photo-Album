const locks = new Set()

export function lockScroll(owner) {
  locks.add(owner)
  document.body.classList.add('modal-open')
}

export function unlockScroll(owner) {
  locks.delete(owner)
  if (!locks.size) document.body.classList.remove('modal-open')
}
