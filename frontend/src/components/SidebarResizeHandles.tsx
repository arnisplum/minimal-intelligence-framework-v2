import type { MouseEvent as ReactMouseEvent } from "react"

/** Draggable horizontal bar between sidebar sections (project / sessions / folder). */
export function SidebarHorizontalHandle({
  onMouseDown,
}: {
  onMouseDown: (e: ReactMouseEvent<HTMLDivElement>) => void
}) {
  return (
    <div
      role="separator"
      aria-orientation="horizontal"
      className="h-1.5 shrink-0 cursor-row-resize rounded-none border-y border-transparent bg-border/40 hover:bg-primary/20 active:bg-primary/30 transition-colors"
      onMouseDown={onMouseDown}
    />
  )
}
