import { useState } from "react"
import type { AgentStepEvent, PipelineTrace, StreamStageEvent } from "@/types/api"

function fmt(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${Math.round(ms)}ms`
}

function stageToLine(s: StreamStageEvent): string {
  const t = s.timing_ms ? ` (${fmt(s.timing_ms)})` : ""
  switch (s.stage) {
    case "retrieval":
      return `Memory: ${s.has_memory ? "retrieved context" : "no context found"}${t}`
    case "decision":
      return `Decision: ${s.mode?.toUpperCase()} (${s.confidence?.toFixed(2)}) — ${s.reason}${t}`
    case "constraint": {
      const parts = [s.allowed ? "allowed" : "blocked"]
      if (s.content_safety_flag) parts.push("safety flagged")
      if (s.agent_mode_needed) parts.push("needs agent mode")
      return `Constraint: ${parts.join(" · ")}${t}`
    }
    case "execution":
      return `${s.capability_used ? `Tool: ${s.capability_used} → ` : ""}${s.success ? "success" : "failed"}${t}`
    case "verification":
      return `Verification: ${s.passed ? "passed" : "failed"} (${s.quality_score?.toFixed(2)})${
        s.issues?.length ? ` — ${s.issues.join(", ")}` : ""
      }${t}`
    default:
      return `${s.stage}${t}`
  }
}

function agentStepBodyForStream(step: AgentStepEvent): string {
  const tool = step.tool ?? ""
  switch (step.action) {
    case "tool_call": {
      const argsPreview = step.args
        ? Object.entries(step.args)
            .map(([k, v]) => {
              const s = typeof v === "string" ? v : JSON.stringify(v)
              return s.length > 40 ? `${k}="${s.slice(0, 40)}..."` : `${k}="${s}"`
            })
            .join(", ")
        : ""
      return `${tool}(${argsPreview})`
    }
    case "tool_result":
      return `${tool} → ${step.success ? "ok" : "failed"}${step.preview ? ` — ${step.preview.slice(0, 80)}` : ""}`
    case "blocked":
      return `${tool}${step.preview ? ` — ${step.preview}` : ""}`
    case "thinking":
      return "…"
    default:
      return String(step.action)
  }
}

function buildLines(trace: PipelineTrace): string[] {
  const lines: string[] = []
  const { decision, constraint, execution, verification, timing_ms, context } = trace

  if (context.memory) lines.push(`Memory: retrieved context`)
  lines.push(`Decision: ${decision.mode.toUpperCase()} (${decision.confidence.toFixed(2)}) — ${decision.reason}`)
  if (decision.preferred_capability) lines.push(`Capability: ${decision.preferred_capability}`)

  const cParts = [constraint.allowed ? "allowed" : "blocked"]
  if (constraint.content_safety_flag) cParts.push(`safety: ${constraint.content_safety_category}`)
  if (constraint.low_confidence_flag) cParts.push("low confidence")
  if (constraint.unresolved) cParts.push("unresolved")
  if (constraint.agent_mode_needed) cParts.push("needs agent mode")
  lines.push(`Constraint: ${cParts.join(" · ")}`)

  if (execution.metadata?.agent_loop) {
    const meta = execution.metadata
    lines.push(
      `Agent loop: ${meta.iterations ?? "?"} iterations, ${meta.total_tool_calls ?? "?"} tool calls, ${meta.elapsed_seconds ?? "?"}s`
    )
  }

  if (execution.capability_used) {
    lines.push(`Tool: ${execution.capability_used} → ${execution.success ? "success" : "failed"}`)
  }

  if (verification) {
    const vParts = [verification.passed ? "passed" : "failed", `(${verification.quality_score.toFixed(2)})`]
    if (verification.issues.length > 0) vParts.push(verification.issues.join(", "))
    lines.push(`Verification: ${vParts.join(" ")}`)
  }

  if (Object.keys(timing_ms).length > 0) {
    const parts = Object.entries(timing_ms).filter(([k]) => k !== "total").map(([k, v]) => `${k} ${fmt(v)}`)
    lines.push(`Timing: ${parts.join(" · ")}`)
  }

  return lines
}

interface ActivityLogProps {
  trace?: PipelineTrace
  stages?: StreamStageEvent[]
  agentSteps?: AgentStepEvent[]
  isStreaming?: boolean
}

export function ActivityLog({ trace, stages, agentSteps, isStreaming }: ActivityLogProps) {
  const [open, setOpen] = useState(false)

  const hasStages = stages && stages.length > 0
  const hasAgentSteps = agentSteps && agentSteps.length > 0

  if (isStreaming && (hasStages || hasAgentSteps)) {
    return (
      <div className="mt-0.5 pl-1">
        <div className="flex items-center gap-1 text-xs text-muted-foreground">
          <span className="text-[10px] leading-none animate-pulse">●</span>
          <span className="font-mono">running...</span>
        </div>
        <div className="mt-1 max-h-48 overflow-y-auto pl-3 text-xs text-muted-foreground font-mono leading-5 space-y-px">
          {hasStages && (
            <div className="mb-1">
              <div className="text-[9px] uppercase tracking-wider text-muted-foreground/70 font-sans mb-0.5">
                Pipeline
              </div>
              {stages!.map((s, i) => (
                <div key={`s-${i}`}>{stageToLine(s)}</div>
              ))}
            </div>
          )}
          {hasAgentSteps && (
            <div className={hasStages ? "mt-1.5 pt-1 border-t border-border/30" : ""}>
              <div className="text-[9px] uppercase tracking-wider text-muted-foreground/70 font-sans mb-0.5">
                Agent
              </div>
              {agentSteps!.map((step, i) => (
                <div key={`a-${i}`} className="flex items-start gap-1.5 min-w-0">
                  <span className="shrink-0 text-[9px] font-mono px-1 py-px rounded bg-muted/80 text-muted-foreground border border-border/40">
                    {step.action}
                  </span>
                  <span className="min-w-0 break-words">
                    <span className="text-muted-foreground/80">[{step.iteration}]</span>{" "}
                    {agentStepBodyForStream(step)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    )
  }

  if (!trace) return null

  const { decision, execution, timing_ms } = trace
  const mode = decision.mode
  const cap = execution.capability_used ?? decision.preferred_capability
  const conf = decision.confidence.toFixed(2)
  const total = timing_ms.total ? fmt(timing_ms.total) : ""
  const summary = [mode, cap, conf, total].filter(Boolean).join(" · ")

  return (
    <div className="mt-0.5 pl-1">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition-colors cursor-pointer"
      >
        <span className="text-[10px] leading-none">{open ? "▾" : "▸"}</span>
        <span className="font-mono">{summary}</span>
      </button>

      {open && (
        <div className="mt-1 pl-3 text-xs text-muted-foreground font-mono leading-5 space-y-px">
          {buildLines(trace).map((line, i) => (
            <div key={i}>{line}</div>
          ))}
        </div>
      )}
    </div>
  )
}
