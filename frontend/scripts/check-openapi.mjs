import { spawnSync } from 'node:child_process'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = dirname(fileURLToPath(import.meta.url))
const frontendDir = resolve(__dirname, '..')
const schemaPath = join(frontendDir, 'src', 'api', 'openapi.json')
const targetPath = join(frontendDir, 'src', 'api', 'openapi.generated.ts')

const tempDir = mkdtempSync(join(tmpdir(), 'mousehole-openapi-'))
const tempOutput = join(tempDir, 'openapi.generated.ts')

try {
  const cliPath = join(frontendDir, 'node_modules', 'openapi-typescript', 'bin', 'cli.js')
  const result = spawnSync(process.execPath, [cliPath, schemaPath, '-o', tempOutput], {
    cwd: frontendDir,
    encoding: 'utf8',
  })
  if (result.status !== 0) {
    process.stderr.write(result.stderr || result.stdout || 'openapi-typescript 执行失败\n')
    process.exit(result.status ?? 1)
  }

  let actual
  try {
    actual = readFileSync(targetPath, 'utf8').replace(/\r\n/g, '\n')
  } catch {
    console.error(`缺少 ${targetPath}，请先运行 npm run api:gen`)
    process.exit(1)
  }

  const expected = readFileSync(tempOutput, 'utf8').replace(/\r\n/g, '\n')
  if (actual !== expected) {
    console.error('openapi.generated.ts 与 openapi.json 不一致，请运行 npm run api:gen 更新。')
    process.exit(1)
  }
  console.log('OK: openapi.generated.ts 与 openapi.json 一致')
} finally {
  rmSync(tempDir, { recursive: true, force: true })
}
