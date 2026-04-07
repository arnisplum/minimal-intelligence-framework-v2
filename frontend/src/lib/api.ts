import type {
  ExecutionPlan,
  HistoryEntry,
  PipelineTrace,
  PlanSummary,
  StreamEvent,
  SupervisorStreamPayload,
} from "@/types/api"

export const API_BASE_URL =
  import.meta.env.VITE_API_URL ?? "http://localhost:8000"

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  })
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText)
    throw new Error(`API ${res.status}: ${text}`)
  }
  return res.json() as Promise<T>
}

export async function postObsidianGrantSession(sessionId: string): Promise<{
  granted: boolean
  session_id: string
}> {
  return request("/obsidian/grant-session", {
    method: "POST",
    body: JSON.stringify({ session_id: sessionId }),
  })
}

export interface ObsidianTaskRow {
  description?: string
  status?: string
  file?: string
  tags?: string[]
  raw?: string
  dates?: Record<string, string>
}

export async function getObsidianToday(): Promise<{
  success: boolean
  result?: ObsidianTaskRow[]
  count?: number
  error?: string | null
}> {
  return request("/obsidian/today")
}

export async function getObsidianList(listName: string): Promise<{
  success: boolean
  result?: { unchecked: string[]; checked: string[] }
  count?: number
  error?: string | null
  message?: string
}> {
  return request(`/obsidian/lists/${encodeURIComponent(listName)}`)
}

export async function getObsidianInbox(limit = 40): Promise<{
  success: boolean
  folder?: string
  files?: Array<{ name: string; type: string; size: number | null }>
  error?: string | null
}> {
  return request(`/obsidian/inbox?limit=${limit}`)
}

export interface ObsidianCalendarEvent {
  date: string
  title: string
  status: string
  time_start?: string | null
  time_end?: string | null
  time_block?: string | null
  tags: string[]
  source: string
  reminder?: string | null
  raw: string
}

export async function getObsidianCalendar(
  start?: string,
  end?: string,
): Promise<{
  success: boolean
  events?: ObsidianCalendarEvent[]
  by_date?: Record<string, ObsidianCalendarEvent[]>
  error?: string | null
}> {
  const q = new URLSearchParams()
  if (start?.trim()) q.set("start", start.trim())
  if (end?.trim()) q.set("end", end.trim())
  const qs = q.toString()
  return request(qs ? `/obsidian/calendar?${qs}` : "/obsidian/calendar")
}

export async function postProcess(
  userInput: string,
  sessionId: string,
  project = "AP OS-main",
  agentMode = false,
  llmProvider?: string,
): Promise<PipelineTrace> {
  return request<PipelineTrace>("/process", {
    method: "POST",
    body: JSON.stringify({
      user_input: userInput,
      session_id: sessionId,
      project,
      agent_mode: agentMode,
      ...(llmProvider ? { llm_provider: llmProvider } : {}),
    }),
  })
}

export interface UploadedAttachmentMeta {
  id: string
  filename: string
  mime_type: string
  size_bytes: number
}

export async function uploadSessionAttachments(
  project: string,
  sessionId: string,
  files: File[],
): Promise<{ attachment_ids: string[]; attachments: UploadedAttachmentMeta[] }> {
  if (files.length === 0) {
    return { attachment_ids: [], attachments: [] }
  }
  const fd = new FormData()
  for (const f of files) {
    fd.append("files", f)
  }
  const res = await fetch(
    `${API_BASE_URL}/projects/${encodeURIComponent(project)}/sessions/${encodeURIComponent(sessionId)}/attachments`,
    { method: "POST", body: fd },
  )
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText)
    throw new Error(`Upload ${res.status}: ${text}`)
  }
  return res.json() as Promise<{
    attachment_ids: string[]
    attachments: UploadedAttachmentMeta[]
  }>
}

export interface AttachmentListItem {
  id: string
  session_id: string
  original_filename: string
  mime_type: string
  size_bytes: number
  logical_key: string
}

