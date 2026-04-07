import { X } from "lucide-react"
import { cn } from "@/lib/utils"
import { previewKindForFile } from "@/components/AttachmentPreviewDialog"

export interface AttachmentItem {
  id: string
  file: File
  previewUrl: string | null
}

interface AttachmentThumbStripProps {
  items: AttachmentItem[]
  disabled?: boolean
  onRemove: (id: string) => void
  onOpen: (item: AttachmentItem) => void
}

export function AttachmentThumbStrip({
  items,
  disabled,
  onRemove,
  onOpen,
}: AttachmentThumbStripProps) {
  if (items.length === 0) return null

  return (
    <div className="flex flex-wrap gap-1.5 px-2 pt-2">
      {items.map((item) => {
        const isImage = previewKindForFile(item.file) === "image"
        return (
          <div
            key={item.id}
            className="group relative h-10 w-10 shrink-0 overflow-hidden rounded-md border border-border/60 bg-muted/30"
          >
            <button
              type="button"
              disabled={disabled}
              onClick={() => onOpen(item)}
              className={cn(
                "flex h-full w-full items-center justify-center outline-none focus-visible:ring-2 focus-visible:ring-ring",
                disabled && "pointer-events-none opacity-50",
              )}
              title="Open preview"
            >
              {isImage && item.previewUrl ? (
                <img
                  src={item.previewUrl}
                  alt=""
                  className="h-full w-full object-cover"
                />
              ) : (
                <span className="px-0.5 text-center text-[9px] font-medium leading-tight text-muted-foreground line-clamp-3">
                  {item.file.name.split(".").pop()?.slice(0, 6) ?? "file"}
                </span>
              )}
            </button>
            <button
              type="button"
              disabled={disabled}
              onClick={(e) => {
                e.stopPropagation()
                onRemove(item.id)
              }}
              className={cn(
                "absolute right-0.5 top-0.5 flex h-5 w-5 items-center justify-center rounded-full bg-background/90 text-foreground opacity-0 shadow-sm ring-1 ring-border/80 transition-opacity hover:bg-destructive/15 hover:text-destructive group-hover:opacity-100 group-focus-within:opacity-100",
                disabled && "pointer-events-none",
              )}
              title="Remove"
            >
              <X className="h-3 w-3" />
            </button>
          </div>
        )
      })}
    </div>
  )
}
