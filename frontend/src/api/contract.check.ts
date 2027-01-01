/**
 * Compile-time structural contract checks between hand-maintained REST DTOs
 * (`./types`, `./chat`) and FastAPI OpenAPI generated schemas (`./openapi.generated`).
 *
 * Enforces:
 *   - Response DTOs: exact key parity, backend-nullability preservation,
 *     recursive field type compatibility, and backend enum exhaustiveness.
 *   - Request DTOs: no unknown keys sent, required backend keys present,
 *     and frontend-to-backend value/nullability assignability.
 *
 * Zero runtime bundle cost: contains only type assertions enforced by `vue-tsc`.
 */
import type { ChatPayload } from './chat'
import type { components } from './openapi.generated'
import type {
  Artifact,
  ArtifactIndexItem,
  ArtifactRewriteResult,
  ArtifactSeries,
  ArtifactSeriesDetail,
  ChatMessage,
  ChunkList,
  ConversationContext,
  CreateProjectPayload,
  CreateTaskPayload,
  DailyStats,
  DefaultModelInfo,
  EmbeddingServiceConfig,
  FileChunk,
  FileContent,
  FileDetail,
  FileItem,
  FilePage,
  FilePages,
  FileReference,
  IndexJob,
  McpDiscoveredTool,
  McpPreset,
  McpServer,
  McpServerCreatePayload,
  McpServerUpdatePayload,
  McpTestResult,
  McpToolAnnotations,
  ModelInfo,
  OcrJob,
  OcrServiceConfig,
  Project,
  ProjectFile,
  Provider,
  ProviderCreatePayload,
  ProviderTemplate,
  ProviderTestResult,
  ProviderUpdate,
  RecentArtifact,
  RuntimeServicesConfig,
  RuntimeServicesUpdateResult,
  Skill,
  SkillFileInfo,
  SkillPayload,
  StatsOverview,
  StatsTokens,
  Task,
  TaskAvailableFile,
  TaskFileContext,
  TaskFileMutationPayload,
  TaskMessages,
  ToolApprovalDecisionResult,
  UpdateProjectPayload,
  UpdateTaskPayload,
  UpdateWorkspacePayload,
  Workspace,
} from './types'

type Schemas = components['schemas']

type Enforce<Check extends true> = Check

/** True when `T` is literally `{ [key: string]: unknown }`. */
type IsUnknownRecord<T> = [Record<string, unknown>] extends [T]
  ? [T] extends [Record<string, unknown>]
    ? true
    : false
  : false

/** True when `T` is a string dictionary `{ [key: string]: string }`. */
type IsStringRecord<T> = [Record<string, string>] extends [T]
  ? [T] extends [Record<string, string>]
    ? true
    : false
  : false

/** True when `T` is a plain object (not array/primitive/function/string-map). */
type IsPlainObject<T> = [T] extends [object]
  ? [T] extends [readonly unknown[]]
    ? false
    : [T] extends [(...args: never[]) => unknown]
      ? false
      : IsStringRecord<T> extends true
        ? false
        : true
  : false

/**
 * Recursive structural value check for Response DTO fields (`Backend -> Frontend`).
 * Tuples (`[T]`) prevent unwanted conditional distribution over `boolean` / literal unions.
 * Returns `true` when compatible and `false` on drift (NEVER `never`, because
 * `true | never` collapses to `true` in indexed mapped types!).
 */
type ResponseValueCompatible<F, B> =
  IsUnknownRecord<B> extends true
    ? [F] extends [object]
      ? true
      : false
    : IsStringRecord<B> extends true
      ? IsStringRecord<F>
      : [B] extends [readonly (infer BItem)[]]
        ? [F] extends [readonly (infer FItem)[]]
          ? ResponseFieldCompatible<FItem, BItem>
          : false
        : IsPlainObject<B> extends true
          ? IsPlainObject<F> extends true
            ? CheckResponseObject<F, B>
            : false
          : [B] extends [F]
            ? true
            : [string] extends [B]
              ? [F] extends [string]
                ? true
                : false
              : false

/** Nullability + value check for one Response field. */
type ResponseFieldCompatible<F, B> =
  (null extends B ? (null extends F ? true : false) : true) extends true
    ? ResponseValueCompatible<NonNullable<F>, NonNullable<B>>
    : false

/** Exact key parity + per-field structural check for Response objects. */
type ResponseMismatches<F, B> = {
  [K in keyof F & keyof B]: ResponseFieldCompatible<F[K], B[K]> extends true
    ? never
    : ['field_mismatch', K]
}[keyof F & keyof B]

type CheckResponseObject<F, B> =
  [Exclude<keyof F, keyof B>] extends [never]
    ? [Exclude<keyof B, keyof F>] extends [never]
      ? [ResponseMismatches<F, B>] extends [never]
        ? true
        : ResponseMismatches<F, B>
      : ['missing_in_frontend', Exclude<keyof B, keyof F>]
    : ['extra_in_frontend', Exclude<keyof F, keyof B>]

