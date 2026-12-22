/**
 * Shared API types for mousehole Phase 1.
 * Field shapes mirror the FastAPI Pydantic schemas in backend/app/modules.
 */

export type ProjectStatus = 'active' | 'archived'
export type TaskStatus = 'active' | 'completed' | 'archived'
export type FileStatus = 'active' | 'deleted'
export type FileOverrideAction = 'include' | 'exclude'

export interface Workspace {
  id: string
  name: string
  description: string | null
  default_temperature: number | null
  default_max_tokens: number | null
  context_budget_tokens: number | null
  created_at: string
  updated_at: string
}

export interface Project {
  id: string
  workspace_id: string
  name: string
  description: string | null
  status: ProjectStatus
  created_at: string
  updated_at: string
  task_count: number
  file_count: number
}

export interface TaskUsage {
  prompt_tokens?: number
  completion_tokens?: number
  total_tokens?: number
}

export interface Task {
  id: string
  workspace_id: string
  project_id: string | null
  title: string
  description: string | null
  status: TaskStatus
  model_provider: string | null
  model_name: string | null
  temperature: number | null
  max_tokens: number | null
  usage: TaskUsage | null
  last_message_at: string | null
  created_at: string
  updated_at: string
}

export interface FileItem {
  id: string
  filename: string
  file_type: string
  mime_type: string
  size: number
  content_hash: string
  status: FileStatus
  is_temporary?: boolean
  owner_project_id?: string | null
  created_at: string
  updated_at: string
}

export interface FileReference {
  kind: string
  id: string
  name: string
}

export interface FileDetail extends FileItem {
  references: FileReference[]
}

export type ChunkKind = 'auto' | 'manual' | 'qa'

export interface FileChunk {
  id: string
  file_id: string
  chunk_index: number
  page_start: number
  page_end: number
  heading_path: string | null
  block_type: string
  chunk_kind: ChunkKind
  is_manual: boolean
  text: string
  char_count: number
  content_hash: string
  created_at: string
  updated_at: string | null
  position?: number | null
}

export interface ChunkList {
  total: number
  offset: number
  limit: number
  items: FileChunk[]
}

export interface FileContent {
  file: FileItem
  text: string
  truncated: boolean
}

export interface ProjectFile {
  file: FileItem
  added_at: string
  source: string
}

export interface TaskAvailableFile {
  file: FileItem
  source: string
}

export interface TaskFileContext {
  available: TaskAvailableFile[]
  excluded: FileItem[]
  project_file_count: number
  task_include_count: number
  task_exclude_count: number
}

export interface CreateProjectPayload {
  workspace_id?: string
  name: string
  description?: string | null
}

export interface UpdateProjectPayload {
  name?: string
  description?: string | null
  status?: ProjectStatus
}

export interface CreateTaskPayload {
  workspace_id?: string
  project_id?: string | null
  title: string
  description?: string | null
  model_provider?: string | null
  model_name?: string | null
  temperature?: number | null
  max_tokens?: number | null
}

export interface UpdateTaskPayload {
  title?: string
  description?: string | null
  status?: TaskStatus
  project_id?: string | null
  model_provider?: string | null
  model_name?: string | null
  temperature?: number | null
  max_tokens?: number | null
}

export interface UpdateWorkspacePayload {
  name?: string
  description?: string | null
  default_temperature?: number | null
  default_max_tokens?: number | null
  context_budget_tokens?: number | null
}

export interface ProjectListQuery {
  workspace_id?: string
  status?: ProjectStatus
  limit?: number
  offset?: number
}

export interface TaskListQuery {
  workspace_id?: string
  project_id?: string
  status?: TaskStatus
  limit?: number
  offset?: number
}

export interface FileListQuery {
  search?: string
  file_type?: string
  status?: FileStatus
  limit?: number
  offset?: number
}

export interface TaskFileMutationPayload {
  file_id: string
  action: FileOverrideAction
}

export interface MessageFileMeta {
  filename: string
  source: string
  path?: string | null
  status?: 'included' | 'skipped' | 'failed'
  truncated?: boolean
}

export interface MessageSkillMeta {
  id: string
  name: string
}

export interface MessageToolMeta {
  name: string
  ok: boolean
  summary: string
  source?: 'builtin' | 'mcp'
  server_name?: string | null
  display_name?: string | null
  approval?: 'auto' | 'approved' | 'rejected' | 'timeout' | null
}

export interface ChatMessageMetadata {
  skill?: MessageSkillMeta | null
  files?: MessageFileMeta[]
  tools?: MessageToolMeta[]
  duration_ms?: number
  artifacts?: number
  citations?: Citation[]
  citation_status?: 'grounded' | 'partial' | 'missing' | 'not_applicable'
  invalid_source_ids?: string[]
}

