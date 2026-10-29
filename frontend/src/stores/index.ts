import { createPinia } from 'pinia'

export const pinia = createPinia()

export { useAppStore } from './app'
export { useHabitsStore } from './habits'
export { usePlansStore } from './plans'
export { useTasksStore } from './tasks'