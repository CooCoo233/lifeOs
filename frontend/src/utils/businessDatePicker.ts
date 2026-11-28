import dayjs from 'dayjs'
import utc from 'dayjs/plugin/utc'
import generatePicker from 'ant-design-vue/es/date-picker/generatePicker'
import calendar from 'ant-design-vue/es/vc-picker/generate/dayjs'
import { businessDate } from './date'

dayjs.extend(utc)

export const calendarValue = (date: string) => dayjs.utc(date, 'YYYY-MM-DD', true)

/** Give the existing Ant calendar a Beijing 'today' and date-only arithmetic. */
export const BusinessDatePicker = generatePicker({
  ...calendar,
  getNow: () => calendarValue(businessDate()),
  getFixedDate: date => dayjs.utc(date),
  locale: {
    ...calendar.locale,
    parse: (_locale, text, formats) => {
      for (const format of formats) {
        const date = dayjs.utc(text, format, true)
        if (date.isValid()) return date
      }
      return null
    },
  },
}).DatePicker
