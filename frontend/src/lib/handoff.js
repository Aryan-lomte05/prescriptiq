// In-memory hand-off between screens for things that can't go in a URL
// (a photo picked on Home and read on Check). Cleared as soon as it's taken.
export const handOff = { photo: null }

export function takePhoto() {
  const f = handOff.photo
  handOff.photo = null
  return f
}
