/**
 * Domain types mirroring specs/domain and specs/execution.
 * Planning is immutable intent; Runtime is disposable execution; History is permanent.
 */

// ---------------------------------------------------------------------------
// Shared
// ---------------------------------------------------------------------------

export interface Resource {
  id: string;
  version: number;
  createdAt: string;
  updatedAt: string;
}

// ---------------------------------------------------------------------------
// Planning (immutable intent)
// ---------------------------------------------------------------------------

export type PlanningStatus = "Draft" | "Ready" | "Archived" | "Deleted";
export type TaskPlanningStatus = "Draft" | "Ready" | "Cancelled";
// spec 012 FR-1: how far work reported from outside has come.
export type Progress =
  | "Idea"
  | "NotStarted"
  | "Blocked"
  | "InProgress"
  | "Staging"
  | "DevDone"
  | "Paused"
  | "InReview"
  | "Releasing"
  | "Approved";
export type PlanningPriority = "P0" | "P1" | "P2" | "P3" | "P4"; // spec 012 FR-2
export type PlanningMode = "Structured" | "GoalOriented";

// spec 006 FR-1: owner of a planning item; accountId = external tracker account id.
export interface Assignee {
  displayName: string;
  accountId?: string | null;
}

// spec 007: tracker key plus the sync baseline, kept on the planning item.
export interface ExternalLink {
  source: string;
  key: string;
  linkedAt: string;
  remoteUpdated?: string | null;
  localVersion?: number | null;
  syncedAt?: string | null;
}

// spec 007 FR-1: set on items imported from an external tracker.
export interface SourceFields {
  source?: string | null; // e.g. "jira"
  eta?: string | null; // estimated time of arrival, YYYY-MM-DD
  externalLink?: ExternalLink | null;
  products?: string[]; // spec 011 FR-1
  progress?: Progress | null; // spec 012 FR-1
}

export interface Initiative extends Resource, SourceFields {
  portfolioId: string;
  title: string;
  description: string;
  status: PlanningStatus;
  order: number;
  // Optional blueprint governing stories created under this initiative.
  workflowDefinitionId?: string;
  assignee?: Assignee | null; // spec 006
}

// spec 008: an Initiative holds zero or more Epics.
export interface Epic extends Resource, SourceFields {
  initiativeId: string;
  title: string;
  description: string;
  status: PlanningStatus;
  priority?: PlanningPriority | null;
  assignee?: Assignee | null;
}

export interface Story extends Resource, SourceFields {
  epicId: string; // its Epic or, without one, its Initiative (spec 008)
  title: string;
  description: string;
  priority: PlanningPriority;
  status: PlanningStatus;
  acceptanceCriteria: AcceptanceCriteria[];
  // Set when the story was authored from a workflow definition template.
  workflowDefinitionId?: string;
  templateInput?: Record<string, unknown>;
  // Set when the story was created by a Schedule occurrence.
  scheduleId?: string;
  scheduledFor?: string;
  assignee?: Assignee | null; // spec 006
  sprint?: string | null; // spec 013 FR-10: name of its current Jira sprint
}

export interface AcceptanceCriteria {
  id: string;
  description: string;
}

// LLM-assisted prefill for the create-story form (not a stored resource).
export interface StoryDraft {
  title: string;
  description: string;
  priority: PlanningPriority;
  acceptanceCriteria: string[];
}

export interface UpdateInitiativeInput {
  title: string;
  description?: string;
  workflowDefinitionId?: string;
}

export interface CreateStoryInput {
  epicId: string;
  title: string;
  description?: string;
  priority?: PlanningPriority;
  acceptanceCriteria?: string[];
  workflowDefinitionId?: string;
  templateInput?: Record<string, unknown>;
}

export interface UpdateStoryInput {
  title: string;
  description?: string;
  priority?: PlanningPriority;
  acceptanceCriteria?: string[];
}

export interface Task extends Resource, SourceFields {
  storyId: string;
  name: string;
  planningMode: PlanningMode;
  status: TaskPlanningStatus;
  order: number;
  dependencies: string[];
  // Structured
  capabilityId?: string;
  // Goal-Oriented
  goal?: string;
  successCriteria?: string[];
  description?: string; // spec 007
  priority?: PlanningPriority | null;
  assignee?: Assignee | null;
}

// ---------------------------------------------------------------------------
// Catalog
// ---------------------------------------------------------------------------

export interface Capability {
  id: string;
  name: string;
  description: string;
  inputs: string;
  outputs: string;
  supportedProviders: string[];
}

export type ProviderType = "llm" | "mcp" | "human" | "activity";

export interface Provider {
  id: string;
  name: string;
  type: ProviderType;
}

/**
 * Authoring-time blueprint for creating workflow executions. `input` is a JSON
 * Schema governing the parameters a templated story supplies (rendered by
 * react-jsonschema-form). Distinct from the Temporal workflow engine.
 */
export interface WorkflowDefinition extends Resource {
  portfolioId: string;
  name: string;
  input: Record<string, unknown>;
  definition: string;
}

