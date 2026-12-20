import { h } from 'vue'
import DefaultTheme from 'vitepress/theme'
import practiceScreenshot from '../../release/screenshots/02-practice-feedback.png'
import './style.css'

export default {
  extends: DefaultTheme,
  Layout() {
    return h(DefaultTheme.Layout, null, {
      'home-hero-image': () => h('img', {
        class: 'image-src',
        src: practiceScreenshot,
        alt: 'Practice mode displaying correct and incorrect choices, explanations and question navigation.',
        width: 850,
        height: 745,
      }),
    })
  },
}
