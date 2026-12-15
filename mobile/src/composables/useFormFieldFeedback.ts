import { nextTick, ref, useId } from 'vue'

type FieldErrors<Field extends string> = Partial<Record<Field, string>>

// Hold the first two extremes briefly so the displacement is visible at normal frame rates.
const shakeFrames: Keyframe[] = [
  { transform: 'translateX(0)', offset: 0 },
  { transform: 'translateX(-4px)', offset: 0.12 },
  { transform: 'translateX(-4px)', offset: 0.25 },
  { transform: 'translateX(4px)', offset: 0.39 },
  { transform: 'translateX(4px)', offset: 0.52 },
  { transform: 'translateX(-3px)', offset: 0.68 },
  { transform: 'translateX(2px)', offset: 0.83 },
  { transform: 'translateX(0)', offset: 1 },
]

export function useFormFieldFeedback<Field extends string>() {
  const uid = useId()
  const errors = ref<FieldErrors<Field>>({})
  const animations = new WeakMap<HTMLElement, Animation>()
  const invalidInputs = new Set<Field>()
  const id = (field: Field) => `${uid}-${field}`
  const clear = (field: Field) => { delete errors.value[field] }
  const isInputInvalid = (field: Field) => invalidInputs.has(field)

  function inputValidity(field: Field, invalid: boolean) {
    if (invalid) invalidInputs.add(field)
    else {
      invalidInputs.delete(field)
      clear(field)
    }
  }

  function reset() {
    invalidInputs.clear()
    errors.value = {}
  }

  function show(next: FieldErrors<Field>) {
    errors.value = next
    const fields = Object.keys(next) as Field[]
    void nextTick(() => {
      const inputs = fields.flatMap(field => document.getElementById(id(field)) ?? [])
      inputs[0]?.focus()
      const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
      for (const input of inputs) {
        const control = input.closest<HTMLElement>('.ant-picker, .ant-input-number, .ant-input-affix-wrapper, .ant-select') ?? input
        animations.get(control)?.cancel()
        if (!reduced) animations.set(control, control.animate(shakeFrames, { duration: 200, easing: 'linear' }))
      }
    })
  }

  return { id, errors, clear, show, inputValidity, isInputInvalid, reset }
}
