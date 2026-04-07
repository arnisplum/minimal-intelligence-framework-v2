import { useState } from "react"
import { X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { PipelinePanel } from "@/components/PipelinePanel"
import { PlansPanel } from "@/components/PlansPanel"
import { ObsidianVaultPanel } from "@/components/ObsidianVaultPanel"
import { ToolsPanel } from "@/components/ToolsPanel"
import type { PipelineTrace } from "@/types/api"

type Tab = "pipeline" | "plans" | "vault" | "tools"

interface RightPanelProps {
  selectedTrace: PipelineTrace | null
  onClose: () => void
  projectName: string
}

export function RightPanel({ selectedTrace, onClose, projectName }: RightPanelProps) {
  const [activeTab, setActiveTab] = useState<Tab>("pipeline")

  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center border-b shrink-0">
        <button
          className={`flex-1 text-xs py-1.5 text-center transition-colors ${
            activeTab === "pipeline"
              ? "font-medium border-b-2 border-foreground"
              : "text-muted-foreground hover:text-foreground"
          }`}
          onClick={() => setActiveTab("pipeline")}
        >
          Pipeline
        </button>
        <button
          className={`flex-1 text-xs py-1.5 text-center transition-colors ${
            activeTab === "plans"
              ? "font-medium border-b-2 border-foreground"
              : "text-muted-foreground hover:text-foreground"
          }`}
          onClick={() => setActiveTab("plans")}
        >
          Plans
        </button>
        <button
          className={`flex-1 text-xs py-1.5 text-center transition-colors ${
            activeTab === "vault"
              ? "font-medium border-b-2 border-foreground"
              : "text-muted-foreground hover:text-foreground"
          }`}
          onClick={() => setActiveTab("vault")}
        >
          Vault
        </button>
        <button
          className={`flex-1 text-xs py-1.5 text-center transition-colors ${
            activeTab === "tools"
              ? "font-medium border-b-2 border-foreground"
              : "text-muted-foreground hover:text-foreground"
          }`}
          onClick={() => setActiveTab("tools")}
        >
          Tools
        </button>
        <Button
          variant="ghost"
          size="icon"
          className="h-6 w-6 shrink-0 mr-1"
          onClick={onClose}
        >
          <X className="h-3 w-3" />
        </Button>
      </div>

      <div className="flex-1 min-h-0 overflow-hidden">
        {activeTab === "pipeline" ? (
          <PipelinePanel trace={selectedTrace} onClose={onClose} hideCloseButton />
        ) : activeTab === "plans" ? (
          <PlansPanel />
        ) : activeTab === "vault" ? (
          <ObsidianVaultPanel />
        ) : (
          <ToolsPanel projectName={projectName} />
        )}
      </div>
    </div>
  )
}
