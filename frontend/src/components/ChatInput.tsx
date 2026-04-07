import {
  useCallback,
  useRef,
  useState,
  type KeyboardEvent,
} from "react"
import { Textarea } from "@/components/ui/textarea"
import { Button } from "@/components/ui/button"
import { ArrowUp, Paperclip, Square } from "lucide-react"
import { AttachmentPreviewDialog } from "@/components/AttachmentPreviewDialog"
import {
  AttachmentThumbStrip,
  type AttachmentItem,
} from "@/components/AttachmentThumbStrip"

function uid(): string {
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 9)
}

function dedupeKey(f: File) {
  return `${f.name}:${f.size}:${f.lastModified}`
}

interface ChatInputProps {
  onSend: (message: string, files: File[]) => void
  onCancel: () => void
  loading: boolean
}

const LINE_HEIGHT = 22
const MIN_ROWS = 3
const MAX_ROWS = 10
const MIN_H = LINE_HEIGHT * MIN_ROWS + 16
const MAX_H = LINE_HEIGHT * MAX_ROWS + 16

export function ChatInput({ onSend, onCancel, loading }: ChatInputProps) {
  const ref = useRef<HTMLTextAreaElement>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [attachments, setAttachments] = useState<AttachmentItem[]>([])
  const [dragOver, setDragOver] = useState(false)
  const [previewItem, setPreviewItem] = useState<AttachmentItem | null>(null)
  const [hasText, setHasText] = useState(false)

  const addFiles = useCallback((list: FileList | File[]) => {
    const arr = Array.from(list)
    if (arr.length === 0) return
    setAttachments((prev) => {
      const seen = new Set(prev.map((p) => dedupeKey(p.file)))
      const next = [...prev]
      for (const file of arr) {
        const k = dedupeKey(file)
        if (seen.has(k)) continue
        seen.add(k)
        const id = uid()
        const previewUrl = file.type.startsWith("image/")
          ? URL.createObjectURL(file)
          : null
        next.push({ id, file, previewUrl })
      }
      return next
    })
  }, [])

  const removeAttachment = useCallback((id: string) => {
    setAttachments((prev) => {
      const item = prev.find((p) => p.id === id)
      if (item?.previewUrl) URL.revokeObjectURL(item.previewUrl)
      return prev.filter((p) => p.id !== id)
    })
  }, [])

  const clearAttachments = useCallback(() => {
    setAttachments((prev) => {
      for (const p of prev) {
        if (p.previewUrl) URL.revokeObjectURL(p.previewUrl)
      }
      return []
    })
  }, [])

  const autoResize = useCallback(() => {
    const el = ref.current
    if (!el) return
    el.style.height = `${MIN_H}px`
    const scrollH = el.scrollHeight
    el.style.height = `${Math.min(Math.max(scrollH, MIN_H), MAX_H)}px`
  }, [])

  function handleKey(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault()
      submit()
    }
  }

  function handlePaste(e: React.ClipboardEvent<HTMLTextAreaElement>) {
    const files = e.clipboardData?.files
    if (files && files.length > 0) {
      e.preventDefault()
      addFiles(files)
    }
  }

  function submit() {
    const value = ref.current?.value ?? ""
    const trimmed = value.trim()
    if ((!trimmed && attachments.length === 0) || loading) return
    const files = attachments.map((a) => a.file)
    onSend(trimmed, files)
    if (ref.current) {
      ref.current.value = ""
      ref.current.style.height = `${MIN_H}px`
    }
    setHasText(false)
    clearAttachments()
  }

  const hasThumbs = attachments.length > 0
  const canSend = hasText || attachments.length > 0

  return (
    <div className="p-3">
      <input
        ref={fileInputRef}
        type="file"
        multiple
        className="hidden"
        onChange={(e) => {
          if (e.target.files?.length) addFiles(e.target.files)
          e.target.value = ""
        }}
      />
      <AttachmentPreviewDialog
        open={!!previewItem}
        onOpenChange={(open) => {
          if (!open) setPreviewItem(null)
        }}
        file={previewItem?.file ?? null}
        objectUrl={previewItem?.previewUrl ?? null}
      />

      <div
        className={`relative flex flex-col rounded-xl border bg-background transition-colors ${
          dragOver ? "border-primary/50 bg-primary/5" : "border-border/80"
        }`}
        onDragEnter={(e) => {
          e.preventDefault()
          e.stopPropagation()
          setDragOver(true)
        }}
        onDragLeave={(e) => {
          e.preventDefault()
          e.stopPropagation()
          if (!e.currentTarget.contains(e.relatedTarget as Node)) {
            setDragOver(false)
          }
        }}
        onDragOver={(e) => {
          e.preventDefault()
          e.stopPropagation()
          e.dataTransfer.dropEffect = "copy"
        }}
        onDrop={(e) => {
          e.preventDefault()
          e.stopPropagation()
          setDragOver(false)
          if (loading) return
          if (e.dataTransfer.files?.length) addFiles(e.dataTransfer.files)
        }}
      >
        <AttachmentThumbStrip
          items={attachments}
          disabled={loading}
          onRemove={removeAttachment}
          onOpen={(item) => setPreviewItem(item)}
        />
        <div
          className={`flex items-end gap-1.5 px-2 ${hasThumbs ? "pb-2 pt-1" : "py-2"}`}
        >
          <Textarea
            ref={ref}
            placeholder="Message AP…"
            onKeyDown={handleKey}
            onPaste={handlePaste}
            onInput={(e) => {
              setHasText(!!e.currentTarget.value.trim())
              autoResize()
            }}
            disabled={loading}
            rows={MIN_ROWS}
            className="min-h-0 flex-1 resize-none border-0 bg-transparent text-sm shadow-none focus-visible:ring-0"
            style={{
              minHeight: `${MIN_H}px`,
              maxHeight: `${MAX_H}px`,
            }}
          />
          <div className="flex shrink-0 flex-col gap-1 pb-0.5">
            <Button
              type="button"
              size="icon"
              variant="ghost"
              className="h-9 w-9"
              disabled={loading}
              title="Attach files"
              onClick={() => fileInputRef.current?.click()}
            >
              <Paperclip className="h-4 w-4" />
            </Button>
            {loading ? (
              <Button
                size="icon"
                variant="destructive"
                onClick={onCancel}
                className="h-9 w-9"
                title="Stop"
              >
                <Square className="h-3.5 w-3.5" />
              </Button>
            ) : (
              <Button
                size="icon"
                onClick={submit}
                className="h-9 w-9"
                title="Send"
                disabled={!canSend}
              >
                <ArrowUp className="h-4 w-4" />
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
