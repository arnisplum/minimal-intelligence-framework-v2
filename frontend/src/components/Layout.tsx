import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type MouseEvent as ReactMouseEvent,
  type ReactNode,
} from "react"
import { Button } from "@/components/ui/button"
import { Moon, Sun, Zap, PanelRight } from "lucide-react"

const RIGHT_PANEL_MIN = 260
const RIGHT_PANEL_MAX = 700
const RIGHT_PANEL_DEFAULT = 320

const LEFT_SIDEBAR_MIN = 200
const LEFT_SIDEBAR_MAX = 560
const LEFT_SIDEBAR_DEFAULT = 208
const LEFT_SIDEBAR_STORAGE = "ap.sidebar.widthPx"

type LlmProviderChoice = "" | "qwen" | "qwen36"

interface LayoutProps {
  children: ReactNode
  agentMode: boolean
  onAgentModeChange: (v: boolean) => void
  llmProvider: LlmProviderChoice
  onLlmProviderChange: (v: LlmProviderChoice) => void
  darkMode: boolean
  onDarkModeChange: (v: boolean) => void
  sidebar?: ReactNode
  rightPanel?: ReactNode
  rightPanelOpen: boolean
  onToggleRightPanel: () => void
}

export function Layout({
  children,
  agentMode,
  onAgentModeChange,
  llmProvider,
  onLlmProviderChange,
  darkMode,
  onDarkModeChange,
  sidebar,
  rightPanel,
  rightPanelOpen,
  onToggleRightPanel,
}: LayoutProps) {
  const [rightWidth, setRightWidth] = useState(RIGHT_PANEL_DEFAULT)
  const [leftWidth, setLeftWidth] = useState(() => {
    try {
      const raw = localStorage.getItem(LEFT_SIDEBAR_STORAGE)
      if (raw) {
        const n = parseInt(raw, 10)
        if (!Number.isNaN(n)) {
          return Math.min(LEFT_SIDEBAR_MAX, Math.max(LEFT_SIDEBAR_MIN, n))
        }
      }
    } catch {
      /* ignore */
    }
    return LEFT_SIDEBAR_DEFAULT
  })
  const dragging = useRef(false)
  const leftDragging = useRef(false)
  const contentRowRef = useRef<HTMLDivElement>(null)
  const leftWidthDuringDrag = useRef(leftWidth)
  leftWidthDuringDrag.current = leftWidth

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode)
  }, [darkMode])

  const onDragStart = useCallback((e: ReactMouseEvent) => {
    e.preventDefault()
    dragging.current = true
    document.body.style.cursor = "col-resize"
    document.body.style.userSelect = "none"

    const onMove = (ev: MouseEvent) => {
      if (!dragging.current) return
      const fromRight = window.innerWidth - ev.clientX
      setRightWidth(Math.min(RIGHT_PANEL_MAX, Math.max(RIGHT_PANEL_MIN, fromRight)))
    }

    const onUp = () => {
      dragging.current = false
      document.body.style.cursor = ""
      document.body.style.userSelect = ""
      window.removeEventListener("mousemove", onMove)
      window.removeEventListener("mouseup", onUp)
    }

    window.addEventListener("mousemove", onMove)
    window.addEventListener("mouseup", onUp)
  }, [])

  const onLeftSidebarDragStart = useCallback((e: ReactMouseEvent) => {
    e.preventDefault()
    leftDragging.current = true
    document.body.style.cursor = "col-resize"
    document.body.style.userSelect = "none"

    const onMove = (ev: MouseEvent) => {
      if (!leftDragging.current) return
      const row = contentRowRef.current
      const rowLeft = row?.getBoundingClientRect().left ?? 0
      const w = ev.clientX - rowLeft
      const next = Math.min(LEFT_SIDEBAR_MAX, Math.max(LEFT_SIDEBAR_MIN, w))
      leftWidthDuringDrag.current = next
      setLeftWidth(next)
    }

    const onUp = () => {
      leftDragging.current = false
      document.body.style.cursor = ""
      document.body.style.userSelect = ""
      window.removeEventListener("mousemove", onMove)
      window.removeEventListener("mouseup", onUp)
      try {
        localStorage.setItem(
          LEFT_SIDEBAR_STORAGE,
          String(leftWidthDuringDrag.current),
        )
      } catch {
        /* ignore */
      }
    }

    window.addEventListener("mousemove", onMove)
    window.addEventListener("mouseup", onUp)
  }, [])

  return (
    <div className="h-screen flex flex-col overflow-hidden">
      <header className="flex items-center justify-between h-11 px-4 border-b shrink-0">
        <span className="text-sm font-medium tracking-tight">AP</span>

        <div className="flex items-center gap-2">
          <span className="text-xs text-muted-foreground hidden sm:inline">LLM</span>
          <Button
            variant={llmProvider === "" ? "default" : "outline"}
            size="sm"
            onClick={() => onLlmProviderChange("")}
            className="h-7 text-xs px-2"
            title="OpenAI route (policy default)"
          >
            Default
          </Button>
          <Button
            variant={llmProvider === "qwen" ? "default" : "outline"}
            size="sm"
            onClick={() => onLlmProviderChange("qwen")}
            className="h-7 text-xs px-2"
            title="DashScope qwen3.5-plus (DASHSCOPE_API_KEY)"
          >
            Qwen 3.5
          </Button>
          <Button
            variant={llmProvider === "qwen36" ? "default" : "outline"}
            size="sm"
            onClick={() => onLlmProviderChange("qwen36")}
            className="h-7 text-xs px-2"
            title="DashScope qwen3.6-plus (DASHSCOPE_API_KEY)"
          >
            Qwen 3.6
          </Button>

          <Button
            variant={agentMode ? "default" : "outline"}
            size="sm"
            onClick={() => onAgentModeChange(!agentMode)}
            className="h-7 text-xs gap-1.5 px-2.5"
          >
            <Zap className="h-3 w-3" />
            Agent {agentMode ? "ON" : "OFF"}
          </Button>

          <Button
            variant={rightPanelOpen ? "default" : "ghost"}
            size="icon"
            onClick={onToggleRightPanel}
            className="h-7 w-7"
            title="Pipeline inspector"
          >
            <PanelRight className="h-3.5 w-3.5" />
          </Button>

          <Button
            variant="ghost"
            size="icon"
            onClick={() => onDarkModeChange(!darkMode)}
            className="h-7 w-7"
          >
            {darkMode ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </Button>

          <span className="text-xs text-muted-foreground font-mono">v0.1</span>
        </div>
      </header>

      <div ref={contentRowRef} className="flex flex-1 min-h-0 min-w-0">
        {sidebar && (
          <>
            <aside
              className="shrink-0 border-r bg-muted/30 hidden md:flex md:flex-col overflow-hidden"
              style={{ width: leftWidth }}
            >
              {sidebar}
            </aside>
            <div
              className="w-1 shrink-0 cursor-col-resize hover:bg-primary/20 active:bg-primary/30 transition-colors hidden md:block"
              onMouseDown={onLeftSidebarDragStart}
              title="Drag to resize sidebar"
            />
          </>
        )}

        <main className="flex-1 min-w-0 overflow-hidden">
          {children}
        </main>

        {rightPanelOpen && rightPanel && (
          <>
            {/* Drag handle */}
            <div
              className="w-1 shrink-0 cursor-col-resize hover:bg-primary/20 active:bg-primary/30 transition-colors"
              onMouseDown={onDragStart}
            />
            <aside
              className="shrink-0 bg-muted/10 hidden lg:flex lg:flex-col overflow-hidden"
              style={{ width: rightWidth }}
            >
              {rightPanel}
            </aside>
          </>
        )}
      </div>
    </div>
  )
}