export async function getProjectAttachments(
  project: string,
  sessionId?: string,
): Promise<{ attachments: AttachmentListItem[] }> {
  const q =
    sessionId !== undefined && sessionId !== ""
      ? `?session_id=${encodeURIComponent(sessionId)}`
      : ""
  return request(`/projects/${encodeURIComponent(project)}/attachments${q}`)
}

export async function streamProcess(
  userInput: string,
  sessionId: string,
  project: string,
  agentMode: boolean,
  signal: AbortSignal,
  onEvent: (event: StreamEvent) => void,
  llmProvider?: string,
  metadata?: Record<string, unknown>,
): Promise<void> {
  const body: Record<string, unknown> = {
    user_input: userInput,
    session_id: sessionId,
    project,
    agent_mode: agentMode,
  }
  if (llmProvider) body.llm_provider = llmProvider
  if (metadata && Object.keys(metadata).length > 0) body.metadata = metadata

  const res = await fetch(`${API_BASE_URL}/process/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  })

  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText)
    throw new Error(`API ${res.status}: ${text}`)
  }

  const reader = res.body?.getReader()
  if (!reader) throw new Error("No response body")

  const decoder = new TextDecoder()
  let buffer = ""

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split("\n")
    buffer = lines.pop() ?? ""

    let currentEvent = ""
    let currentData = ""

    for (const line of lines) {
      if (line.startsWith("event: ")) {
        currentEvent = line.slice(7).trim()
      } else if (line.startsWith("data: ")) {
        currentData = line.slice(6)
      } else if (line === "" && currentEvent && currentData) {
        try {
          onEvent({
            event: currentEvent as StreamEvent["event"],
            data: JSON.parse(currentData),
          })
        } catch { /* skip malformed */ }
        currentEvent = ""
        currentData = ""
      }
    }
  }
}

export async function getRequestStatus(
  traceId: string,
): Promise<{ status: "completed" | "pending"; trace?: PipelineTrace }> {
  return request(`/requests/${encodeURIComponent(traceId)}/status`)
}

export async function getHealth(): Promise<{ status: string }> {
  return request<{ status: string }>("/health")
}

export async function getProjects(): Promise<{ projects: string[] }> {
  return request<{ projects: string[] }>("/projects")
}

export interface SessionInfo {
  id: string
  name: string
}

export async function getSessions(
  project: string,
): Promise<{ sessions: SessionInfo[] }> {
  return request<{ sessions: SessionInfo[] }>(
    `/projects/${encodeURIComponent(project)}/sessions`,
  )
}

export async function getSessionHistory(
  project: string,
  sessionId: string,
  limit = 50,
): Promise<{ entries: HistoryEntry[]; total: number }> {
  return request(
    `/projects/${encodeURIComponent(project)}/sessions/${sessionId}/history?limit=${limit}`,
  )
}

export async function renameSession(
  project: string,
  sessionId: string,
  name: string,
): Promise<{ session_id: string; name: string }> {
  return request(
    `/projects/${encodeURIComponent(project)}/sessions/${sessionId}`,
    { method: "PATCH", body: JSON.stringify({ name }) },
  )
}

export async function deleteSession(
  project: string,
  sessionId: string,
): Promise<{ deleted: string[]; session_id: string; project: string }> {
  return request(`/projects/${encodeURIComponent(project)}/sessions/${sessionId}`, {
    method: "DELETE",
  })
}

export async function createProject(
  name: string,
): Promise<{ created: string; path: string }> {
  return request("/projects", {
    method: "POST",
    body: JSON.stringify({ name }),
  })
}

export async function getProjectInfo(
  name: string,
): Promise<{ name: string; protected: boolean; session_count: number }> {
  return request(`/projects/${encodeURIComponent(name)}/info`)
}

export async function deleteProject(
  name: string,
): Promise<{ deleted: string }> {
  return request(`/projects/${encodeURIComponent(name)}?confirm=${encodeURIComponent(name)}`, {
    method: "DELETE",
  })
}

// Tools panel — per-project capability denylist + infra

export interface ToolScopeRow {
  capability: string
  description: string
  registry_enabled: boolean
  policy_enabled: boolean
  project_disabled: boolean
  ui_locked: boolean
}

export async function getProjectToolScope(project: string): Promise<{
  project: string
  disabled_capabilities: string[]
  tools: ToolScopeRow[]
}> {
  return request(`/projects/${encodeURIComponent(project)}/tool-scope`)
}

export async function patchProjectToolScope(
  project: string,
  disabledCapabilities: string[],
): Promise<{ project: string; disabled_capabilities: string[] }> {
  return request(`/projects/${encodeURIComponent(project)}/tool-scope`, {
    method: "PATCH",
    body: JSON.stringify({ disabled_capabilities: disabledCapabilities }),
  })
}

export interface InfraStatus {
  ap: string
  mcp_connected: string[]
  local_llm: Array<{ base: string; ok: boolean; models: string[] }>
  discord_bridge: {
    running: boolean
    detection: string
    start_available?: boolean
  }
}

export async function getInfraStatus(): Promise<InfraStatus> {
  return request("/infra/status")
}

export async function postStartDiscordBridge(): Promise<{
  success: boolean
  message?: string
  already_running?: boolean
  pid?: number
  log_file?: string
  error?: string
}> {
  return request("/infra/start/discord", { method: "POST" })
}

// Supervisor plans

export async function getPlans(
  status?: string,
): Promise<{ plans: PlanSummary[] }> {
  const q = status ? `?status=${encodeURIComponent(status)}` : ""
  return request(`/supervisor/plans${q}`)
}

export async function getPlan(id: string): Promise<ExecutionPlan> {
  return request(`/supervisor/plans/${encodeURIComponent(id)}`)
}

export async function deletePlan(id: string): Promise<{ deleted: string }> {
  return request(`/supervisor/plans/${encodeURIComponent(id)}`, {
    method: "DELETE",
  })
}

export async function approvePlan(
  id: string,
): Promise<{ message: string; plan: ExecutionPlan }> {
  return request(`/supervisor/plans/${encodeURIComponent(id)}/approve`, {
    method: "POST",
  })
}

export async function executePlan(id: string): Promise<Record<string, unknown>> {
  return request(`/supervisor/plans/${encodeURIComponent(id)}/execute`, {
    method: "POST",
  })
}

/** SSE stream for supervisor plan progress (step / plan_status). */
export async function streamSupervisorPlan(
  planId: string,
  signal: AbortSignal,
  onEvent: (data: SupervisorStreamPayload) => void,
): Promise<void> {
  const res = await fetch(
    `${API_BASE_URL}/supervisor/plans/${encodeURIComponent(planId)}/stream`,
    { signal, headers: { Accept: "text/event-stream" } },
  )

  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText)
    throw new Error(`API ${res.status}: ${text}`)
  }

  const reader = res.body?.getReader()
  if (!reader) throw new Error("No response body")

  const decoder = new TextDecoder()
  let buffer = ""

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split("\n")
    buffer = lines.pop() ?? ""

    let currentEvent = ""
    let currentData = ""

    for (const line of lines) {
      if (line.startsWith("event: ")) {
        currentEvent = line.slice(7).trim()
      } else if (line.startsWith("data: ")) {
        currentData = line.slice(6)
      } else if (line === "" && currentEvent && currentData) {
        try {
          const parsed = JSON.parse(currentData) as SupervisorStreamPayload
          onEvent(parsed)
        } catch {
          /* skip malformed */
        }
        currentEvent = ""
        currentData = ""
      }
    }
  }
}

export async function rewritePlan(id: string): Promise<ExecutionPlan> {
  return request(`/supervisor/plans/${encodeURIComponent(id)}/rewrite`, {
    method: "POST",
  })
}
