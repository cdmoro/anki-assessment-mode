import { defineConfig } from 'vitepress'

const requestedBase = process.env.DOCS_BASE?.trim() || '/'
const base = '/' + requestedBase.split('/').filter(Boolean).join('/') + (requestedBase.replaceAll('/', '') ? '/' : '')

const sidebar = [
  {
    text: 'Getting started',
    items: [
      { text: 'Overview & installation', link: '/guide/getting-started' },
      { text: 'Assessment setup', link: '/guide/assessment-settings' },
      { text: 'Practice mode', link: '/guide/practice-mode' },
      { text: 'Exam mode', link: '/guide/exam-mode' },
      { text: 'Results & review', link: '/guide/results' },
    ],
  },
  {
    text: 'Question types',
    items: [
      { text: 'Multiple choice', link: '/question-types/multiple-choice' },
      { text: 'Open questions', link: '/question-types/open-questions' },
      { text: 'Generated multiple choice', link: '/question-types/generated-multiple-choice' },
      { text: 'Field mapping', link: '/question-types/field-mapping' },
      { text: 'Progressive hints', link: '/question-types/hints' },
    ],
  },
  {
    text: 'Manage assessments',
    items: [
      { text: 'Presets & settings', link: '/management/presets' },
      { text: 'Assessment history', link: '/management/assessment-history' },
      { text: 'Unfinished assessments', link: '/management/unfinished-assessments' },
      { text: 'Excluded questions', link: '/management/excluded-questions' },
    ],
  },
  {
    text: 'Reference',
    items: [
      { text: 'Keyboard shortcuts', link: '/reference/keyboard-shortcuts' },
      { text: 'Data & privacy', link: '/reference/data-storage' },
      { text: 'Compatibility & limitations', link: '/reference/limitations' },
      { text: 'FAQ', link: '/faq' },
      { text: 'Development', link: '/development' },
    ],
  },
]

export default defineConfig({
  lang: 'en-GB',
  title: 'Assessment Mode for Anki',
  description: 'Turn your Anki decks into practice tests and mock exams.',
  base,
  srcExclude: ['release/**'],
  appearance: true,
  head: [['meta', { name: 'theme-color', content: '#315dcc' }]],
  themeConfig: {
    siteTitle: 'Assessment Mode',
    nav: [
      { text: 'Guide', link: '/guide/getting-started', activeMatch: '^/guide/' },
      { text: 'Question types', link: '/question-types/multiple-choice', activeMatch: '^/question-types/' },
      { text: 'Screenshots', link: '/screenshots' },
      { text: 'FAQ', link: '/faq' },
    ],
    sidebar,
    socialLinks: [{ icon: 'github', link: 'https://github.com/cdmoro/anki-assessment-mode' }],
    search: { provider: 'local' },
    outline: [2, 3],
    footer: {
      message: 'An independent add-on for Anki Desktop.',
    },
  },
})
