/**
 * Compile-time bidirectional contract checks between hand-maintained REST DTOs
 * (`./types`) and FastAPI OpenAPI generated schemas (`./openapi.generated`).
 * Zero runtime bundle cost: contains only type assertions enforced by `vue-tsc`.
 */
import type { components } from './openapi.generated'
import type {
  Artifact,
  ArtifactIndexItem,
  ArtifactRewriteResult,
  ArtifactSeries,
  ArtifactSeriesDetail,
  ChunkList,
  ConversationContext,
  DefaultModelInfo,
  FileChunk,
  FileContent,
  FileDetail,
  FileItem,
  FilePages,
  IndexJob,
  McpPreset,
  McpServer,
  McpTestResult,
  ModelInfo,
  OcrJob,
  Project,
  ProjectFile,
  Provider,
  ProviderTemplate,
  ProviderTestResult,
  RuntimeServicesConfig,
  RuntimeServicesUpdateResult,
  Skill,
  SkillFileInfo,
  StatsOverview,
  Task,
  TaskFileContext,
  TaskMessages,
  ToolApprovalDecisionResult,
  Workspace,
} from './types'

type Schemas = components['schemas']

/** Enforces that `Actual` is assignable to `Expected`; fails `vue-tsc` immediately on drift. */
type AssertAssignable<Actual, Expected> = Actual extends Expected ? true : never
type Enforce<Check extends true> = Check

/** Check required key parity (catches added/removed/renamed required fields). */
type RequiredKeys<T> = {
  [K in keyof T]-?: {} extends Pick<T, K> ? never : K
}[keyof T]
type MissingInBackend<Frontend, Backend> = Exclude<RequiredKeys<Frontend>, keyof Backend>
type ExtraRequiredInBackend<Frontend, Backend> = Exclude<RequiredKeys<Backend>, keyof Frontend>

type CheckSchema<Frontend, Backend> = [
  AssertAssignable<MissingInBackend<Frontend, Backend>, never>,
  AssertAssignable<ExtraRequiredInBackend<Frontend, Backend>, never>,
]