/**
 * Request DTO check (`Frontend -> Backend`).
 * - Every key sent by frontend must exist on the backend schema.
 * - Every key's value (including `null` when allowed by frontend) must be assignable to backend.
 */
type RequestValueCompatible<F, B> =
  IsStringRecord<B> extends true
    ? IsStringRecord<F>
    : [B] extends [readonly (infer BItem)[]]
      ? [F] extends [readonly (infer FItem)[]]
        ? RequestFieldCompatible<FItem, BItem>
        : false
      : IsPlainObject<B> extends true
        ? IsPlainObject<F> extends true
          ? CheckRequestObject<F, B>
          : false
        : [F] extends [B]
          ? true
          : false

type RequestFieldCompatible<F, B> =
  (null extends F ? (null extends B ? true : false) : true) extends true
    ? RequestValueCompatible<NonNullable<F>, NonNullable<B>>
    : false

type RequestMismatches<F, B> = {
  [K in keyof F & keyof B]: RequestFieldCompatible<F[K], B[K]> extends true
    ? never
    : ['req_field_mismatch', K]
}[keyof F & keyof B]

type CheckRequestObject<F, B> =
  [Exclude<keyof F, keyof B>] extends [never]
    ? [RequestMismatches<F, B>] extends [never]
      ? true
      : RequestMismatches<F, B>
    : ['req_extra_in_frontend', Exclude<keyof F, keyof B>]

type AssertRejects<Check> = [Check] extends [true] ? false : true

/** Meta-checks ensuring our contract helper genuinely catches type, nullability, enum, and key drift. */
export type _ContractMetaChecks = [
  Enforce<AssertRejects<CheckResponseObject<{ a: number }, { a: string }>>>,
  Enforce<AssertRejects<CheckResponseObject<{ a: string }, { a: string | null }>>>,
  Enforce<AssertRejects<CheckResponseObject<{ a: 'x' }, { a: 'x' | 'y' }>>>,
  Enforce<AssertRejects<CheckResponseObject<{ a: string }, { a: string; b: number }>>>,
  Enforce<AssertRejects<CheckResponseObject<{ a: string; b: number }, { a: string }>>>,
  Enforce<AssertRejects<CheckRequestObject<{ typo: string }, { name: string }>>>,
  Enforce<AssertRejects<CheckRequestObject<{ name: string | null }, { name: string }>>>,
  Enforce<AssertRejects<CheckRequestObject<{ count: string }, { count: number }>>>,
]

/* -------------------------------------------------------------------------- */
/* Response DTO contract checks (Backend -> Frontend)                         */
/* -------------------------------------------------------------------------- */

export type _ResponseContractChecks = [
  Enforce<CheckResponseObject<Workspace, Schemas['WorkspaceRead']>>,
  Enforce<CheckResponseObject<Project, Schemas['ProjectRead']>>,
  Enforce<CheckResponseObject<Task, Schemas['TaskRead']>>,
  Enforce<CheckResponseObject<FileItem, Schemas['FileRead']>>,
  Enforce<CheckResponseObject<FileReference, Schemas['FileReference']>>,
  Enforce<CheckResponseObject<FileDetail, Schemas['FileDetail']>>,
  Enforce<CheckResponseObject<FileChunk, Schemas['FileChunkRead']>>,
  Enforce<CheckResponseObject<ChunkList, Schemas['ChunkListRead']>>,
  Enforce<CheckResponseObject<FileContent, Schemas['FileContentRead']>>,
  Enforce<CheckResponseObject<FilePage, Schemas['FilePageRead']>>,
  Enforce<CheckResponseObject<FilePages, Schemas['FilePagesRead']>>,
  Enforce<CheckResponseObject<ProjectFile, Schemas['ProjectFileRead']>>,
  Enforce<CheckResponseObject<TaskAvailableFile, Schemas['TaskFileEntry']>>,
  Enforce<CheckResponseObject<TaskFileContext, Schemas['TaskFilesResponse']>>,
  Enforce<CheckResponseObject<OcrJob, Schemas['OcrJobRead']>>,
  Enforce<CheckResponseObject<IndexJob, Schemas['IndexJobRead']>>,
  Enforce<CheckResponseObject<Artifact, Schemas['ArtifactRead']>>,
  Enforce<CheckResponseObject<ArtifactSeries, Schemas['ArtifactSeriesRead']>>,
  Enforce<CheckResponseObject<ArtifactSeriesDetail, Schemas['ArtifactSeriesDetail']>>,
  Enforce<CheckResponseObject<ArtifactIndexItem, Schemas['ArtifactIndexItem']>>,
  Enforce<CheckResponseObject<ArtifactRewriteResult, Schemas['ArtifactRewriteResponse']>>,
  Enforce<CheckResponseObject<Skill, Schemas['SkillRead']>>,
  Enforce<CheckResponseObject<SkillFileInfo, Schemas['SkillFileRead']>>,
  Enforce<CheckResponseObject<Provider, Schemas['ProviderRead']>>,
  Enforce<CheckResponseObject<ProviderTemplate, Schemas['ProviderTemplateRead']>>,
  Enforce<CheckResponseObject<ProviderTestResult, Schemas['ProviderTestResult']>>,
  Enforce<CheckResponseObject<ModelInfo, Schemas['ModelInfo']>>,
  Enforce<CheckResponseObject<DefaultModelInfo, Schemas['DefaultModelRead']>>,
  Enforce<CheckResponseObject<EmbeddingServiceConfig, Schemas['EmbeddingServiceRead']>>,
  Enforce<CheckResponseObject<OcrServiceConfig, Schemas['OcrServiceRead']>>,
  Enforce<CheckResponseObject<RuntimeServicesConfig, Schemas['RuntimeServicesRead']>>,
  Enforce<CheckResponseObject<RuntimeServicesUpdateResult, Schemas['RuntimeServicesUpdateResult']>>,
  Enforce<CheckResponseObject<McpToolAnnotations, Schemas['McpToolAnnotations']>>,
  Enforce<CheckResponseObject<McpDiscoveredTool, Schemas['McpDiscoveredToolRead']>>,
  Enforce<CheckResponseObject<McpServer, Schemas['McpServerRead']>>,
  Enforce<CheckResponseObject<McpTestResult, Schemas['McpTestResult']>>,
  Enforce<CheckResponseObject<McpPreset, Schemas['McpPresetRead']>>,
  Enforce<CheckResponseObject<StatsTokens, Schemas['TokenStats']>>,
  Enforce<CheckResponseObject<DailyStats, Schemas['DailyStats']>>,
  Enforce<CheckResponseObject<RecentArtifact, Schemas['RecentArtifact']>>,
  Enforce<CheckResponseObject<StatsOverview, Schemas['StatsOverview']>>,
  Enforce<CheckResponseObject<ChatMessage, Schemas['MessageRead']>>,
  Enforce<CheckResponseObject<TaskMessages, Schemas['TaskMessagesRead']>>,
  Enforce<CheckResponseObject<ConversationContext, Schemas['ConversationContextRead']>>,
  Enforce<CheckResponseObject<ToolApprovalDecisionResult, Schemas['ToolApprovalDecisionRead']>>,
]