export interface Citation {
  file_id: string
  filename: string
  page_no: number
  source_id?: string
  chunk_id?: string
  // 非分页文档用章节路径定位；QA 补丁带 chunk_kind。
  heading_path?: string | null
  chunk_kind?: ChunkKind
}

export interface CitationSelection {
  citation: Citation
  quote?: string | null
}

export interface OcrJob {
  id: string
  file_id: string
  status: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled'
  route: 'text' | 'ocr' | 'mixed'
  total_pages: number
  processed_pages: number
  image_coverage: number
  error: string | null
  created_at: string
  started_at: string | null
  completed_at: string | null
  current_page: number | null
  native_pages: number
  ocr_pages: number
  failed_pages: number
}

export interface FilePage {
  page_no: number
  text: string
  text_source: 'native' | 'ocr'
  confidence: number | null
}

export type IndexJobStatus = 'pending' | 'running' | 'completed' | 'failed' | 'cancelled'

export type IndexStage =
  | 'queued'
  | 'prepare_pages'
  | 'normalize'
  | 'chunk'
  | 'embed'
  | 'done'
  | 'unknown'

export interface IndexJob {
  id: string
  file_id: string
  status: IndexJobStatus
  stage: IndexStage
  embedding_model: string
  total_chunks: number
  processed_chunks: number
  total_pages: number
  processed_pages: number
  native_pages: number
  ocr_pages: number
  failed_pages: number
  current_page: number | null
  current_route: 'text' | 'ocr' | null
  attempts: number
  max_attempts: number
  cancel_requested: boolean
  error: string | null
  error_code: string | null
  retryable: boolean
  retry_hint: string | null
  created_at: string
  started_at: string | null
  completed_at: string | null
}

export interface ArtifactIndexItem {
  id: string
  series_id: string
  series_title: string
  task_id: string
  task_title: string
  project_id: string | null
  project_name: string | null
  version: number
  title: string
  source_type: string
  content_type: string
  created_at: string
}

export interface FilePages {
  file_id: string
  total: number
  offset: number
  limit: number
  pages: FilePage[]
}

export interface ChatMessage {
  id: string
  conversation_id: string
  role: 'user' | 'assistant' | 'system' | 'tool'
  content: string
  sequence: number
  usage: TaskUsage | null
  metadata?: ChatMessageMetadata | null
  created_at: string
}

export interface StatsTokens {
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
}

export interface RecentArtifact {
  artifact_id: string
  title: string
  version: number
  task_id: string
  task_title: string
  source_type: string | null
  project_id: string | null
  project_name: string | null
  created_at: string
}

export interface DailyStats {
  date: string
  conversation_turns: number
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
}

export interface StatsOverview {
  period_days: number
  conversation_turns: number
  artifact_count: number
  tokens: StatsTokens
  tokens_complete: boolean
  daily: DailyStats[]
  recent_artifacts: RecentArtifact[]
}

export interface TaskMessages {
  task_id: string
  conversation_id: string | null
  messages: ChatMessage[]
  task_usage: TaskUsage | null
  context_cleared?: boolean
  context_start_sequence?: number | null
}

export interface ConversationContext {
  task_id: string
  conversation_id: string
  context_cleared: boolean
  context_start_sequence?: number | null
}

export interface Provider {
  name: string
  label?: string
  kind: string
  base_url: string
  configured: boolean
  masked_key: string
  models: string[]
  default_model: string | null
  is_builtin?: boolean
}

export interface ProviderTemplate {
  name: string
  label: string
  base_url: string
  models: string[]
}

export interface ProviderCreatePayload {
  name: string
  label?: string
  base_url: string
  api_key?: string
  models?: string[]
  default_model?: string | null
}

export interface ProviderUpdate {
  label?: string
  api_key?: string
  base_url?: string
  models?: string[]
  default_model?: string | null
}

export interface EmbeddingServiceConfig {
  protocol: 'ollama' | 'openai'
  base_url: string
  model: string
  masked_key: string
  has_key: boolean
  timeout_seconds: number
  overridden: boolean
}

export interface OcrServiceConfig {
  enabled: boolean
  base_url: string
  model: string
  masked_key: string
  has_key: boolean
  timeout_seconds: number
  max_tokens: number
  overridden: boolean
}

export interface RuntimeServicesConfig {
  embedding: EmbeddingServiceConfig
  ocr: OcrServiceConfig
}

export interface RuntimeServicesUpdateResult extends RuntimeServicesConfig {
  embedding_changed: boolean
  indexed_file_count: number
}