export type _ContractChecks = [
  Enforce<CheckSchema<Workspace, Schemas['WorkspaceRead']>[0]>,
  Enforce<CheckSchema<Workspace, Schemas['WorkspaceRead']>[1]>,

  Enforce<CheckSchema<Project, Schemas['ProjectRead']>[0]>,
  Enforce<CheckSchema<Project, Schemas['ProjectRead']>[1]>,

  Enforce<CheckSchema<Task, Schemas['TaskRead']>[0]>,
  Enforce<CheckSchema<Task, Schemas['TaskRead']>[1]>,

  Enforce<CheckSchema<FileItem, Schemas['FileRead']>[0]>,
  Enforce<CheckSchema<FileItem, Schemas['FileRead']>[1]>,

  Enforce<CheckSchema<FileDetail, Schemas['FileDetail']>[0]>,
  Enforce<CheckSchema<FileDetail, Schemas['FileDetail']>[1]>,

  Enforce<CheckSchema<FileChunk, Schemas['FileChunkRead']>[0]>,
  Enforce<CheckSchema<FileChunk, Schemas['FileChunkRead']>[1]>,

  Enforce<CheckSchema<ChunkList, Schemas['ChunkListRead']>[0]>,
  Enforce<CheckSchema<ChunkList, Schemas['ChunkListRead']>[1]>,

  Enforce<CheckSchema<FileContent, Schemas['FileContentRead']>[0]>,
  Enforce<CheckSchema<FileContent, Schemas['FileContentRead']>[1]>,

  Enforce<CheckSchema<FilePages, Schemas['FilePagesRead']>[0]>,
  Enforce<CheckSchema<FilePages, Schemas['FilePagesRead']>[1]>,

  Enforce<CheckSchema<ProjectFile, Schemas['ProjectFileRead']>[0]>,
  Enforce<CheckSchema<ProjectFile, Schemas['ProjectFileRead']>[1]>,

  Enforce<CheckSchema<TaskFileContext, Schemas['TaskFilesResponse']>[0]>,
  Enforce<CheckSchema<TaskFileContext, Schemas['TaskFilesResponse']>[1]>,

  Enforce<CheckSchema<OcrJob, Schemas['OcrJobRead']>[0]>,
  Enforce<CheckSchema<OcrJob, Schemas['OcrJobRead']>[1]>,

  Enforce<CheckSchema<IndexJob, Schemas['IndexJobRead']>[0]>,
  Enforce<CheckSchema<IndexJob, Schemas['IndexJobRead']>[1]>,

  Enforce<CheckSchema<Artifact, Schemas['ArtifactRead']>[0]>,
  Enforce<CheckSchema<Artifact, Schemas['ArtifactRead']>[1]>,

  Enforce<CheckSchema<ArtifactSeries, Schemas['ArtifactSeriesRead']>[0]>,
  Enforce<CheckSchema<ArtifactSeries, Schemas['ArtifactSeriesRead']>[1]>,

  Enforce<CheckSchema<ArtifactSeriesDetail, Schemas['ArtifactSeriesDetail']>[0]>,
  Enforce<CheckSchema<ArtifactSeriesDetail, Schemas['ArtifactSeriesDetail']>[1]>,

  Enforce<CheckSchema<ArtifactIndexItem, Schemas['ArtifactIndexItem']>[0]>,
  Enforce<CheckSchema<ArtifactIndexItem, Schemas['ArtifactIndexItem']>[1]>,

  Enforce<CheckSchema<ArtifactRewriteResult, Schemas['ArtifactRewriteResponse']>[0]>,
  Enforce<CheckSchema<ArtifactRewriteResult, Schemas['ArtifactRewriteResponse']>[1]>,

  Enforce<CheckSchema<Skill, Schemas['SkillRead']>[0]>,
  Enforce<CheckSchema<Skill, Schemas['SkillRead']>[1]>,

  Enforce<CheckSchema<SkillFileInfo, Schemas['SkillFileRead']>[0]>,
  Enforce<CheckSchema<SkillFileInfo, Schemas['SkillFileRead']>[1]>,

  Enforce<CheckSchema<Provider, Schemas['ProviderRead']>[0]>,
  Enforce<CheckSchema<Provider, Schemas['ProviderRead']>[1]>,

  Enforce<CheckSchema<ProviderTemplate, Schemas['ProviderTemplateRead']>[0]>,
  Enforce<CheckSchema<ProviderTemplate, Schemas['ProviderTemplateRead']>[1]>,

  Enforce<CheckSchema<ProviderTestResult, Schemas['ProviderTestResult']>[0]>,
  Enforce<CheckSchema<ProviderTestResult, Schemas['ProviderTestResult']>[1]>,

  Enforce<AssertAssignable<ModelInfo, Schemas['ModelInfo']>>,
  Enforce<AssertAssignable<Schemas['ModelInfo'], ModelInfo>>,

  Enforce<CheckSchema<DefaultModelInfo, Schemas['DefaultModelRead']>[0]>,
  Enforce<CheckSchema<DefaultModelInfo, Schemas['DefaultModelRead']>[1]>,

  Enforce<CheckSchema<RuntimeServicesConfig, Schemas['RuntimeServicesRead']>[0]>,
  Enforce<CheckSchema<RuntimeServicesConfig, Schemas['RuntimeServicesRead']>[1]>,

  Enforce<CheckSchema<RuntimeServicesUpdateResult, Schemas['RuntimeServicesUpdateResult']>[0]>,
  Enforce<CheckSchema<RuntimeServicesUpdateResult, Schemas['RuntimeServicesUpdateResult']>[1]>,

  Enforce<CheckSchema<McpServer, Schemas['McpServerRead']>[0]>,
  Enforce<CheckSchema<McpServer, Schemas['McpServerRead']>[1]>,

  Enforce<CheckSchema<McpTestResult, Schemas['McpTestResult']>[0]>,
  Enforce<CheckSchema<McpTestResult, Schemas['McpTestResult']>[1]>,

  Enforce<CheckSchema<McpPreset, Schemas['McpPresetRead']>[0]>,
  Enforce<CheckSchema<McpPreset, Schemas['McpPresetRead']>[1]>,

  Enforce<CheckSchema<StatsOverview, Schemas['StatsOverview']>[0]>,
  Enforce<CheckSchema<StatsOverview, Schemas['StatsOverview']>[1]>,

  Enforce<CheckSchema<TaskMessages, Schemas['TaskMessagesRead']>[0]>,
  Enforce<CheckSchema<TaskMessages, Schemas['TaskMessagesRead']>[1]>,

  Enforce<CheckSchema<ConversationContext, Schemas['ConversationContextRead']>[0]>,
  Enforce<CheckSchema<ConversationContext, Schemas['ConversationContextRead']>[1]>,

  Enforce<CheckSchema<ToolApprovalDecisionResult, Schemas['ToolApprovalDecisionRead']>[0]>,
  Enforce<CheckSchema<ToolApprovalDecisionResult, Schemas['ToolApprovalDecisionRead']>[1]>,

  // Nullability checks on critical fields
  Enforce<AssertAssignable<Schemas['ArtifactRead']['citations'], Artifact['citations'] | undefined>>,
  Enforce<AssertAssignable<Schemas['TaskRead']['usage'], Task['usage']>>,
  Enforce<AssertAssignable<Schemas['FileChunkRead']['heading_path'], FileChunk['heading_path']>>,
  Enforce<AssertAssignable<Schemas['DefaultModelRead']['provider'], DefaultModelInfo['provider']>>,
]