/* -------------------------------------------------------------------------- */
/* Request Payload contract checks (Frontend -> Backend)                      */
/* -------------------------------------------------------------------------- */

export type _RequestContractChecks = [
  Enforce<CheckRequestObject<CreateProjectPayload, Schemas['ProjectCreate']>>,
  Enforce<CheckRequestObject<UpdateProjectPayload, Schemas['ProjectUpdate']>>,
  Enforce<CheckRequestObject<CreateTaskPayload, Schemas['TaskCreate']>>,
  Enforce<CheckRequestObject<UpdateTaskPayload, Schemas['TaskUpdate']>>,
  Enforce<CheckRequestObject<UpdateWorkspacePayload, Schemas['WorkspaceUpdate']>>,
  Enforce<CheckRequestObject<TaskFileMutationPayload, Schemas['TaskFileOverrideRequest']>>,
  Enforce<CheckRequestObject<SkillPayload, Schemas['SkillCreate']>>,
  Enforce<CheckRequestObject<Partial<SkillPayload>, Schemas['SkillUpdate']>>,
  Enforce<CheckRequestObject<ProviderCreatePayload, Schemas['ProviderCreate']>>,
  Enforce<CheckRequestObject<ProviderUpdate, Schemas['ProviderUpdate']>>,
  Enforce<CheckRequestObject<McpServerCreatePayload, Schemas['McpServerCreate']>>,
  Enforce<CheckRequestObject<McpServerUpdatePayload, Schemas['McpServerUpdate']>>,
  Enforce<CheckRequestObject<ChatPayload, Schemas['ChatRequest']>>,
  Enforce<CheckRequestObject<{ cleared: boolean }, Schemas['ConversationContextUpdate']>>,
  Enforce<
    CheckRequestObject<
      {
        selected_text: string
        instruction: string
        selection_start?: number
        selection_end?: number
      },
      Schemas['ArtifactRewriteRequest']
    >
  >,
  Enforce<
    CheckRequestObject<
      { url: string; title?: string; project_id?: string; task_id?: string },
      Schemas['UrlImportRequest']
    >
  >,
  Enforce<
    CheckRequestObject<
      { query: string; limit?: number; file_ids?: string[] },
      Schemas['LibrarySearchRequest']
    >
  >,
  Enforce<
    CheckRequestObject<
      { approved: boolean; reason?: string },
      Schemas['ToolApprovalDecisionRequest']
    >
  >,
  Enforce<CheckRequestObject<{ provider: string; model: string }, Schemas['DefaultModelUpdate']>>,
  Enforce<CheckRequestObject<{ text: string }, Schemas['ChunkUpdate']>>,
  Enforce<CheckRequestObject<{ question: string; answer: string }, Schemas['QaChunkCreate']>>,
  Enforce<
    CheckRequestObject<
      {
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
      },
      Schemas['RuntimeServicesUpdate']
    >
  >,
]
