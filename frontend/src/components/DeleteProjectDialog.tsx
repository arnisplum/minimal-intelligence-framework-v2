import { useEffect, useState } from "react"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"

interface DeleteProjectDialogProps {
  projectName: string | null
  sessionCount: number
  onConfirm: () => void
  onCancel: () => void
}

export function DeleteProjectDialog({
  projectName,
  sessionCount,
  onConfirm,
  onCancel,
}: DeleteProjectDialogProps) {
  const [typed, setTyped] = useState("")

  useEffect(() => {
    setTyped("")
  }, [projectName])

  if (!projectName) return null

  const matches = typed === projectName

  return (
    <Dialog open={!!projectName} onOpenChange={(open) => !open && onCancel()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Delete project</DialogTitle>
          <DialogDescription className="space-y-2">
            <span className="block">
              This will permanently delete <strong>{projectName}</strong> and all
              its data.
            </span>
            {sessionCount > 0 && (
              <span className="block text-destructive font-medium">
                {sessionCount} session{sessionCount !== 1 ? "s" : ""} will be
                lost.
              </span>
            )}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-2 py-2">
          <p className="text-sm text-muted-foreground">
            Type <strong className="text-foreground">{projectName}</strong> to confirm:
          </p>
          <Input
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            placeholder={projectName}
            className="text-sm"
            autoFocus
            onKeyDown={(e) => {
              if (e.key === "Enter" && matches) onConfirm()
            }}
          />
        </div>

        <DialogFooter className="gap-2 sm:gap-0">
          <Button variant="outline" onClick={onCancel}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            disabled={!matches}
            onClick={onConfirm}
          >
            Delete project
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
