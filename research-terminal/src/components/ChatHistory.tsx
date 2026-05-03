import { motion } from "framer-motion";
import { MessageSquare, Star, Trash2, PanelLeftClose, Edit2, Check, X } from "lucide-react";
import { useState } from "react";
import type { Experiment } from "@/hooks/useExperimentStore";

interface ChatHistoryProps {
  experiments: Experiment[];
  selectedId: number;
  onSelect: (id: number) => void;
  onNew: () => void;
  onDelete: (id: number) => void;
  onToggleFavorite: (id: number) => void;
  onRename: (id: number, title: string) => void;
  onCollapse: () => void;
}

export function ChatHistory({ experiments, selectedId, onSelect, onNew, onDelete, onToggleFavorite, onRename, onCollapse }: ChatHistoryProps) {
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editTitle, setEditTitle] = useState("");

  const handleStartRename = (e: React.MouseEvent, id: number, title: string) => {
    e.stopPropagation();
    setEditingId(id);
    setEditTitle(title);
  };

  const handleSaveRename = (e: React.MouseEvent, id: number) => {
    e.stopPropagation();
    if (editTitle.trim()) {
      onRename(id, editTitle.trim());
    }
    setEditingId(null);
  };

  const handleCancelRename = (e: React.MouseEvent) => {
    e.stopPropagation();
    setEditingId(null);
  };

  return (
    <div className="h-full flex flex-col bg-background border-r border-border">
      {/* Collapse button at top edge */}
      <div className="flex items-center justify-between px-2 py-1.5 border-b border-border">
        <button
          onClick={onNew}
          className="flex items-center gap-1.5 text-[10px] text-muted-foreground hover:text-foreground transition-colors font-mono uppercase tracking-wider"
        >
          <MessageSquare className="w-3 h-3" />
          New Experiment
        </button>
        <button onClick={onCollapse} className="p-1 text-muted-foreground hover:text-foreground transition-colors">
          <PanelLeftClose className="w-3.5 h-3.5" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto custom-scrollbar p-1.5 space-y-0.5">
        {experiments.map((exp, i) => (
          <motion.div
            key={exp.id}
            initial={{ opacity: 0, x: -10 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: i * 0.05 }}
            className={`group w-full text-left p-2 transition-all ${
              selectedId === exp.id
                ? "bg-card border border-accent/30"
                : "hover:bg-card/50 border border-transparent"
            }`}
          >
            <div className="w-full text-left">
              {editingId === exp.id ? (
                <div className="flex items-center gap-1" onClick={e => e.stopPropagation()}>
                  <input
                    value={editTitle}
                    onChange={e => setEditTitle(e.target.value)}
                    onKeyDown={e => {
                      if (e.key === "Enter") handleSaveRename(e as any, exp.id);
                      if (e.key === "Escape") handleCancelRename(e as any);
                    }}
                    autoFocus
                    className="flex-1 bg-background border border-accent/50 px-1 py-0.5 text-[11px] text-foreground font-medium outline-none"
                  />
                  <button onClick={e => handleSaveRename(e, exp.id)} className="text-accent hover:text-accent-foreground p-0.5">
                    <Check className="w-3 h-3" />
                  </button>
                  <button onClick={handleCancelRename} className="text-muted-foreground hover:text-foreground p-0.5">
                    <X className="w-3 h-3" />
                  </button>
                </div>
              ) : (
                <button onClick={() => onSelect(exp.id)} className="w-full text-left">
                  <div className="text-[11px] text-foreground font-medium truncate">{exp.title}</div>
                </button>
              )}
            </div>
            <div className="flex items-center gap-1 mt-1 transition-opacity">
              <button
                onClick={(e) => { e.stopPropagation(); onToggleFavorite(exp.id); }}
                className={`p-0.5 transition-colors ${exp.favorited ? "opacity-100" : "opacity-0 group-hover:opacity-100"}`}
              >
                <Star className={`w-3 h-3 ${exp.favorited ? "text-accent fill-accent" : "text-muted-foreground hover:text-accent"}`} />
              </button>
              <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                <button
                  onClick={(e) => handleStartRename(e, exp.id, exp.title)}
                  className="p-0.5 text-muted-foreground hover:text-accent transition-colors"
                >
                  <Edit2 className="w-3 h-3" />
                </button>
                <button
                  onClick={(e) => { e.stopPropagation(); onDelete(exp.id); }}
                  className="p-0.5 text-muted-foreground hover:text-destructive transition-colors"
                >
                  <Trash2 className="w-3 h-3" />
                </button>
              </div>
            </div>
          </motion.div>
        ))}
      </div>
    </div>
  );
}
