import {
  useState,
  useRef,
  useEffect,
  useCallback,
  type MouseEvent as ReactMouseEvent,
} from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Plus, X, Trash2, FolderPlus, Pencil } from "lucide-react"
import { PROTECTED_PROJECT } from "@/hooks/useProjects"
import type { SessionInfo } from "@/lib/api"
import { ProjectFolderPanel } from "@/components/ProjectFolderPanel"
import { SidebarHorizontalHandle } from "@/components/SidebarResizeHandles"

const SECTION_FLEX_STORAGE = "ap.sidebar.sectionFlex"
const DEFAULT_GROWS: [number, number, number] = [28, 42, 30]
const MIN_GROW = 14
const SECTION_MIN_PX = 72

function loadGrows(): [number, number, number] {
  try {
    const raw = localStorage.getItem(SECTION_FLEX_STORAGE)
    if (!raw) return [...DEFAULT_GROWS]
    const arr = JSON.parse(raw) as unknown
    if (!Array.isArray(arr) || arr.length !== 3) return [...DEFAULT_GROWS]
    const a = Number(arr[0])
    const b = Number(arr[1])
    const c = Number(arr[2])
    if (![a, b, c].every((n) => Number.isFinite(n) && n >= MIN_GROW)) {
      return [...DEFAULT_GROWS]
    }
    return [a, b, c]
  } catch {
    return [...DEFAULT_GROWS]
  }
}

function clamp(n: number, lo: number, hi: number) {
  return Math.max(lo, Math.min(hi, n))
}

interface SidebarProps {
  projects: string[]
  activeProject: string
  onSelectProject: (name: string) => void
  sessions: SessionInfo[]
  activeSession: string
  onSelectSession: (id: string) => void
  onNewSession: () => void
  onDeleteSession: (id: string) => void
  onRenameSession: (id: string, name: string) => void
  onCreateProject: (name: string) => void
  onDeleteProject: (name: string) => void
}

function SessionItem({
  session,
  isActive,
  onSelect,
  onDelete,
  onRename,
}: {
  session: SessionInfo
  isActive: boolean
  onSelect: () => void
  onDelete: () => void
  onRename: (name: string) => void
}) {
  const [editing, setEditing] = useState(false)
  const [editValue, setEditValue] = useState("")
  const editRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (editing) {
      editRef.current?.focus()
      editRef.current?.select()
    }
  }, [editing])

  const sid = session.id ?? ""
  const displayName = session.name || (sid.length > 18 ? sid.slice(0, 18) + "…" : sid) || "untitled"

  const commitRename = () => {
    const trimmed = editValue.trim()
    if (trimmed && trimmed !== session.name) {
      onRename(trimmed)
    }
    setEditing(false)
  }

  if (editing) {
    return (
      <div className="px-1">
        <Input
          ref={editRef}
          value={editValue}
          onChange={(e) => setEditValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") commitRename()
            if (e.key === "Escape") setEditing(false)
          }}
          onBlur={commitRename}
          className="h-7 text-xs"
        />
      </div>
    )
  }

  return (
    <div className="group relative">
      <button
        onClick={onSelect}
        onDoubleClick={() => {
          setEditValue(session.name || sid.slice(0, 18))
          setEditing(true)
        }}
        className={`w-full text-left text-xs px-2 py-1.5 rounded-md truncate pr-12 transition-colors ${
          isActive
            ? "bg-accent text-accent-foreground"
            : "text-muted-foreground hover:bg-accent/50 hover:text-foreground"
        }`}
        title={`${displayName}\nDouble-click to rename`}
      >
        {displayName}
      </button>
      <div className="absolute right-1 top-1/2 -translate-y-1/2 flex gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity">
        <button
          onClick={(e) => {
            e.stopPropagation()
            setEditValue(session.name || sid.slice(0, 18))
            setEditing(true)
          }}
          className="p-0.5 rounded hover:bg-accent text-muted-foreground hover:text-foreground"
          title="Rename session"
        >
          <Pencil className="h-3 w-3" />
        </button>
        <button
          onClick={(e) => {
            e.stopPropagation()
            onDelete()
          }}
          className="p-0.5 rounded hover:bg-destructive/10 text-muted-foreground hover:text-destructive"
          title="Delete session"
        >
          <X className="h-3 w-3" />
        </button>
      </div>
    </div>
  )
}

