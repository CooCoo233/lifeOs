import { nextTick, reactive } from 'vue'
import { useFormFieldFeedback } from '@/composables/useFormFieldFeedback'
import { isOrderedFormDateRange } from '@/composables/useFormSubmission'
import { isValidDateString } from '@/utils/date'

type Field = 'name' | 'description' | 'start' | 'end' | 'position'
type DateField = 'start' | 'end'
type Errors = Partial<Record<Field, string>>

export function usePlanningFieldFeedback() {
  const feedback = useFormFieldFeedback<Field>()
  const { errors, clear } = feedback
  const malformed = reactive({ start: false, end: false })

  function dateErrors(start: string, end: string, options: {
    startRequired: boolean; orderedFrom?: string; endLabel: string
  }): Errors {
    const invalidStart = malformed.start || ((options.startRequired || Boolean(start)) && !isValidDateString(start))
    const invalidEnd = malformed.end || (Boolean(end) && !isValidDateString(end))
    const reversed = !invalidStart && options.orderedFrom && end && !isOrderedFormDateRange(options.orderedFrom, end)
    return {
      ...(invalidStart && { start: '请输入有效的开始日期。' }),
      ...(invalidEnd ? { end: `请输入有效的${options.endLabel}。` }
        : reversed ? { end: `${options.endLabel}不得早于开始日期。` } : {}),
    }
  }

  function refreshDates(validate: () => Errors) {
    const current = validate()
    for (const field of ['start', 'end'] as const) {
      if (!errors.value[field]) continue
      if (current[field]) errors.value[field] = current[field]
      else clear(field)
    }
  }

  function dateInput(field: DateField, invalid: boolean, validate: () => Errors) {
    malformed[field] = invalid
    // Picker selection and the updated draft are rendered together.
    void nextTick(() => refreshDates(validate))
  }

  function reset() {
    errors.value = {}
    malformed.start = false
    malformed.end = false
  }

  return { ...feedback, dateErrors, refreshDates, dateInput, reset }
}
