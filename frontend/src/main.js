import { createApp } from 'vue'
import App from './App.vue'
import { router } from './router'
import { pinia } from './stores'
import { installIconSymbols } from './assets/icons'
import 'ant-design-vue/dist/reset.css'
import './assets/styles/index.css'

installIconSymbols()
createApp(App).use(pinia).use(router).mount('#app')
