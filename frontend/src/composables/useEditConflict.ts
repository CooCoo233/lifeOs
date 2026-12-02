import { computed } from 'vue'

type FieldValue = string | number | null
type EditFields = Record<string, FieldValue>
export type EditFieldConflict = { field: string; mine: FieldValue; server: FieldValue }

export function editFieldChanges<T extends EditFields>(original: T, draft: T): Partial<T> {
  const changes: Partial<T> = {}
  for (const field of Object.keys(original) as (keyof T)[]) {
    if (draft[field] !== original[field]) changes[field] = draft[field]
  }
  return changes
}

/** Keep the reviewed server data as the next baseline, even when retaining local conflict values. */
export function useEditConflict<T extends EditFields>(original: () => T | undefined, draft: T, latest: () => T | undefined) {
  const review = computed(() => {
    const base = original()
    const server = latest()
    if (!base || !server) return
    const mine = editFieldChanges(base, draft)
    const theirs = editFieldChanges(base, server)
    const conflicts: EditFieldConflict[] = []
    const merged = { ...server, ...mine }
    for (const field of Object.keys(mine) as (keyof T)[]) {
      if (Object.hasOwn(theirs, field) && draft[field] !== server[field]) {
        conflicts.push({ field: String(field), mine: draft[field], server: server[field] })
      }
    }
    return { merged, server, conflicts }
  })

  function apply(choice?: 'mine' | 'server') {
    const current = review.value
    if (!current || (current.conflicts.length && !choice)) return false
    const merged = { ...current.merged }
    if (choice === 'server') {
      for (const { field } of current.conflicts) merged[field as keyof T] = current.server[field as keyof T]
    }
    Object.assign(draft, merged)
    return true
  }

  return { conflicts: computed(() => review.value?.conflicts ?? []), apply }
}
