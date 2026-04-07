import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import {
  ArrowLeft,
  Check,
  Loader2,
  Play,
  RefreshCw,
  Sparkles,
  Trash2,
  X,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import {
  getPlans,
  getPlan,
  deletePlan as apiDeletePlan,
  approvePlan as apiApprovePlan,
  executePlan as apiExecutePlan,
  rewritePlan as apiRewritePlan,
  streamSupervisorPlan,
} from "@/lib/api"
import type {
  ExecutionPlan,
  PlanSummary,
  PlanStatus,
  SubTask,
  SubTaskStatus,
} from "@/types/api"

function relativeTime(iso: string): string {
  if (!iso) return ""
  const diff = Date.now() - new Date(iso).getTime()
  const mins = Math.floor(diff / 60_000)
  if (mins < 1) return "just now"
  if (mins < 60) return `${mins}m ago`
  const hrs = Math.floor(mins / 60)
  if (hrs < 24) return `${hrs}h ago`
  return `${Math.floor(hrs / 24)}d ago`
}

function statusBadge(status: PlanStatus | SubTaskStatus) {
  const map: Record<string, string> = {
    draft: "bg-muted text-muted-foreground",
    approved: "bg-blue-500/15 text-blue-700 dark:text-blue-400",
    active: "bg-yellow-500/15 text-yellow-700 dark:text-yellow-400",
    running: "bg-yellow-500/15 text-yellow-700 dark:text-yellow-400",
    completed: "bg-green-500/15 text-green-700 dark:text-green-400",
    passed: "bg-green-500/15 text-green-700 dark:text-green-400",
    failed: "bg-red-500/15 text-red-700 dark:text-red-400",
    cancelled: "bg-muted text-muted-foreground line-through",
    skipped: "bg-muted text-muted-foreground",
    pending: "bg-muted text-muted-foreground",
  }
  return map[status] ?? "bg-muted text-muted-foreground"
}

function workerBadge(worker: string) {
  const map: Record<string, string> = {
    llm: "bg-purple-500/15 text-purple-700 dark:text-purple-400",
    filesystem: "bg-blue-500/15 text-blue-700 dark:text-blue-400",
    terminal: "bg-amber-500/15 text-amber-700 dark:text-amber-400",
    browser: "bg-teal-500/15 text-teal-700 dark:text-teal-400",
  }
  return map[worker] ?? "bg-muted text-muted-foreground"
}

// ---------------------------------------------------------------------------
// List view
// ---------------------------------------------------------------------------

function PlansList({
  plans,
  onSelect,
  onDelete,
  onRefresh,
  loading,
}: {
  plans: PlanSummary[]
  onSelect: (id: string) => void
  onDelete: (id: string) => void
  onRefresh: () => void
  loading: boolean
}) {
  const [confirmId, setConfirmId] = useState<string | null>(null)

  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center justify-between px-3 py-1.5 border-b">
        <span className="text-[10px] text-muted-foreground uppercase tracking-wide">
          {plans.length} plan{plans.length !== 1 ? "s" : ""}
        </span>
        <Button
          variant="ghost"
          size="icon"
          className="h-5 w-5"
          onClick={onRefresh}
          disabled={loading}
        >
          <RefreshCw className={`h-3 w-3 ${loading ? "animate-spin" : ""}`} />
        </Button>
      </div>

      <div className="flex-1 overflow-y-auto">
        {plans.length === 0 && (
          <p className="text-xs text-muted-foreground text-center py-8">
            No plans yet.
          </p>
        )}
        {plans.map((p) => (
          <div
            key={p.plan_id}
            className="group px-3 py-2 border-b border-border/30 hover:bg-accent/30 cursor-pointer transition-colors"
            onClick={() => onSelect(p.plan_id)}
          >
            <div className="flex items-center gap-1.5 mb-0.5">
              <span
                className={`text-[10px] font-mono px-1 py-0.5 rounded ${statusBadge(p.status)} ${
                  p.status === "active" ? "animate-pulse" : ""
                }`}
              >
                {p.status}
              </span>
              <span className="text-[10px] text-muted-foreground ml-auto">
                {relativeTime(p.created_at)}
              </span>
            </div>
            <p className="text-xs truncate">{p.goal}</p>
            <div className="flex items-center justify-between mt-0.5">
              <span className="text-[10px] text-muted-foreground">
                {p.subtask_count} step{p.subtask_count !== 1 ? "s" : ""}
              </span>
              {confirmId === p.plan_id ? (
                <div className="flex gap-0.5">
                  <Button
                    variant="ghost"
                    size="icon"
                    className="h-5 w-5 text-destructive"
                    onClick={(e) => {
                      e.stopPropagation()
                      onDelete(p.plan_id)
                      setConfirmId(null)
                    }}
                  >
                    <Check className="h-3 w-3" />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="h-5 w-5"
                    onClick={(e) => {
                      e.stopPropagation()
                      setConfirmId(null)
                    }}
                  >
                    <X className="h-3 w-3" />
                  </Button>
                </div>
              ) : (
                <button
                  className="opacity-0 group-hover:opacity-100 transition-opacity p-0.5 rounded text-muted-foreground hover:text-destructive"
                  onClick={(e) => {
                    e.stopPropagation()
                    setConfirmId(p.plan_id)
                  }}
                  title="Delete plan"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Detail view
// ---------------------------------------------------------------------------

type LiveLogEntry = { ts: string; text: string }

function PlanDetail({
  plan,
  onBack,
  onApprove,
  onExecute,
  onRewrite,
  onDelete,
  busy,
  liveLog,
  streamError,
  isExecuting,
}: {
  plan: ExecutionPlan
  onBack: () => void
  onApprove: () => void
  onExecute: () => void
  onRewrite: () => void
  onDelete: () => void
  busy: boolean
  liveLog: LiveLogEntry[]
  streamError: string | null
  isExecuting: boolean
}) {
  const [confirmDelete, setConfirmDelete] = useState(false)
  const s = plan.status

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center gap-1 px-2 py-1.5 border-b shrink-0">
        <Button variant="ghost" size="icon" className="h-6 w-6" onClick={onBack}>
          <ArrowLeft className="h-3.5 w-3.5" />
        </Button>
        <span
          className={`text-[10px] font-mono px-1.5 py-0.5 rounded ${statusBadge(s)} ${
            s === "active" ? "animate-pulse" : ""
          }`}
        >
          {s}
        </span>
        <span className="text-[10px] text-muted-foreground font-mono ml-auto truncate">
          {plan.plan_id}
        </span>
      </div>

      {/* Body */}
      <div className="flex-1 overflow-y-auto px-3 py-2 space-y-3">
        {/* Goal / Why / Done */}
        <div className="space-y-1.5">
          <div>
            <span className="text-[10px] text-muted-foreground uppercase tracking-wide">Goal</span>
            <p className="text-xs mt-0.5">{plan.goal}</p>
          </div>
          {plan.why && (
            <div>
              <span className="text-[10px] text-muted-foreground uppercase tracking-wide">Why</span>
              <p className="text-xs mt-0.5">{plan.why}</p>
            </div>
          )}
          {plan.done && (
            <div>
              <span className="text-[10px] text-muted-foreground uppercase tracking-wide">Done</span>
              <p className="text-xs mt-0.5">{plan.done}</p>
            </div>
          )}
          {plan.stack && (
            <div>
              <span className="text-[10px] text-muted-foreground uppercase tracking-wide">Stack</span>
              <p className="text-xs font-mono mt-0.5">{plan.stack}</p>
            </div>
          )}
        </div>

        {/* Subtasks */}
        <div>
          <span className="text-[10px] text-muted-foreground uppercase tracking-wide">
            Steps ({plan.subtasks.length})
          </span>
          <div className="mt-1 space-y-1">
            {plan.subtasks.map((st, i) => (
              <div
                key={st.id}
                className="rounded px-2 py-1.5 bg-muted/30 text-xs space-y-0.5"
              >
                <div className="flex items-center gap-1.5">
                  <span className="text-muted-foreground font-mono text-[10px] w-4 shrink-0 text-right">
                    {i + 1}
                  </span>
                  <span className={`text-[10px] font-mono px-1 py-0.5 rounded ${workerBadge(st.worker)}`}>
                    {st.worker}
                  </span>
                  <span className={`text-[10px] font-mono px-1 py-0.5 rounded ml-auto ${statusBadge(st.status)}`}>
                    {st.status}
                  </span>
                </div>
                <p className="pl-5">{st.description}</p>
                {st.result && (
                  <p className="pl-5 text-[10px] text-muted-foreground font-mono truncate">
                    {st.result.slice(0, 120)}
                  </p>
                )}
                {st.error && (
                  <p className="pl-5 text-[10px] text-red-500 font-mono truncate">
                    {st.error.slice(0, 120)}
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>

        {(isExecuting || liveLog.length > 0 || streamError) && (
          <div>
            <span className="text-[10px] text-muted-foreground uppercase tracking-wide">
              Live activity
            </span>
            {streamError && (
              <p className="text-[10px] text-red-500 mt-1 font-mono">{streamError}</p>
            )}
            <div className="mt-1 max-h-32 overflow-y-auto rounded border border-border/40 bg-muted/20 px-2 py-1 space-y-0.5">
              {liveLog.length === 0 && isExecuting && !streamError && (
                <p className="text-[10px] text-muted-foreground">Waiting for steps…</p>
              )}
              {liveLog.map((row, i) => (
                <p key={`${row.ts}-${i}`} className="text-[10px] font-mono text-muted-foreground leading-tight">
                  <span className="text-muted-foreground/70">{row.ts.slice(11, 19)}</span>{" "}
                  {row.text}
                </p>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Actions */}
      <div className="shrink-0 border-t px-3 py-2 flex flex-wrap gap-1.5">
        {s === "draft" && (
          <Button size="sm" className="h-7 text-xs gap-1" onClick={onApprove} disabled={busy}>
            <Check className="h-3 w-3" /> Approve
          </Button>
        )}
        {s === "approved" && (
          <Button size="sm" className="h-7 text-xs gap-1" onClick={onExecute} disabled={busy}>
            {isExecuting ? (
              <Loader2 className="h-3 w-3 animate-spin" />
            ) : (
              <Play className="h-3 w-3" />
            )}{" "}
            Execute
          </Button>
        )}
        {s !== "active" && (
          <Button
            variant="outline"
            size="sm"
            className="h-7 text-xs gap-1"
            onClick={onRewrite}
            disabled={busy}
          >
            {busy ? <Loader2 className="h-3 w-3 animate-spin" /> : <Sparkles className="h-3 w-3" />}
            AI Rewrite
          </Button>
        )}
        {s !== "active" && (
          confirmDelete ? (
            <div className="flex gap-1 ml-auto">
              <Button
                variant="destructive"
                size="sm"
                className="h-7 text-xs"
                onClick={onDelete}
              >
                Confirm
              </Button>
              <Button
                variant="outline"
                size="sm"
                className="h-7 text-xs"
                onClick={() => setConfirmDelete(false)}
              >
                Cancel
              </Button>
            </div>
          ) : (
            <Button
              variant="ghost"
              size="sm"
              className="h-7 text-xs gap-1 text-destructive hover:text-destructive ml-auto"
              onClick={() => setConfirmDelete(true)}
            >
              <Trash2 className="h-3 w-3" /> Delete
            </Button>
          )
        )}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Main panel
// ---------------------------------------------------------------------------

type StepOverlay = Partial<Pick<SubTask, "status" | "result" | "error">>

export function PlansPanel() {
  const [plans, setPlans] = useState<PlanSummary[]>([])
  const [selectedPlan, setSelectedPlan] = useState<ExecutionPlan | null>(null)
  const [loading, setLoading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [executingPlanId, setExecutingPlanId] = useState<string | null>(null)
  const [liveLog, setLiveLog] = useState<LiveLogEntry[]>([])
  const [streamError, setStreamError] = useState<string | null>(null)
  const [stepOverlay, setStepOverlay] = useState<Record<string, StepOverlay>>({})
  const streamAbortRef = useRef<AbortController | null>(null)

  const fetchPlans = useCallback(async () => {
    setLoading(true)
    try {
      const res = await getPlans()
      setPlans(res.plans)
    } catch {
      setPlans([])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchPlans()
  }, [fetchPlans])

  const handleSelect = useCallback(async (id: string) => {
    try {
      const plan = await getPlan(id)
      setSelectedPlan(plan)
    } catch { /* ignore */ }
  }, [])

  const handleDelete = useCallback(
    async (id: string) => {
      await apiDeletePlan(id)
      if (selectedPlan?.plan_id === id) setSelectedPlan(null)
      fetchPlans()
    },
    [selectedPlan, fetchPlans],
  )

  const handleApprove = useCallback(async () => {
    if (!selectedPlan) return
    setBusy(true)
    try {
      const res = await apiApprovePlan(selectedPlan.plan_id)
      setSelectedPlan(res.plan)
      fetchPlans()
    } finally {
      setBusy(false)
    }
  }, [selectedPlan, fetchPlans])

  const displayPlan = useMemo((): ExecutionPlan | null => {
    if (!selectedPlan) return null
    if (Object.keys(stepOverlay).length === 0) return selectedPlan
    return {
      ...selectedPlan,
      subtasks: selectedPlan.subtasks.map((st) => {
        const o = stepOverlay[st.id]
        return o ? { ...st, ...o } : st
      }),
    }
  }, [selectedPlan, stepOverlay])

  const handleExecute = useCallback(async () => {
    if (!selectedPlan) return
    const planId = selectedPlan.plan_id
    streamAbortRef.current?.abort()
    const ac = new AbortController()
    streamAbortRef.current = ac

    setStepOverlay({})
    setLiveLog([])
    setStreamError(null)
    setExecutingPlanId(planId)
    setBusy(true)

    const streamPromise = streamSupervisorPlan(planId, ac.signal, (data) => {
      if (data.event === "step" && data.step_id) {
        setStepOverlay((prev) => ({
          ...prev,
          [data.step_id!]: {
            ...prev[data.step_id!],
            ...(data.status ? { status: data.status as SubTaskStatus } : {}),
            ...(data.result_preview ? { result: data.result_preview } : {}),
            ...(data.error ? { error: data.error } : {}),
          },
        }))
        const status = data.status ?? ""
        const desc = data.description ?? ""
        const line = [status, desc].filter(Boolean).join(" — ") || "step"
        setLiveLog((prev) => [...prev.slice(-99), { ts: data.timestamp, text: line }])
      }
    }).catch((e: Error) => {
      if (e.name !== "AbortError") {
        setStreamError(e.message || String(e))
      }
    })

    await new Promise((r) => setTimeout(r, 50))

    try {
      await apiExecutePlan(planId)
    } catch (e) {
      ac.abort()
      await streamPromise.catch(() => {})
      setStreamError((prev) => prev || (e instanceof Error ? e.message : String(e)))
      try {
        const updated = await getPlan(planId)
        setSelectedPlan(updated)
      } catch {
        /* ignore */
      }
      fetchPlans()
      setStepOverlay({})
      setExecutingPlanId(null)
      setBusy(false)
      return
    }

    ac.abort()
    await streamPromise.catch(() => {})

    try {
      const updated = await getPlan(planId)
      setSelectedPlan(updated)
    } catch {
      /* ignore */
    }
    setStepOverlay({})
    fetchPlans()
    setExecutingPlanId(null)
    setBusy(false)
  }, [selectedPlan, fetchPlans])

  const handleRewrite = useCallback(async () => {
    if (!selectedPlan) return
    setBusy(true)
    try {
      const updated = await apiRewritePlan(selectedPlan.plan_id)
      setSelectedPlan(updated)
      fetchPlans()
    } finally {
      setBusy(false)
    }
  }, [selectedPlan, fetchPlans])

  if (selectedPlan && displayPlan) {
    return (
      <PlanDetail
        plan={displayPlan}
        onBack={() => {
          streamAbortRef.current?.abort()
          setSelectedPlan(null)
        }}
        onApprove={handleApprove}
        onExecute={handleExecute}
        onRewrite={handleRewrite}
        onDelete={() => handleDelete(selectedPlan.plan_id)}
        busy={busy}
        liveLog={liveLog}
        streamError={streamError}
        isExecuting={executingPlanId === selectedPlan.plan_id}
      />
    )
  }

  return (
    <PlansList
      plans={plans}
      onSelect={handleSelect}
      onDelete={handleDelete}
      onRefresh={fetchPlans}
      loading={loading}
    />
  )
}
