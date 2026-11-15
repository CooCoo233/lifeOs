import { createApp } from 'vue'
import App from './App.vue'
import { router } from './router'
import { pinia, useTasksStore } from './stores'
import { useAuthStore } from './stores/auth'
import { setApiSessionProvider } from './utils/apiClient'
import { installIconSymbols } from './assets/icons'
import 'ant-design-vue/dist/reset.css'
import './assets/styles/index.css'

installIconSymbols()
const auth = useAuthStore(pinia)
setApiSessionProvider(auth.getRequestSession)
useTasksStore(pinia)
createApp(App).use(pinia).use(router).mount('#app')
