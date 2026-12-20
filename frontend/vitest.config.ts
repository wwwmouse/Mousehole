import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

/**
 * Unit & component tests: Vitest defaults to `node` so pure utility /
 * composable tests remain fast; component mount tests opt into `happy-dom`
 * per file with `// @vitest-environment happy-dom`.
 */
export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  test: {
    environment: 'node',
    include: ['tests/unit/**/*.spec.ts'],
    restoreMocks: true,
  },
})
