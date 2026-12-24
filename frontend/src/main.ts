import { createApp } from 'vue'
import { createPinia } from 'pinia'

import '@fontsource-variable/inter'
import '@fontsource/instrument-serif/400.css'
import '@fontsource/instrument-serif/400-italic.css'
import '@fontsource-variable/jetbrains-mono'
import 'katex/dist/katex.min.css'

import App from './App.vue'
import router from './router'
import { vReveal } from './directives/reveal'
import { vStagger } from './directives/stagger'
import './styles/main.css'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.directive('reveal', vReveal)
app.directive('stagger', vStagger)
app.mount('#app')
