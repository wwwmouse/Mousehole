import { ApiError, apiUrl, normaliseError, request } from './client'
import type {
  Artifact,
  ArtifactIndexItem,
  ArtifactRewriteResult,
  ArtifactSeries,
  ArtifactSeriesDetail,
  ChunkList,
  ConversationContext,
  CreateProjectPayload,
  CreateTaskPayload,
  DefaultModelInfo,
  FileChunk,
  FileContent,
  FileDetail,
  FileItem,
  FilePages,
  FileListQuery,
  IndexJob,
  LibrarySearchResult,
  McpPreset,
  McpServer,
  McpServerCreatePayload,
  McpServerUpdatePayload,
  McpTestResult,
  McpToolPolicy,
  ModelInfo,
  OcrJob,
  Project,
  ProjectFile,
  ProjectListQuery,
  Provider,
  ProviderCreatePayload,
  ProviderTemplate,
  ProviderTestResult,
  ProviderUpdate,
  RuntimeServicesConfig,
  RuntimeServicesUpdateResult,
  Skill,
  SkillFileInfo,
  StatsOverview,
  SkillPayload,
  SystemDiagnostics,
  Task,
  TaskFileContext,
  TaskFileMutationPayload,
  TaskListQuery,
  TaskMessages,
  ToolApprovalDecisionResult,
  UpdateProjectPayload,
  UpdateTaskPayload,
  UpdateWorkspacePayload,
  Workspace,
} from './types'

/* ---------------------------------- workspace --------------------------------- */

export function listWorkspaces(): Promise<Workspace[]> {
  return request<Workspace[]>('/workspaces')
}

export function getWorkspace(id: string): Promise<Workspace> {
  return request<Workspace>(`/workspaces/${encodeURIComponent(id)}`)
}

export function updateWorkspace(
  id: string,
  payload: UpdateWorkspacePayload,
): Promise<Workspace> {
  return request<Workspace>(`/workspaces/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    json: payload,
  })
}

/* ---------------------------------- project ---------------------------------- */

export function listProjects(query: ProjectListQuery = {}): Promise<Project[]> {
  return request<Project[]>('/projects', { query: { ...query } })
}

export function getProject(id: string): Promise<Project> {
  return request<Project>(`/projects/${encodeURIComponent(id)}`)
}

export function createProject(payload: CreateProjectPayload): Promise<Project> {
  return request<Project>('/projects', { method: 'POST', json: payload })
}

export function updateProject(
  id: string,
  payload: UpdateProjectPayload,
): Promise<Project> {
  return request<Project>(`/projects/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    json: payload,
  })
}

export function deleteProject(id: string): Promise<void> {
  return request<void>(`/projects/${encodeURIComponent(id)}`, { method: 'DELETE' })
}

export function listProjectFiles(projectId: string): Promise<ProjectFile[]> {
  return request<ProjectFile[]>(`/projects/${encodeURIComponent(projectId)}/files`)
}

export function addProjectFile(projectId: string, fileId: string): Promise<ProjectFile> {
  return request<ProjectFile>(`/projects/${encodeURIComponent(projectId)}/files`, {
    method: 'POST',
    json: { file_id: fileId },
  })
}

export function uploadProjectFile(
  projectId: string,
  file: File,
): Promise<ProjectFile> {
  const form = new FormData()
  form.append('file', file)
  return request<ProjectFile>(
    `/projects/${encodeURIComponent(projectId)}/files/upload`,
    { method: 'POST', form, timeoutMs: 180_000 },
  )
}

export function removeProjectFile(projectId: string, fileId: string): Promise<void> {
  return request<void>(
    `/projects/${encodeURIComponent(projectId)}/files/${encodeURIComponent(fileId)}`,
    { method: 'DELETE' },
  )
}

export function projectExportUrl(projectId: string): string {
  return apiUrl(`/projects/${encodeURIComponent(projectId)}/export`)
}

