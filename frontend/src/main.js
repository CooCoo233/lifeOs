import { createApp } from 'vue'
import App from './App.vue'
import { router } from './router'
import { pinia, useTasksStore } from './stores'
import { useAuthStore } from './stores/auth'
import { useOperationRecovery } from './stores/operationRecovery'
import { setApiSessionProvider } from './utils/apiClient'
import { f3Mode } from './config/api'
import { installIconSymbols } from './assets/icons'
import 'ant-design-vue/dist/reset.css'
import './assets/styles/index.css'

installIconSymbols()
const auth = useAuthStore(pinia)
setApiSessionProvider(auth.getRequestSession)
if (f3Mode === 'legacy') useTasksStore(pinia)
else useOperationRecovery(pinia)
createApp(App).use(pinia).use(router).mount('#app')
