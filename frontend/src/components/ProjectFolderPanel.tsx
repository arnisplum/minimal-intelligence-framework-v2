import { useCallback, useEffect, useState } from "react"
import { ChevronDown, FolderOpen } from "lucide-react"
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible"
import { cn } from "@/lib/utils"
import { getProjectAttachments, type AttachmentListItem } from "@/lib/api"

export type ProjectFolderFilter = "all_project" | "this_session"

function formatBytes(n: number): string {
  if (!Number.isFinite(n) || n < 0) return "—"
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / (1024 * 1024)).toFixed(1)} MB`
}

/**
 * Per-project file hub — lists chat uploads from `attachments/index.jsonl`.
 */
export function ProjectFolderPanel({
  projectName,
  sessionId,
  className,
}: {
  projectName: string
  sessionId: string
  className?: string
}) {
  const [filter, setFilter] = useState<ProjectFolderFilter>("all_project")
  const [items, setItems] = useState<AttachmentListItem[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const sid =
        filter === "this_session" && sessionId.trim() ? sessionId : undefined
      const res = await getProjectAttachments(projectName, sid)
      setItems(res.attachments ?? [])
    } catch (e) {
      setItems([])
      setError(e instanceof Error ? e.message : "Could not load files")
    } finally {
      setLoading(false)
    }
  }, [projectName, sessionId, filter])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    const onChange = () => void load()
    window.addEventListener("ap-attachments-changed", onChange)
    window.addEventListener("focus", onChange)
    return () => {
      window.removeEventListener("ap-attachments-changed", onChange)
      window.removeEventListener("focus", onChange)
    }
  }, [load])

  return (
    <Collapsible
      defaultOpen
      className={cn(
        "flex flex-col min-h-0 flex-1 border-t border-border/60 px-3 py-2",
        className
      )}
    >
      <CollapsibleTrigger className="flex w-full shrink-0 items-center gap-1 text-left text-xs font-medium text-muted-foreground uppercase tracking-wide hover:text-foreground">
        <ChevronDown className="h-3 w-3 shrink-0 opacity-60" />
        <FolderOpen className="h-3 w-3 shrink-0 opacity-80" />
        <span>Project folder</span>
      </CollapsibleTrigger>
      <CollapsibleContent className="flex flex-col min-h-0 flex-1 overflow-hidden pt-2 pb-1 data-[ending-style]:animate-out">
        <div className="mb-2 flex shrink-0 gap-0.5 rounded-md border border-border/50 bg-muted/30 p-0.5">
          <button
            type="button"
            onClick={(e) => {
              e.preventDefault()
              setFilter("all_project")
            }}
            className={cn(
              "flex-1 rounded px-1.5 py-1 text-[10px] font-medium transition-colors",
              filter === "all_project"
                ? "bg-background text-foreground shadow-sm"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            All project
          </button>
          <button
            type="button"
            onClick={(e) => {
              e.preventDefault()
              setFilter("this_session")
            }}
            className={cn(
              "flex-1 rounded px-1.5 py-1 text-[10px] font-medium transition-colors",
              filter === "this_session"
                ? "bg-background text-foreground shadow-sm"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            This session
          </button>
        </div>
        <p className="text-[10px] text-muted-foreground leading-relaxed shrink-0">
          Chat uploads for <span className="font-medium text-foreground">{projectName}</span>
          {filter === "this_session" && sessionId ? (
            <>
              {" "}
              <span className="font-mono opacity-90" title={sessionId}>
                ({sessionId.length > 14 ? `${sessionId.slice(0, 12)}…` : sessionId})
              </span>
            </>
          ) : filter === "this_session" ? (
            <> — pick a session</>
          ) : null}
          .
        </p>
        <div className="mt-2 min-h-0 flex-1 overflow-y-auto rounded-md border border-border/80 bg-muted/15 px-1.5 py-1.5">
          {loading && items.length === 0 && (
            <p className="px-1 py-2 text-center text-[10px] text-muted-foreground">
              Loading…
            </p>
          )}
          {error && (
            <p className="px-1 py-2 text-center text-[10px] text-destructive/90">
              {error}
            </p>
          )}
          {!loading && !error && items.length === 0 && (
            <p className="px-1 py-2 text-center text-[10px] text-muted-foreground">
              No files yet — attach from the composer or switch to{" "}
              <span className="font-medium">All project</span> if you uploaded in another
              session.
            </p>
          )}
          {items.length > 0 && (
            <ul className="space-y-1">
              {items.map((a) => (
                <li
                  key={a.id}
                  className="rounded border border-border/40 bg-background/60 px-1.5 py-1 text-[10px]"
                  title={a.logical_key}
                >
                  <div className="truncate font-medium text-foreground">
                    {a.original_filename}
                  </div>
                  <div className="mt-0.5 flex justify-between gap-1 text-muted-foreground">
                    <span className="truncate">{a.mime_type || "—"}</span>
                    <span className="shrink-0">{formatBytes(a.size_bytes)}</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </CollapsibleContent>
    </Collapsible>
  )
}