function parseContentDispositionFilename(
  header: string | null | undefined,
  fallback = 'project-export.zip',
): string {
  if (!header) return fallback
  const utf8Match = header.match(/filename\*\s*=\s*UTF-8'[^']*'([^;\r\n]+)/i)
  if (utf8Match?.[1]) {
    const raw = utf8Match[1].trim().replace(/^["']|["']$/g, '')
    try {
      const decoded = decodeURIComponent(raw).trim()
      if (decoded) return decoded
    } catch {
      if (raw) return raw
    }
  }
  const quotedMatch = header.match(/filename\s*=\s*"([^"\r\n]+)"/i)
  if (quotedMatch?.[1]?.trim()) return quotedMatch[1].trim()
  const plainMatch = header.match(/filename\s*=\s*([^;\r\n]+)/i)
  if (plainMatch?.[1]?.trim()) return plainMatch[1].trim()
  return fallback
}

export async function exportProjectArchive(
  projectId: string,
  options?: { signal?: AbortSignal; timeoutMs?: number },
): Promise<{ blob: Blob; filename: string }> {
  const timeoutMs = options?.timeoutMs ?? 180_000
  const externalSignal = options?.signal
  const controller = new AbortController()
  let timedOut = false
  const timer = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)

  const onExternalAbort = () => controller.abort()
  if (externalSignal) {
    if (externalSignal.aborted) controller.abort()
    else externalSignal.addEventListener('abort', onExternalAbort, { once: true })
  }

  let response: Response
  let errorText = ''
  let blob: Blob | null = null
  try {
    response = await fetch(projectExportUrl(projectId), {
      method: 'GET',
      signal: controller.signal,
    })
    if (!response.ok) {
      errorText = await response.text()
    } else {
      blob = await response.blob()
    }
  } catch {
    if (timedOut) {
      throw new ApiError('项目导出超时，请稍后重试', { code: 'timeout', status: 0 })
    }
    if (externalSignal?.aborted) {
      throw new ApiError('请求已取消', { code: 'aborted', status: 0 })
    }
    throw new ApiError('无法连接到服务器，请确认后端服务已启动', {
      code: 'network_error',
      status: 0,
    })
  } finally {
    clearTimeout(timer)
    if (externalSignal) externalSignal.removeEventListener('abort', onExternalAbort)
  }

  if (!response.ok) {
    let payload: unknown
    if (errorText) {
      try {
        payload = JSON.parse(errorText)
      } catch {
        payload = errorText
      }
    }
    const info = normaliseError(response.status, payload)
    throw new ApiError(info.message, {
      code: info.code,
      status: response.status,
      details: info.details,
    })
  }

  const disposition = response.headers?.get?.('Content-Disposition') ?? null
  const filename = parseContentDispositionFilename(disposition, 'project-export.zip')
  return {
    blob: blob ?? new Blob([], { type: 'application/zip' }),
    filename,
  }
}

/* ------------------------------------ task ----------------------------------- */

export function listTasks(query: TaskListQuery = {}): Promise<Task[]> {
  return request<Task[]>('/tasks', { query: { ...query } })
}

export function getTask(id: string): Promise<Task> {
  return request<Task>(`/tasks/${encodeURIComponent(id)}`)
}

export function createTask(payload: CreateTaskPayload): Promise<Task> {
  return request<Task>('/tasks', { method: 'POST', json: payload })
}