export interface CreateWorkflowDefinitionInput {
  name: string;
  input?: Record<string, unknown>;
  definition?: string;
}

export interface UpdateWorkflowDefinitionInput {
  name?: string;
  input?: Record<string, unknown>;
  definition?: string;
}

// ---------------------------------------------------------------------------
// Activity Definitions (UI menu "Tasks") — specs/execution/activity-definitions.md
// ---------------------------------------------------------------------------

export type ActivityKind = "Bash" | "Webhook";
export type WebhookMethod = "POST" | "PUT" | "PATCH";

export interface ActivityDefinition extends Resource {
  portfolioId: string;
  name: string;
  description: string;
  kind: ActivityKind;
  input: Record<string, unknown>; // JSON Schema for parameters
  timeoutSeconds: number;
  script?: string | null; // Bash
  method: WebhookMethod; // Webhook
  url?: string | null;
  headers: Record<string, string>; // values may hold ${env:NAME}
  contentType: string;
  bodyTemplate?: string | null;
}

export type ActivityDefinitionInput = Partial<
  Pick<
    ActivityDefinition,
    | "name" | "description" | "kind" | "input" | "timeoutSeconds" | "script"
    | "method" | "url" | "headers" | "contentType" | "bodyTemplate"
  >
>;

export interface RenderedActivity {
  kind: ActivityKind;
  script?: string | null;
  method?: WebhookMethod | null;
  url?: string | null;
  headers: Record<string, string>;
  body?: string | null;
}

export interface WebhookTestResult {
  request: RenderedActivity;
  status?: number | null;
  durationMs: number;
  responseHeaders: Record<string, string>;
  responseBody?: string | null;
  error?: string | null;
}

// ---------------------------------------------------------------------------
// Schedules (time-triggered Stories) — specs/planning/schedules.md
// ---------------------------------------------------------------------------

export type ScheduleSpecKind = "Once" | "Interval" | "Cron";
export type ScheduleStatus = "Active" | "Paused" | "Completed" | "Archived";
export type SchedulePauseReason = "Manual" | "ConsecutiveFailures" | "InvalidTemplate";
export type OverlapPolicy = "Skip" | "BufferOne" | "AllowParallel";
export type ScheduleRunStatus = "Started" | "Buffered" | "Skipped" | "Missed" | "FailedToStart";

export interface ScheduleSpec {
  kind: ScheduleSpecKind;
  at?: string; // Once: ISO 8601 instant with offset
  every?: string; // Interval: ISO 8601 duration (>= PT5M)
  anchor?: string; // Interval: optional ISO 8601 start
  expression?: string; // Cron: 5 fields
  timezone?: string; // Cron: IANA zone (required)
}

export interface Schedule extends Resource {
  initiativeId: string;
  name: string;
  workflowDefinitionId: string;
  templateInput: Record<string, unknown>;
  storyTitleTemplate: string;
  spec: ScheduleSpec;
  overlapPolicy: OverlapPolicy;
  catchUpWindow: string;
  keepCompleted: number;
  status: ScheduleStatus;
  pauseReason?: SchedulePauseReason | null;
  consecutiveFailures: number;
  nextOccurrenceAt?: string | null;
  createdBy: string;
}

export interface ScheduleRun {
  id: string;
  scheduleId: string;
  scheduledFor: string;
  firedAt: string;
  status: ScheduleRunStatus;
  reason?: string | null;
  storyId?: string | null;
  error?: string | null;
  settledAt?: string | null;
  outcome?: StoryExecutionStatus | null; // projection of the Story Execution
}

export interface ScheduleView {
  schedule: Schedule;
  sentence: string;
  nextOccurrences: string[];
  lastRun?: ScheduleRun | null;
}

export interface SchedulePreview {
  sentence: string;
  nextOccurrences: string[];
}

export interface CreateScheduleInput {
  initiativeId: string;
  name: string;
  workflowDefinitionId: string;
  templateInput: Record<string, unknown>;
  spec: ScheduleSpec;
  overlapPolicy?: OverlapPolicy;
  catchUpWindow?: string;
  keepCompleted?: number;
  storyTitleTemplate?: string;
  runNow?: boolean;
}

export type UpdateScheduleInput = Partial<Omit<CreateScheduleInput, "initiativeId" | "runNow">>;

export interface SchedulePreviewInput {
  initiativeId: string;
  name: string;
  spec: ScheduleSpec;
  overlapPolicy?: OverlapPolicy;
  storyTitleTemplate?: string;
}

// ---------------------------------------------------------------------------
// Runtime (disposable execution)
// ---------------------------------------------------------------------------

export type StoryExecutionStatus =
  | "Created"
  | "Running"
  | "Waiting"
  | "Completed"
  | "Cancelled"
  | "Failed";

export type TaskExecutionStatus =
  | "Created"
  | "Running"
  | "WaitingDecision"
  | "Completed"
  | "Failed"
  | "Cancelled";

