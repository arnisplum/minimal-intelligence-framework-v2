export type DecisionMode = "direct" | "tool" | "memory" | "clarify" | "plan" | "execute" | "agent"

export type ApprovalLevel = "none" | "session_grant" | "inform" | "ask"

export interface TaskRequest {
  user_input: string
  session_id: string
  project: string
  agent_mode: boolean
  /** policy llm_providers id, e.g. "qwen" | "qwen36"; omit for default OpenAI route */
  llm_provider?: string | null
  metadata: Record<string, unknown>
}

export interface DecisionResult {
  mode: DecisionMode
  needs_external_data: boolean
  intent_summary: string
  reason: string
  preferred_capability: string | null
  confidence: number
  direct_answer: string | null
  clarification_question: string | null
  tool_args: Record<string, unknown> | null
  plan_id: string | null
}

export interface ConstraintResult {
  allowed: boolean
  allowed_capabilities: string[]
  approval_required: ApprovalLevel
  reason: string
  original_mode: DecisionMode
  original_intent: string
  unresolved: boolean
  low_confidence_flag: boolean
  feasibility: string | null
  agent_mode_needed: boolean
  content_safety_flag: boolean
  content_safety_category: string
}

export interface ExecutionResult {
  success: boolean
  output: string
  mode_used: DecisionMode
  capability_used: string | null
  metadata: Record<string, unknown>
}

export interface VerificationResult {
  passed: boolean
  quality_score: number
  issues: string[]
  recommendation: "accept" | "retry" | "escalate"
}

export interface FormulaContext {
  memory: string
  task: string
  why: string
  goal: string
  agent_mode: boolean
  session_id?: string
  project?: string
  project_dir: string
  trace_id: string
}

export interface TokenUsageSummary {
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
  call_count: number
  estimated_cost_usd?: number
  per_call?: Array<{
    model: string
    prompt_tokens: number
    completion_tokens: number
    label?: string
    cost_usd?: number
  }>
}

export interface PipelineTrace {
  request: TaskRequest
  context: FormulaContext
  decision: DecisionResult
  constraint: ConstraintResult
  execution: ExecutionResult
  verification: VerificationResult | null
  timing_ms: Record<string, number>
  token_usage?: TokenUsageSummary
}

export interface ChatMessage {
  id: string
  role: "user" | "assistant"
  content: string
  timestamp: string
  trace?: PipelineTrace
  reasoning_content?: string
}

export interface StreamStageEvent {
  stage: string
  timing_ms?: number
  // retrieval
  has_memory?: boolean
  // decision
  mode?: DecisionMode
  confidence?: number
  reason?: string
  preferred_capability?: string | null
  // constraint
  allowed?: boolean
  content_safety_flag?: boolean
  agent_mode_needed?: boolean
  // execution
  success?: boolean
  mode_used?: DecisionMode
  capability_used?: string | null
  metadata?: Record<string, unknown>
  // verification
  passed?: boolean
  quality_score?: number
  issues?: string[]
}

export interface AgentStepEvent {
  iteration: number
  action: "tool_call" | "tool_result" | "thinking" | "blocked"
  tool?: string
  args?: Record<string, unknown>
  success?: boolean
  preview?: string
}

export interface StreamEvent {
  event: "stage" | "output" | "token" | "reasoning" | "heartbeat" | "init" | "agent_step" | "done" | "error"
  data:
    | StreamStageEvent
    | AgentStepEvent
    | { text: string }
    | { trace_id: string }
    | { elapsed_ms: number }
    | PipelineTrace
    | { message: string }
}

// Supervisor plan types

export type WorkerType = "llm" | "filesystem" | "terminal" | "browser"
export type SubTaskStatus = "pending" | "running" | "passed" | "failed" | "skipped"
export type PlanStatus = "draft" | "approved" | "active" | "completed" | "failed" | "cancelled"

export interface SubTask {
  id: string
  description: string
  worker: WorkerType
  worker_args: Record<string, unknown>
  done_criteria: string
  depends_on: string[]
  status: SubTaskStatus
  result: string
  error: string
  retries: number
}

export interface ExecutionPlan {
  plan_id: string
  goal: string
  why: string
  done: string
  subtasks: SubTask[]
  status: PlanStatus
  current_step_index: number
  total_iterations: number
  project_dir: string
  stack: string
  created_at: string
  updated_at: string
}

export interface PlanSummary {
  plan_id: string
  status: PlanStatus
  goal: string
  subtask_count: number
  created_at: string
}

/** Payload from GET /supervisor/plans/{id}/stream (SSE data JSON). */
export interface SupervisorStreamPayload {
  event: "step" | "plan_status"
  timestamp: string
  step_id?: string
  status?: string
  description?: string
  result_preview?: string
  error?: string
  elapsed_ms?: number
  message?: string
}

export interface HistoryEntry {
  user_input: string
  ai_output: string
  mode: string
  capability: string | null
  confidence: number
  timestamp: string
}