export function updateTask(id: string, payload: UpdateTaskPayload): Promise<Task> {
  return request<Task>(`/tasks/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    json: payload,
  })
}

export function deleteTask(id: string): Promise<void> {
  return request<void>(`/tasks/${encodeURIComponent(id)}`, { method: 'DELETE' })
}

export function getTaskFiles(taskId: string): Promise<TaskFileContext> {
  return request<TaskFileContext>(`/tasks/${encodeURIComponent(taskId)}/files`)
}

export function updateTaskFile(
  taskId: string,
  payload: TaskFileMutationPayload,
): Promise<unknown> {
  return request<unknown>(`/tasks/${encodeURIComponent(taskId)}/files`, {
    method: 'POST',
    json: payload,
  })
}

export function removeTaskFileOverride(taskId: string, fileId: string): Promise<void> {
  return request<void>(
    `/tasks/${encodeURIComponent(taskId)}/files/${encodeURIComponent(fileId)}`,
    { method: 'DELETE' },
  )
}

/* ---------------------------------- chat ------------------------------------- */

export function listTaskMessages(taskId: string): Promise<TaskMessages> {
  return request<TaskMessages>(`/tasks/${encodeURIComponent(taskId)}/messages`)
}

export function setConversationContext(
  taskId: string,
  cleared: boolean,
): Promise<ConversationContext> {
  return request<ConversationContext>(
    `/tasks/${encodeURIComponent(taskId)}/messages/context`,
    { method: 'PATCH', json: { cleared } },
  )
}

/* ---------------------------------- skills ----------------------------------- */

export function listSkills(): Promise<Skill[]> {
  return request<Skill[]>('/skills')
}

export function createSkill(payload: SkillPayload): Promise<Skill> {
  return request<Skill>('/skills', { method: 'POST', json: payload })
}

export function updateSkill(
  skillId: string,
  payload: Partial<SkillPayload>,
): Promise<Skill> {
  return request<Skill>(`/skills/${encodeURIComponent(skillId)}`, {
    method: 'PATCH',
    json: payload,
  })
}

export function deleteSkill(skillId: string): Promise<void> {
  return request<void>(`/skills/${encodeURIComponent(skillId)}`, {
    method: 'DELETE',
  })
}

export function listSkillFiles(skillId: string): Promise<SkillFileInfo[]> {
  return request<SkillFileInfo[]>(
    `/skills/${encodeURIComponent(skillId)}/files`,
  )
}

export function addSkillFile(
  skillId: string,
  fileId: string,
  path?: string,
): Promise<SkillFileInfo> {
  return request<SkillFileInfo>(`/skills/${encodeURIComponent(skillId)}/files`, {
    method: 'POST',
    json: { file_id: fileId, path: path ?? null },
  })
}

export function removeSkillFile(
  skillId: string,
  fileId: string,
): Promise<void> {
  return request<void>(
    `/skills/${encodeURIComponent(skillId)}/files/${encodeURIComponent(fileId)}`,
    { method: 'DELETE' },
  )
}

export function listTaskSkills(taskId: string): Promise<Skill[]> {
  return request<Skill[]>(`/tasks/${encodeURIComponent(taskId)}/skills`)
}

export function addTaskSkill(taskId: string, skillId: string): Promise<Skill> {
  return request<Skill>(`/tasks/${encodeURIComponent(taskId)}/skills`, {
    method: 'POST',
    json: { skill_id: skillId },
  })
}

export function removeTaskSkill(
  taskId: string,
  skillId: string,
): Promise<void> {
  return request<void>(
    `/tasks/${encodeURIComponent(taskId)}/skills/${encodeURIComponent(skillId)}`,
    { method: 'DELETE' },
  )
}

/* --------------------------------- artifacts ---------------------------------- */

export function listAllArtifacts(params?: {
  limit?: number
  offset?: number
}): Promise<ArtifactIndexItem[]> {
  return request<ArtifactIndexItem[]>('/artifacts', { query: params })
}

export function listArtifactSeries(taskId: string): Promise<ArtifactSeries[]> {
  return request<ArtifactSeries[]>(
    `/tasks/${encodeURIComponent(taskId)}/artifact-series`,
  )
}

export function listProjectArtifactSeries(
  projectId: string,
): Promise<ArtifactSeries[]> {
  return request<ArtifactSeries[]>(
    `/projects/${encodeURIComponent(projectId)}/artifact-series`,
  )
}

export function getArtifactSeries(
  seriesId: string,
): Promise<ArtifactSeriesDetail> {
  return request<ArtifactSeriesDetail>(
    `/artifact-series/${encodeURIComponent(seriesId)}`,
  )
}

export function renameArtifactSeries(
  seriesId: string,
  title: string,
): Promise<ArtifactSeries> {
  return request<ArtifactSeries>(
    `/artifact-series/${encodeURIComponent(seriesId)}`,
    { method: 'PATCH', json: { title } },
  )
}

export function createArtifactVersion(
  seriesId: string,
  payload: { content: string; title?: string; source_type?: 'manual' | 'chat' },
): Promise<Artifact> {
  return request<Artifact>(
    `/artifact-series/${encodeURIComponent(seriesId)}/versions`,
    { method: 'POST', json: payload },
  )
}

export function createArtifactFromMessage(
  taskId: string,
  payload: { message_id: string; title?: string; series_title?: string },
): Promise<Artifact> {
  return request<Artifact>(
    `/tasks/${encodeURIComponent(taskId)}/artifacts/from-message`,
    { method: 'POST', json: payload },
  )
}

export function artifactExportUrl(
  artifactId: string,
  format: 'docx' | 'md' = 'docx',
): string {
  return `/api/v1/artifacts/${encodeURIComponent(artifactId)}/export?format=${encodeURIComponent(format)}`
}

export function setCurrentArtifact(
  seriesId: string,
  artifactId: string,
): Promise<ArtifactSeries> {
  return request<ArtifactSeries>(
    `/artifact-series/${encodeURIComponent(seriesId)}/current`,
    { method: 'PUT', json: { artifact_id: artifactId } },
  )
}

export function rewriteArtifactSelection(
  artifactId: string,
  payload: {
    selected_text: string
    instruction: string
    selection_start?: number
    selection_end?: number
  },
): Promise<ArtifactRewriteResult> {
  return request<ArtifactRewriteResult>(
    `/artifacts/${encodeURIComponent(artifactId)}/rewrite`,
    { method: 'POST', json: payload, timeoutMs: 120_000 },
  )
}

export function getArtifact(artifactId: string): Promise<Artifact> {
  return request<Artifact>(`/artifacts/${encodeURIComponent(artifactId)}`)
}

export function deleteArtifact(artifactId: string): Promise<void> {
  return request<void>(`/artifacts/${encodeURIComponent(artifactId)}`, {
    method: 'DELETE',
  })
}

export function exportArtifactToLibrary(artifactId: string): Promise<FileItem> {
  return request<FileItem>(
    `/artifacts/${encodeURIComponent(artifactId)}/to-library`,
    { method: 'POST' },
  )
}

export function artifactDownloadUrl(artifactId: string): string {
  return `/api/v1/artifacts/${encodeURIComponent(artifactId)}/download`
}

export function fileRawUrl(fileId: string, page?: number): string {
  const base = `/api/v1/files/${encodeURIComponent(fileId)}/raw`
  return page && page > 0 ? `${base}#page=${page}` : base
}

export function startFileOcr(fileId: string): Promise<OcrJob> {
  return request<OcrJob>(`/files/${encodeURIComponent(fileId)}/ocr`, {
    method: 'POST',
  })
}

export function getFileOcr(fileId: string): Promise<OcrJob | null> {
  return request<OcrJob | null>(`/files/${encodeURIComponent(fileId)}/ocr`)
}

export function listFilePages(
  fileId: string,
  offset = 0,
  limit = 200,
): Promise<FilePages> {
  return request<FilePages>(`/files/${encodeURIComponent(fileId)}/pages`, {
    query: { offset, limit },
  })
}

export function startFileIndex(
  fileId: string,
  options?: { reparse?: boolean },
): Promise<IndexJob> {
  const query = options?.reparse ? '?reparse=true' : ''
  return request<IndexJob>(`/files/${encodeURIComponent(fileId)}/index${query}`, {
    method: 'POST',
  })
}

export function getFileIndex(fileId: string): Promise<IndexJob | null> {
  return request<IndexJob | null>(`/files/${encodeURIComponent(fileId)}/index`)
}

export function retryFileIndex(fileId: string): Promise<IndexJob> {
  return request<IndexJob>(`/files/${encodeURIComponent(fileId)}/index/retry`, {
    method: 'POST',
  })
}

export function cancelFileIndex(fileId: string): Promise<IndexJob> {
  return request<IndexJob>(`/files/${encodeURIComponent(fileId)}/index/cancel`, {
    method: 'POST',
  })
}

export function listActiveKnowledgeJobs(): Promise<IndexJob[]> {
  return request<IndexJob[]>('/knowledge/jobs/active')
}

/* --------------------------------- knowledge --------------------------------- */

export function listFileChunks(
  fileId: string,
  offset = 0,
  limit = 50,
  kind?: string,
): Promise<ChunkList> {
  return request<ChunkList>(`/files/${encodeURIComponent(fileId)}/chunks`, {
    query: { offset, limit, ...(kind ? { kind } : {}) },
  })
}

export function getFileChunk(
  fileId: string,
  chunkId: string,
): Promise<FileChunk> {
  return request<FileChunk>(
    `/files/${encodeURIComponent(fileId)}/chunks/${encodeURIComponent(chunkId)}`,
  )
}

export function updateFileChunk(
  fileId: string,
  chunkId: string,
  text: string,
): Promise<FileChunk> {
  return request<FileChunk>(
    `/files/${encodeURIComponent(fileId)}/chunks/${encodeURIComponent(chunkId)}`,
    { method: 'PATCH', json: { text } },
  )
}

export function createQaChunk(
  fileId: string,
  question: string,
  answer: string,
): Promise<FileChunk> {
  return request<FileChunk>(`/files/${encodeURIComponent(fileId)}/chunks`, {
    method: 'POST',
    json: { question, answer },
  })
}

export function deleteFileChunk(
  fileId: string,
  chunkId: string,
): Promise<void> {
  return request<void>(
    `/files/${encodeURIComponent(fileId)}/chunks/${encodeURIComponent(chunkId)}`,
    { method: 'DELETE' },
  )
}

/* ---------------------------------- stats ------------------------------------ */

export function getStatsOverview(days = 7): Promise<StatsOverview> {
  return request<StatsOverview>(`/stats/overview?days=${days}`)
}

/* --------------------------------- providers --------------------------------- */

export function listProviders(): Promise<Provider[]> {
  return request<Provider[]>('/providers')
}

export function updateProvider(name: string, payload: ProviderUpdate): Promise<Provider> {
  return request<Provider>(`/providers/${encodeURIComponent(name)}`, {
    method: 'PUT',
    json: payload,
  })
}

export function testProvider(name: string): Promise<ProviderTestResult> {
  return request<ProviderTestResult>(`/providers/${encodeURIComponent(name)}/test`, {
    method: 'POST',
    timeoutMs: 120_000,
  })
}

export function listModels(): Promise<ModelInfo[]> {
  return request<ModelInfo[]>('/models')
}

export function getDefaultModel(): Promise<DefaultModelInfo> {
  return request<DefaultModelInfo>('/models/default')
}

export function setDefaultModel(
  provider: string,
  model: string,
): Promise<DefaultModelInfo> {
  return request<DefaultModelInfo>('/models/default', {
    method: 'PUT',
    json: { provider, model },
  })
}

/* ------------------------------------ file ----------------------------------- */

export function listFiles(query: FileListQuery = {}): Promise<FileItem[]> {
  return request<FileItem[]>('/files', { query: { ...query } })
}

export function getFile(id: string): Promise<FileDetail> {
  return request<FileDetail>(`/files/${encodeURIComponent(id)}`)
}

export function uploadFile(file: File): Promise<FileItem> {
  const form = new FormData()
  form.append('file', file)
  return request<FileItem>('/files', { method: 'POST', form, timeoutMs: 180_000 })
}

export function importUrlFile(payload: {
  url: string
  title?: string
  project_id?: string
  task_id?: string
}): Promise<FileItem> {
  return request<FileItem>('/files/import-url', {
    method: 'POST',
    json: payload,
    timeoutMs: 120_000,
  })
}

export function uploadTaskTemporaryFile(
  taskId: string,
  file: File,
): Promise<FileItem> {
  const form = new FormData()
  form.append('file', file)
  return request<FileItem>(
    `/tasks/${encodeURIComponent(taskId)}/files/upload`,
    { method: 'POST', form, timeoutMs: 180_000 },
  )
}

export function getFileContent(
  id: string,
  maxChars = 20_000,
): Promise<FileContent> {
  return request<FileContent>(`/files/${encodeURIComponent(id)}/content`, {
    query: { max_chars: maxChars },
  })
}

export function deleteFile(id: string): Promise<void> {
  return request<void>(`/files/${encodeURIComponent(id)}`, { method: 'DELETE' })
}

/* ---------------------------------- mcp tools --------------------------------- */

export function listMcpPresets(): Promise<McpPreset[]> {
  return request<McpPreset[]>('/mcp/presets')
}

export function listMcpServers(): Promise<McpServer[]> {
  return request<McpServer[]>('/mcp/servers')
}

export function getMcpServer(serverId: string): Promise<McpServer> {
  return request<McpServer>(`/mcp/servers/${encodeURIComponent(serverId)}`)
}

export function createMcpServer(payload: McpServerCreatePayload): Promise<McpServer> {
  return request<McpServer>('/mcp/servers', { method: 'POST', json: payload })
}

export function updateMcpServer(
  serverId: string,
  payload: McpServerUpdatePayload,
): Promise<McpServer> {
  return request<McpServer>(`/mcp/servers/${encodeURIComponent(serverId)}`, {
    method: 'PATCH',
    json: payload,
  })
}

export function deleteMcpServer(serverId: string): Promise<void> {
  return request<void>(`/mcp/servers/${encodeURIComponent(serverId)}`, {
    method: 'DELETE',
  })
}

export function testMcpServer(serverId: string): Promise<McpTestResult> {
  return request<McpTestResult>(`/mcp/servers/${encodeURIComponent(serverId)}/test`, {
    method: 'POST',
    timeoutMs: 120_000,
  })
}

export function updateMcpToolPolicy(
  serverId: string,
  toolName: string,
  policy: McpToolPolicy | null,
): Promise<McpServer> {
  return request<McpServer>(
    `/mcp/servers/${encodeURIComponent(serverId)}/tools/${encodeURIComponent(toolName)}`,
    {
      method: 'PATCH',
      json: { policy },
    },
  )
}

export function decideToolApproval(
  taskId: string,
  approvalId: string,
  approved: boolean,
  reason?: string,
): Promise<ToolApprovalDecisionResult> {
  return request<ToolApprovalDecisionResult>(
    `/tasks/${encodeURIComponent(taskId)}/tool-approvals/${encodeURIComponent(approvalId)}`,
    {
      method: 'POST',
      json: { approved, reason: reason || undefined },
    },
  )
}

/* ---------------------- v0.9.2 providers / services / search ------------------ */

export function listProviderTemplates(): Promise<ProviderTemplate[]> {
  return request<ProviderTemplate[]>('/providers/templates')
}

export function createProvider(payload: ProviderCreatePayload): Promise<Provider> {
  return request<Provider>('/providers', { method: 'POST', json: payload })
}

export function deleteProvider(name: string): Promise<void> {
  return request<void>(`/providers/${encodeURIComponent(name)}`, {
    method: 'DELETE',
  })
}

export function getRuntimeServices(): Promise<RuntimeServicesConfig> {
  return request<RuntimeServicesConfig>('/settings/services')
}

export function updateRuntimeServices(payload: {
  embedding?: Partial<{
    protocol: 'ollama' | 'openai'
    base_url: string
    model: string
    api_key: string
    timeout_seconds: number
  }>
  ocr?: Partial<{
    enabled: boolean
    base_url: string
    model: string
    api_key: string
    timeout_seconds: number
    max_tokens: number
  }>
}): Promise<RuntimeServicesUpdateResult> {
  return request<RuntimeServicesUpdateResult>('/settings/services', {
    method: 'PUT',
    json: payload,
  })
}

export function getSystemDiagnostics(): Promise<SystemDiagnostics> {
  return request<SystemDiagnostics>('/health/diagnostics')
}

export function searchLibrary(payload: {
  query: string
  limit?: number
  file_ids?: string[]
}): Promise<LibrarySearchResult> {
  return request<LibrarySearchResult>('/rag/search', {
    method: 'POST',
    json: payload,
  })
}