export function Sidebar({
  projects,
  activeProject,
  onSelectProject,
  sessions,
  activeSession,
  onSelectSession,
  onNewSession,
  onDeleteSession,
  onRenameSession,
  onCreateProject,
  onDeleteProject,
}: SidebarProps) {
  const [showNewProject, setShowNewProject] = useState(false)
  const [newProjectName, setNewProjectName] = useState("")
  const inputRef = useRef<HTMLInputElement>(null)
  const [grows, setGrows] = useState<[number, number, number]>(loadGrows)
  const growsRef = useRef(grows)
  growsRef.current = grows
  const containerRef = useRef<HTMLDivElement>(null)

  const handleCreateProject = () => {
    const name = newProjectName.trim()
    if (!name) return
    onCreateProject(name)
    setNewProjectName("")
    setShowNewProject(false)
  }

  const isProtected = activeProject === PROTECTED_PROJECT

  const startSectionResize = useCallback((which: 0 | 1) => {
    return (e: ReactMouseEvent<HTMLDivElement>) => {
      e.preventDefault()
      const snapshot: [number, number, number] = [...growsRef.current]
      const startY = e.clientY

      const onMove = (ev: MouseEvent) => {
        const el = containerRef.current
        if (!el) return
        const H = Math.max(el.getBoundingClientRect().height, 1)
        const dy = ev.clientY - startY
        let next: [number, number, number]
        // Drag handle down → grow the section *above* the handle (same as most splitters).
        if (which === 0) {
          const sum01 = snapshot[0] + snapshot[1]
          const transfer = (dy / H) * sum01
          const g0 = clamp(snapshot[0] + transfer, MIN_GROW, sum01 - MIN_GROW)
          next = [g0, sum01 - g0, snapshot[2]]
        } else {
          const sum12 = snapshot[1] + snapshot[2]
          const transfer = (dy / H) * sum12
          const g1 = clamp(snapshot[1] + transfer, MIN_GROW, sum12 - MIN_GROW)
          next = [snapshot[0], g1, sum12 - g1]
        }
        growsRef.current = next
        setGrows(next)
      }

      const onUp = () => {
        window.removeEventListener("mousemove", onMove)
        window.removeEventListener("mouseup", onUp)
        try {
          localStorage.setItem(SECTION_FLEX_STORAGE, JSON.stringify(growsRef.current))
        } catch {
          /* ignore quota / private mode */
        }
      }

      window.addEventListener("mousemove", onMove)
      window.addEventListener("mouseup", onUp)
    }
  }, [])

  const [g0, g1, g2] = grows
  const flex = (g: number) => ({ flex: `${g} 1 0%` as const, minHeight: SECTION_MIN_PX })

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div ref={containerRef} className="flex min-h-0 flex-1 flex-col">
        {/* Project */}
        <div
          className="flex min-h-0 flex-col overflow-y-auto"
          style={flex(g0)}
        >
          <div className="p-3 pb-2">
            <div className="mb-1.5 flex items-center justify-between">
              <span className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                Project
              </span>
              <div className="flex gap-0.5">
                <Button
                  variant="ghost"
                  size="icon"
                  className="h-5 w-5"
                  title="New project"
                  onClick={() => {
                    setShowNewProject((v) => !v)
                    setTimeout(() => inputRef.current?.focus(), 50)
                  }}
                >
                  <FolderPlus className="h-3 w-3" />
                </Button>
                {!isProtected && (
                  <Button
                    variant="ghost"
                    size="icon"
                    className="h-5 w-5 text-destructive hover:text-destructive"
                    title={`Delete project "${activeProject}"`}
                    onClick={() => onDeleteProject(activeProject)}
                  >
                    <Trash2 className="h-3 w-3" />
                  </Button>
                )}
              </div>
            </div>

            <select
              value={activeProject}
              onChange={(e) => onSelectProject(e.target.value)}
              className="w-full rounded-md border bg-background px-2 py-1.5 text-xs"
            >
              {projects.length === 0 && (
                <option value={PROTECTED_PROJECT}>{PROTECTED_PROJECT}</option>
              )}
              {projects.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>

            {showNewProject && (
              <div className="mt-2 flex gap-1">
                <Input
                  ref={inputRef}
                  value={newProjectName}
                  onChange={(e) => setNewProjectName(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") handleCreateProject()
                    if (e.key === "Escape") setShowNewProject(false)
                  }}
                  placeholder="Project name…"
                  className="h-7 text-xs"
                />
                <Button
                  variant="default"
                  size="icon"
                  className="h-7 w-7 shrink-0"
                  onClick={handleCreateProject}
                  disabled={!newProjectName.trim()}
                >
                  <Plus className="h-3 w-3" />
                </Button>
              </div>
            )}
          </div>
        </div>

        <SidebarHorizontalHandle onMouseDown={startSectionResize(0)} />

        {/* Sessions */}
        <div
          className="flex min-h-0 flex-col overflow-hidden"
          style={flex(g1)}
        >
          <div className="flex shrink-0 items-center justify-between px-3">
            <span className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Sessions
            </span>
            <Button
              variant="ghost"
              size="icon"
              onClick={onNewSession}
              className="h-6 w-6"
              title="New session"
            >
              <Plus className="h-3 w-3" />
            </Button>
          </div>
          <ScrollArea className="min-h-0 flex-1 px-1.5">
            <div className="space-y-0.5 py-1.5">
              {sessions.length === 0 && (
                <div className="px-2 py-1 text-xs text-muted-foreground">No sessions yet</div>
              )}
              {sessions.map((s) => (
                <SessionItem
                  key={s.id}
                  session={s}
                  isActive={s.id === activeSession}
                  onSelect={() => onSelectSession(s.id)}
                  onDelete={() => onDeleteSession(s.id)}
                  onRename={(name) => onRenameSession(s.id, name)}
                />
              ))}
            </div>
          </ScrollArea>
        </div>

        <SidebarHorizontalHandle onMouseDown={startSectionResize(1)} />

        {/* Project folder */}
        <div
          className="flex min-h-0 flex-col overflow-hidden"
          style={flex(g2)}
        >
          <ProjectFolderPanel projectName={activeProject} sessionId={activeSession} />
        </div>
      </div>
    </div>
  )
}