export interface DiagnosticCheckItem {
  key: string
  label: string
  status: 'ok' | 'warning' | 'error' | 'disabled'
  latency_ms: number
  message: string
}

export interface SystemDiagnostics {
  version: string
  overall: 'ok' | 'warning' | 'error'
  checks: DiagnosticCheckItem[]
}

export interface LibrarySearchItem {
  chunk_id: string
  file_id: string
  filename: string
  file_type: string
  page_start: number
  page_end: number
  heading_path: string | null
  block_type: string
  chunk_kind: ChunkKind
  snippet: string
  score: number
  vector_score: number
  keyword_score: number
}

export interface LibrarySearchResult {
  query: string
  mode: 'hybrid' | 'lexical_fallback'
  degraded_reason: string | null
  total: number
  items: LibrarySearchItem[]
}

export interface ProviderTestResult {
  ok: boolean
  message: string
}

export interface ModelInfo {
  provider: string
  model: string
  label: string
}

export interface DefaultModelInfo {
  provider: string | null
  model: string | null
  explicit: boolean
}

export interface Skill {
  id: string
  code: string | null
  name: string
  description: string | null
  system_prompt: string
  instruction: string
  output_type: string
  is_builtin: boolean
  created_at: string
  updated_at: string
}

export interface SkillFileInfo {
  file_id: string
  filename: string
  file_type: string
  size: number
  path: string | null
  created_at: string
}

export interface SkillPayload {
  name: string
  description?: string | null
  instruction: string
  system_prompt?: string | null
}

export interface ArtifactSeries {
  id: string
  task_id: string
  title: string
  description: string | null
  current_artifact_id: string | null
  created_at: string
  updated_at: string
}

export interface Artifact {
  id: string
  series_id: string
  source_type: string
  source_message_id: string | null
  citations?: Citation[] | null
  version: number
  title: string
  content_type: string
  content: string | null
  storage_key: string | null
  created_at: string
}

export interface ArtifactSeriesDetail extends ArtifactSeries {
  artifacts: Artifact[]
}

export interface ArtifactRewriteResult {
  original_text: string
  rewritten_text: string
  merged_content: string
  provider: string
  model: string
}

/* ---------------------------------- mcp tools --------------------------------- */

export type McpTransport = 'streamable_http' | 'stdio'
export type McpToolPolicy = 'allow' | 'ask' | 'deny'
export type McpRiskLevel = 'read_only' | 'write' | 'destructive' | 'unknown'

export interface McpToolAnnotations {
  read_only: boolean | null
  destructive: boolean | null
  idempotent: boolean | null
  open_world: boolean | null
}

export interface McpDiscoveredTool {
  name: string
  description: string
  input_schema: Record<string, unknown>
  annotations: McpToolAnnotations
  default_policy: 'allow' | 'ask'
  override_policy: McpToolPolicy | null
  effective_policy: McpToolPolicy
  risk_level: McpRiskLevel
}

export interface McpServer {
  id: string
  name: string
  description: string
  transport: McpTransport
  enabled: boolean
  url: string | null
  headers_masked: Record<string, string>
  command: string | null
  args: string[]
  env_masked: Record<string, string>
  timeout_seconds: number
  tools: McpDiscoveredTool[]
  tool_count: number
  enabled_tool_count: number
  last_checked_at: string | null
  last_error: string | null
  created_at: string
  updated_at: string
}

export interface McpServerCreatePayload {
  name: string
  description?: string
  transport: McpTransport
  enabled?: boolean
  url?: string | null
  headers?: Record<string, string>
  command?: string | null
  args?: string[]
  env?: Record<string, string>
  timeout_seconds?: number
}

export interface McpServerUpdatePayload {
  name?: string
  description?: string
  transport?: McpTransport
  enabled?: boolean
  url?: string | null
  headers?: Record<string, string>
  clear_headers?: string[]
  command?: string | null
  args?: string[]
  env?: Record<string, string>
  clear_env?: string[]
  timeout_seconds?: number
}

export interface McpTestResult {
  ok: boolean
  message: string
  latency_ms: number
  tool_count: number
  tools: McpDiscoveredTool[]
  server: McpServer
}

export interface McpPreset {
  id: string
  name: string
  description: string
  transport: McpTransport
  url: string | null
  headers_template: string[]
  command: string | null
  args: string[]
  env_template: string[]
  hint: string
}

export interface ToolApprovalDecisionResult {
  approval_id: string
  decision: 'approved' | 'rejected'
  reason: string | null
}

/** Normalised backend error envelope: { error: { code, message, details } }. */
export interface ApiErrorPayload {
  error: {
    code: string
    message: string
    details?: unknown
  }
}