export type CapabilityExecutionStatus =
  | "Pending"
  | "Running"
  | "Waiting"
  | "Completed"
  | "Failed";

export type ProviderExecutionStatus =
  | "Scheduled"
  | "Running"
  | "Succeeded"
  | "Failed"
  | "Cancelled";

export type ExecutionStrategy =
  | "SingleProvider"
  | "Retry"
  | "Parallel"
  | "Consensus"
  | "HumanReview"
  | "Pipeline"
  | "Loop"
  | "FanOut";

export interface ProviderExecution {
  id: string;
  capabilityExecutionId: string;
  providerId: string;
  providerName: string;
  status: ProviderExecutionStatus;
  attempt: number;
  startedAt?: string;
  endedAt?: string;
}

export interface CapabilityExecution {
  id: string;
  taskExecutionId: string;
  capabilityId: string;
  capabilityName: string;
  strategy: ExecutionStrategy;
  status: CapabilityExecutionStatus;
  providerExecutions: ProviderExecution[];
}

export interface TaskExecution {
  id: string;
  storyExecutionId: string;
  taskId: string;
  taskName: string;
  status: TaskExecutionStatus;
  attempt: number;
  waitingReason?: string;
  startedAt?: string;
  completedAt?: string;
  capabilityExecutions: CapabilityExecution[];
}

export interface StoryExecution {
  id: string;
  storyId: string;
  status: StoryExecutionStatus;
  progress: number; // 0..1
  startedAt?: string;
  completedAt?: string;
  taskExecutions: TaskExecution[];
}

// ---------------------------------------------------------------------------
// Human interaction
// ---------------------------------------------------------------------------

export type HumanRequestType =
  | "Approval"
  | "Clarification"
  | "Budget"
  | "ToolPermission"
  | "MissingInformation"
  | "ChooseOption"
  | "RiskAcceptance";

export type HumanRequestStatus =
  | "Created"
  | "Visible"
  | "Acknowledged"
  | "Resolved"
  | "Closed";

export type DecisionKind =
  | "Approve"
  | "Reject"
  | "Clarify"
  | "Continue"
  | "Abort"
  | "Retry"
  | "SelectOption"
  | "Custom";

export interface HumanRequestOption {
  id: string;
  label: string;
}

export interface HumanRequest {
  id: string;
  executionId: string;
  initiativeId: string;
  initiativeTitle: string;
  storyId: string;
  storyTitle: string;
  type: HumanRequestType;
  prompt: string;
  options?: HumanRequestOption[];
  status: HumanRequestStatus;
  priority: "low" | "medium" | "high";
  createdAt: string;
  // Actions this open decision-to-make accepts; the UI renders exactly these.
  actions: DecisionKind[];
}

export interface Decision {
  id: string;
  humanRequestId: string;
  decision: DecisionKind;
  selectedOption?: string;
  comment?: string;
  actionName?: string;
  user: string;
  createdAt: string;
}

// ---------------------------------------------------------------------------
// Artifacts & Timeline
// ---------------------------------------------------------------------------

export type ArtifactType =
  | "Markdown"
  | "Document"
  | "Specification"
  | "Presentation"
  | "Spreadsheet"
  | "Diagram"
  | "Image"
  | "PDF"
  | "SourceCode"
  | "TestReport"
  | "Research"
  | "Architecture"
  | "JSON";

export interface Artifact {
  id: string;
  executionId: string;
  storyId: string;
  type: ArtifactType;
  name: string;
  version: number;
  createdBy: string;
  createdAt: string;
  parentArtifactId?: string;
  // Inline preview content for the mock backend / simple renderers.
  content?: string;
  language?: string;
}

export type TimelineEventCategory =
  | "Runtime"
  | "Decision"
  | "Artifact"
  | "System";

export interface TimelineEvent {
  id: string;
  executionId: string;
  type: string;
  category: TimelineEventCategory;
  detail?: string;
  occurredAt: string;
}

// ---------------------------------------------------------------------------
// Notifications
// ---------------------------------------------------------------------------

export type NotificationStatus = "UNREAD" | "READ" | "ACKED" | "CLOSED";

export interface Notification {
  id: string;
  type: string;
  message: string;
  status: NotificationStatus;
  createdAt: string;
}

// ---------------------------------------------------------------------------
// Board projection (UI-only combination of planning + latest execution)
// ---------------------------------------------------------------------------

export type BoardColumn =
  | "Todo"
  | "Ready"
  | "Running"
  | "Blocked"
  | "Completed";

export interface StoryCardView {
  story: Story;
  column: BoardColumn;
  execution?: StoryExecution;
  openHumanRequests: number;
}

export interface InitiativeBoardView {
  initiative: Initiative;
  epicId: string; // default parent for a new Story
  epics: Epic[]; // spec 008
  columns: Record<BoardColumn, StoryCardView[]>;
  openHumanRequests: number;
}

export interface InitiativeSummary {
  initiative: Initiative;
  epicId: string; // default parent for a new Story
  epics: Epic[]; // spec 008
  storyCount: number;
  openHumanRequests: number;
}
