import { useState } from "react"
import { ChevronRight, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import type {
  PipelineTrace,
  DecisionResult,
  ConstraintResult,
  ExecutionResult,
  VerificationResult,
  FormulaContext,
  TokenUsageSummary,
} from "@/types/api"

interface PipelinePanelProps {
  trace: PipelineTrace | null
  onClose: () => void
  hideCloseButton?: boolean
}

function fmt(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${Math.round(ms)}ms`
}

function Section({
  title,
  badge,
  badgeColor,
  defaultOpen = false,
  children,
}: {
  title: string
  badge?: string
  badgeColor?: string
  defaultOpen?: boolean
  children: React.ReactNode
}) {
  const [open, setOpen] = useState(defaultOpen)

  return (
    <div className="border-b border-border/50 last:border-b-0">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-1.5 w-full px-3 py-2 text-xs font-medium hover:bg-accent/30 transition-colors"
      >
        <ChevronRight
          className={`h-3 w-3 shrink-0 transition-transform ${open ? "rotate-90" : ""}`}
        />
        <span>{title}</span>
        {badge && (
          <span
            className={`ml-auto font-mono text-[10px] px-1.5 py-0.5 rounded ${
              badgeColor ?? "bg-muted text-muted-foreground"
            }`}
          >
            {badge}
          </span>
        )}
      </button>
      {open && <div className="px-3 pb-2.5">{children}</div>}
    </div>
  )
}

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex gap-2 text-xs py-0.5">
      <span className="text-muted-foreground shrink-0 w-24">{label}</span>
      <span className="text-foreground font-mono break-all">{value}</span>
    </div>
  )
}

function ContextSection({ ctx }: { ctx: FormulaContext }) {
  return (
    <Section title="Context" badge={ctx.trace_id.slice(0, 8)}>
      <Row label="Task" value={ctx.task} />
      <Row label="Why" value={ctx.why || "—"} />
      <Row label="Goal" value={ctx.goal || "—"} />
      <Row label="Agent mode" value={ctx.agent_mode ? "ON" : "OFF"} />
      <Row label="Project" value={ctx.project || "—"} />
      <Row label="Project dir" value={ctx.project_dir || "—"} />
      {ctx.memory && (
        <div className="mt-1.5">
          <span className="text-[10px] text-muted-foreground uppercase tracking-wide">
            Memory context
          </span>
          <div className="mt-0.5 text-xs font-mono bg-muted/40 rounded px-2 py-1.5 max-h-28 overflow-y-auto whitespace-pre-wrap text-muted-foreground leading-relaxed">
            {ctx.memory.slice(0, 600)}
            {ctx.memory.length > 600 && "…"}
          </div>
        </div>
      )}
    </Section>
  )
}

function DecisionSection({ d }: { d: DecisionResult }) {
  const color =
    d.confidence >= 0.85
      ? "bg-green-500/15 text-green-700 dark:text-green-400"
      : d.confidence >= 0.6
        ? "bg-yellow-500/15 text-yellow-700 dark:text-yellow-400"
        : "bg-red-500/15 text-red-700 dark:text-red-400"

  return (
    <Section title="Decision" badge={`${d.mode.toUpperCase()} ${d.confidence.toFixed(2)}`} badgeColor={color} defaultOpen>
      <Row label="Mode" value={d.mode.toUpperCase()} />
      <Row label="Confidence" value={d.confidence.toFixed(3)} />
      <Row label="Reason" value={d.reason} />
      <Row label="Intent" value={d.intent_summary} />
      <Row label="Capability" value={d.preferred_capability ?? "—"} />
      <Row label="External data" value={d.needs_external_data ? "yes" : "no"} />
      {d.direct_answer && <Row label="Direct answer" value="(present)" />}
      {d.clarification_question && <Row label="Clarification" value={d.clarification_question} />}
      {d.tool_args && Object.keys(d.tool_args).length > 0 && (
        <Row label="Tool args" value={JSON.stringify(d.tool_args)} />
      )}
      {d.plan_id && <Row label="Plan ID" value={d.plan_id} />}
    </Section>
  )
}

function ConstraintSection({ c }: { c: ConstraintResult }) {
  const color = c.allowed
    ? "bg-green-500/15 text-green-700 dark:text-green-400"
    : "bg-red-500/15 text-red-700 dark:text-red-400"

  return (
    <Section title="Constraint" badge={c.allowed ? "ALLOWED" : "BLOCKED"} badgeColor={color}>
      <Row label="Allowed" value={c.allowed ? "yes" : "no"} />
      <Row label="Reason" value={c.reason} />
      <Row label="Approval" value={c.approval_required} />
      <Row label="Original mode" value={c.original_mode.toUpperCase()} />
      <Row label="Original intent" value={c.original_intent} />
      {c.allowed_capabilities.length > 0 && (
        <Row label="Capabilities" value={c.allowed_capabilities.join(", ")} />
      )}
      {c.unresolved && <Row label="Unresolved" value="yes" />}
      {c.low_confidence_flag && <Row label="Low confidence" value="flagged" />}
      {c.agent_mode_needed && <Row label="Agent needed" value="yes" />}
      {c.content_safety_flag && (
        <Row label="Safety" value={`flagged: ${c.content_safety_category}`} />
      )}
      {c.feasibility && <Row label="Feasibility" value={c.feasibility} />}
    </Section>
  )
}

function ExecutionSection({ e }: { e: ExecutionResult }) {
  const color = e.success
    ? "bg-green-500/15 text-green-700 dark:text-green-400"
    : "bg-red-500/15 text-red-700 dark:text-red-400"

  return (
    <Section title="Execution" badge={e.success ? "SUCCESS" : "FAILED"} badgeColor={color}>
      <Row label="Mode used" value={e.mode_used.toUpperCase()} />
      <Row label="Capability" value={e.capability_used ?? "—"} />
      <Row label="Success" value={e.success ? "yes" : "no"} />
      {e.metadata && Object.keys(e.metadata).length > 0 && (
        <div className="mt-1.5">
          <span className="text-[10px] text-muted-foreground uppercase tracking-wide">
            Metadata
          </span>
          <div className="mt-0.5 text-xs font-mono bg-muted/40 rounded px-2 py-1.5 max-h-28 overflow-y-auto whitespace-pre-wrap text-muted-foreground">
            {JSON.stringify(e.metadata, null, 2)}
          </div>
        </div>
      )}
    </Section>
  )
}

function VerificationSection({ v }: { v: VerificationResult }) {
  const color = v.passed
    ? "bg-green-500/15 text-green-700 dark:text-green-400"
    : "bg-red-500/15 text-red-700 dark:text-red-400"

  return (
    <Section title="Verification" badge={`${v.passed ? "PASSED" : "FAILED"} ${v.quality_score.toFixed(2)}`} badgeColor={color}>
      <Row label="Passed" value={v.passed ? "yes" : "no"} />
      <Row label="Quality" value={v.quality_score.toFixed(3)} />
      <Row label="Recommend" value={v.recommendation} />
      {v.issues.length > 0 && (
        <div className="mt-1">
          <span className="text-[10px] text-muted-foreground uppercase tracking-wide">Issues</span>
          <ul className="mt-0.5 text-xs text-muted-foreground space-y-0.5 pl-3 list-disc">
            {v.issues.map((issue, i) => (
              <li key={i}>{issue}</li>
            ))}
          </ul>
        </div>
      )}
    </Section>
  )
}

function TimingSection({ timing }: { timing: Record<string, number> }) {
  const total = timing.total
  const stages = Object.entries(timing).filter(([k]) => k !== "total")

  return (
    <Section title="Timing" badge={total ? fmt(total) : "—"}>
      {stages.map(([k, v]) => (
        <div key={k} className="flex items-center gap-2 text-xs py-0.5">
          <span className="text-muted-foreground w-24 shrink-0">{k}</span>
          <div className="flex-1 h-1.5 bg-muted rounded-full overflow-hidden">
            <div
              className="h-full bg-primary/60 rounded-full"
              style={{ width: `${total ? Math.min((v / total) * 100, 100) : 0}%` }}
            />
          </div>
          <span className="font-mono text-foreground w-14 text-right">{fmt(v)}</span>
        </div>
      ))}
      {total && (
        <div className="flex items-center gap-2 text-xs py-0.5 mt-1 border-t border-border/30 pt-1">
          <span className="text-muted-foreground w-24 shrink-0 font-medium">Total</span>
          <span className="font-mono text-foreground ml-auto">{fmt(total)}</span>
        </div>
      )}
    </Section>
  )
}

function fmtCost(usd: number): string {
  if (usd < 0.01) return `$${usd.toFixed(4)}`
  return `$${usd.toFixed(2)}`
}

function TokenSection({ usage }: { usage: TokenUsageSummary }) {
  const warn = usage.total_tokens > 30000
  return (
    <Section title="Tokens" badge={`${usage.total_tokens.toLocaleString()} tok`}>
      <div className="space-y-1 text-xs">
        <div className="flex justify-between">
          <span className="text-muted-foreground">Prompt</span>
          <span className="font-mono">{usage.prompt_tokens.toLocaleString()}</span>
        </div>
        <div className="flex justify-between">
          <span className="text-muted-foreground">Completion</span>
          <span className="font-mono">{usage.completion_tokens.toLocaleString()}</span>
        </div>
        <div className="flex justify-between">
          <span className="text-muted-foreground">Total</span>
          <span className={`font-mono font-medium ${warn ? "text-yellow-500" : ""}`}>
            {usage.total_tokens.toLocaleString()}
          </span>
        </div>
        <div className="flex justify-between">
          <span className="text-muted-foreground">LLM calls</span>
          <span className="font-mono">{usage.call_count}</span>
        </div>
        {usage.estimated_cost_usd != null && (
          <div className="flex justify-between border-t border-border/30 pt-1 mt-1">
            <span className="text-muted-foreground">Est. cost</span>
            <span className="font-mono">{fmtCost(usage.estimated_cost_usd)}</span>
          </div>
        )}
        {warn && (
          <div className="text-yellow-500 text-[10px] mt-1">
            High token usage for a single request
          </div>
        )}
      </div>
    </Section>
  )
}

export function PipelinePanel({ trace, onClose, hideCloseButton }: PipelinePanelProps) {
  if (!trace) {
    return (
      <div className="flex flex-col h-full">
        {!hideCloseButton && (
          <div className="flex items-center justify-between px-3 h-10 border-b shrink-0">
            <span className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Pipeline
            </span>
            <Button variant="ghost" size="icon" className="h-6 w-6" onClick={onClose}>
              <X className="h-3 w-3" />
            </Button>
          </div>
        )}
        <div className="flex-1 flex items-center justify-center p-4">
          <p className="text-xs text-muted-foreground text-center">
            Click an AP message to inspect its pipeline trace.
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col h-full">
      {!hideCloseButton && (
        <div className="flex items-center justify-between px-3 h-10 border-b shrink-0">
          <span className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Pipeline
          </span>
          <Button variant="ghost" size="icon" className="h-6 w-6" onClick={onClose}>
            <X className="h-3 w-3" />
          </Button>
        </div>
      )}

      <div className="flex-1 overflow-y-auto">
        <ContextSection ctx={trace.context} />
        <DecisionSection d={trace.decision} />
        <ConstraintSection c={trace.constraint} />
        <ExecutionSection e={trace.execution} />
        {trace.verification && <VerificationSection v={trace.verification} />}
        <TimingSection timing={trace.timing_ms} />
        {trace.token_usage && trace.token_usage.total_tokens > 0 && (
          <TokenSection usage={trace.token_usage} />
        )}
      </div>
    </div>
  )
}
