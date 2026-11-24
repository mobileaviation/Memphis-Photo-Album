import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import './styles.css'
import './themes.css'
import './lib/themes'
import { t } from './i18n'

const app = createApp(App)
app.config.globalProperties.$t = t
router.onError((error) => {
  window.memphisRecovery?.show(error.message)
})
app.use(createPinia())
app.use(router)
app.mount('#app')
router.isReady().then(() => window.memphisRecovery?.ready()).catch((error) => {
  window.memphisRecovery?.show(error.message)
})
