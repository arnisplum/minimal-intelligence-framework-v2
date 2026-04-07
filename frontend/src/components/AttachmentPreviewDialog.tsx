import { useEffect, useState } from "react"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { MarkdownContent } from "@/components/MarkdownContent"
import { Button } from "@/components/ui/button"
import { ExternalLink } from "lucide-react"

export type PreviewKind = "image" | "video" | "pdf" | "markdown" | "text"

export function previewKindForFile(file: File): PreviewKind {
  const t = file.type
  const ext = file.name.split(".").pop()?.toLowerCase() ?? ""
  if (t.startsWith("image/")) return "image"
  if (t.startsWith("video/")) return "video"
  if (t === "application/pdf" || ext === "pdf") return "pdf"
  if (t === "text/markdown" || ext === "md" || ext === "mdx") return "markdown"
  return "text"
}

interface AttachmentPreviewDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  file: File | null
  /** Parent-owned blob URL (e.g. image thumbs). If null for image/video/pdf, dialog creates and revokes its own. */
  objectUrl: string | null
}

export function AttachmentPreviewDialog({
  open,
  onOpenChange,
  file,
  objectUrl,
}: AttachmentPreviewDialogProps) {
  const [textContent, setTextContent] = useState<string>("")
  const [textError, setTextError] = useState<string | null>(null)
  const [mediaUrl, setMediaUrl] = useState<string | null>(null)

  const kind = file ? previewKindForFile(file) : "text"

  useEffect(() => {
    if (!open || !file) {
      setMediaUrl(null)
      return
    }
    const k = previewKindForFile(file)
    if (k !== "image" && k !== "video" && k !== "pdf") {
      setMediaUrl(null)
      return
    }
    const parentOwned = !!objectUrl
    const u = objectUrl || URL.createObjectURL(file)
    setMediaUrl(u)
    return () => {
      if (!parentOwned) URL.revokeObjectURL(u)
    }
  }, [open, file, objectUrl])

  useEffect(() => {
    if (!open || !file) {
      setTextContent("")
      setTextError(null)
      return
    }
    if (kind !== "markdown" && kind !== "text") {
      setTextContent("")
      setTextError(null)
      return
    }
    const reader = new FileReader()
    reader.onload = () => {
      setTextContent(typeof reader.result === "string" ? reader.result : "")
      setTextError(null)
    }
    reader.onerror = () => {
      setTextError("Could not read file")
      setTextContent("")
    }
    reader.readAsText(file)
  }, [open, file, kind])

  if (!file) return null

  const openInNewTab = () => {
    if (mediaUrl) window.open(mediaUrl, "_blank", "noopener,noreferrer")
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className="max-h-[min(90vh,720px)] overflow-hidden sm:max-w-3xl"
        showCloseButton
      >
        <DialogHeader className="pr-8">
          <DialogTitle className="truncate text-sm font-normal" title={file.name}>
            {file.name}
          </DialogTitle>
        </DialogHeader>
        <div className="max-h-[min(70vh,600px)] overflow-auto">
          {kind === "image" && mediaUrl && (
            <img
              src={mediaUrl}
              alt={file.name}
              className="mx-auto max-h-[min(65vh,560px)] w-auto max-w-full object-contain"
            />
          )}
          {kind === "video" && mediaUrl && (
            <video
              src={mediaUrl}
              controls
              className="max-h-[min(65vh,560px)] w-full rounded-md bg-black"
            >
              <track kind="captions" />
            </video>
          )}
          {kind === "pdf" && mediaUrl && (
            <iframe
              title={file.name}
              src={mediaUrl}
              className="h-[min(65vh,560px)] w-full rounded-md border border-border/60"
            />
          )}
          {kind === "markdown" && !textError && (
            <div className="prose prose-sm dark:prose-invert max-w-none px-1">
              <MarkdownContent content={textContent} />
            </div>
          )}
          {(kind === "text" || kind === "markdown") && textError && (
            <p className="text-sm text-muted-foreground">{textError}</p>
          )}
          {kind === "text" && !textError && (
            <pre className="whitespace-pre-wrap break-words rounded-md bg-muted/40 p-3 font-mono text-xs leading-relaxed">
              {textContent}
            </pre>
          )}
        </div>
        {mediaUrl && (kind === "pdf" || kind === "video") && (
          <div className="flex justify-end border-t border-border/40 pt-2">
            <Button type="button" variant="outline" size="sm" onClick={openInNewTab}>
              <ExternalLink className="mr-1.5 h-3.5 w-3.5" />
              Open in new tab
            </Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
