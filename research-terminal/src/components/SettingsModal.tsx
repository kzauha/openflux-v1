import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { X, Key, BookOpen, HelpCircle, Sliders, Plus, Trash2 } from "lucide-react";
import type { SavedConfig } from "@/hooks/useConfigStore";

interface SettingsModalProps {
  open: boolean;
  onClose: () => void;
  configs: SavedConfig[];
  onSaveConfig: (config: Omit<SavedConfig, "id">) => SavedConfig;
  onDeleteConfig: (id: string) => void;
}

type Tab = "api-keys" | "configs" | "docs" | "support";

export function SettingsModal({ open, onClose, configs, onSaveConfig, onDeleteConfig }: SettingsModalProps) {
  const [tab, setTab] = useState<Tab>("api-keys");
  const [newConfigName, setNewConfigName] = useState("");

  // New config form
  const [formSl, setFormSl] = useState(1.5);
  const [formTp, setFormTp] = useState(4.0);
  const [formTimeLimitBars, setFormTimeLimitBars] = useState(72);
  const [formTreeDepth, setFormTreeDepth] = useState(2);
  const [formForestConsensus, setFormForestConsensus] = useState(5);
  const [formLookbackDays, setFormLookbackDays] = useState(730);
  const [formFees, setFormFees] = useState(0.10);
  const [formSlippage, setFormSlippage] = useState(0.05);

  const tabs: { id: Tab; label: string; icon: React.ReactNode }[] = [
    { id: "api-keys", label: "API Keys", icon: <Key className="w-3.5 h-3.5" /> },
    { id: "configs", label: "Configs", icon: <Sliders className="w-3.5 h-3.5" /> },
    { id: "docs", label: "Documentation", icon: <BookOpen className="w-3.5 h-3.5" /> },
    { id: "support", label: "Help & Support", icon: <HelpCircle className="w-3.5 h-3.5" /> },
  ];

  const handleSaveConfig = () => {
    if (!newConfigName.trim()) return;
    onSaveConfig({
      name: newConfigName.trim(),
      sl: formSl, tp: formTp, timeLimitBars: formTimeLimitBars,
      treeDepth: formTreeDepth, forestConsensus: formForestConsensus,
      lookbackDays: formLookbackDays, fees: formFees, slippage: formSlippage,
    });
    setNewConfigName("");
  };

  if (!open) return null;

  return (
    <AnimatePresence>
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        className="fixed inset-0 z-50 bg-background/80 backdrop-blur-sm flex items-center justify-center p-4"
        onClick={onClose}
      >
        <motion.div
          initial={{ opacity: 0, scale: 0.95 }}
          animate={{ opacity: 1, scale: 1 }}
          exit={{ opacity: 0, scale: 0.95 }}
          className="bg-card border border-border w-full max-w-2xl max-h-[80vh] flex flex-col"
          onClick={(e) => e.stopPropagation()}
        >
          {/* Header */}
          <div className="flex items-center justify-between p-4 border-b border-border">
            <span className="section-label text-foreground text-xs">Settings</span>
            <button onClick={onClose} className="text-muted-foreground hover:text-foreground transition-colors">
              <X className="w-4 h-4" />
            </button>
          </div>

          <div className="flex flex-1 overflow-hidden">
            {/* Tabs */}
            <div className="w-40 border-r border-border p-2 space-y-0.5">
              {tabs.map((t) => (
                <button
                  key={t.id}
                  onClick={() => setTab(t.id)}
                  className={`w-full text-left p-2 flex items-center gap-2 text-xs transition-colors ${
                    tab === t.id ? "bg-secondary text-foreground" : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {t.icon}
                  <span className="font-mono">{t.label}</span>
                </button>
              ))}
            </div>

            {/* Content */}
            <div className="flex-1 p-4 overflow-y-auto custom-scrollbar">
              {tab === "api-keys" && (
                <div className="space-y-4">
                  <p className="text-xs text-muted-foreground">Connect your exchange API keys to run live experiments.</p>
                  <div>
                    <label className="font-mono text-[10px] text-muted-foreground uppercase tracking-wider">Exchange</label>
                    <div className="mt-1 bg-background border border-border px-3 py-2 text-sm text-muted-foreground font-mono">
                      Binance (coming soon)
                    </div>
                  </div>
                  <div>
                    <label className="font-mono text-[10px] text-muted-foreground uppercase tracking-wider">API Key</label>
                    <input className="mt-1 w-full bg-background border border-border px-3 py-2 text-sm text-foreground font-mono outline-none focus:border-accent/50" placeholder="Enter API key..." />
                  </div>
                  <div>
                    <label className="font-mono text-[10px] text-muted-foreground uppercase tracking-wider">API Secret</label>
                    <input type="password" className="mt-1 w-full bg-background border border-border px-3 py-2 text-sm text-foreground font-mono outline-none focus:border-accent/50" placeholder="Enter API secret..." />
                  </div>
                </div>
              )}

              {tab === "configs" && (
                <div className="space-y-4">
                  <p className="text-xs text-muted-foreground">Create and manage reusable experiment configurations.</p>

                  {/* Existing configs */}
                  <div className="space-y-1">
                    {configs.map((c) => (
                      <div key={c.id} className="flex items-center justify-between p-2 border border-border bg-background">
                        <div>
                          <span className="text-xs font-medium text-foreground">{c.name}</span>
                          <span className="text-[10px] text-muted-foreground ml-2 font-mono">
                            SL {c.sl} · TP {c.tp} · {c.timeLimitBars}bars
                          </span>
                        </div>
                        <button onClick={() => onDeleteConfig(c.id)} className="text-muted-foreground hover:text-destructive transition-colors">
                          <Trash2 className="w-3 h-3" />
                        </button>
                      </div>
                    ))}
                  </div>

                  {/* New config form */}
                  <div className="border border-border p-3 space-y-3">
                    <div className="section-label text-muted-foreground">New Config</div>
                    <input
                      value={newConfigName}
                      onChange={(e) => setNewConfigName(e.target.value)}
                      className="w-full bg-background border border-border px-3 py-2 text-sm text-foreground font-mono outline-none focus:border-accent/50"
                      placeholder="Config name..."
                    />
                    <div className="grid grid-cols-2 gap-2">
                      {[
                        { label: "SL (ATR)", value: formSl, set: setFormSl, step: 0.1, min: 0.5, max: 5 },
                        { label: "TP (ATR)", value: formTp, set: setFormTp, step: 0.1, min: 1, max: 10 },
                        { label: "Time Limit", value: formTimeLimitBars, set: setFormTimeLimitBars, step: 1, min: 12, max: 200 },
                        { label: "Tree Depth", value: formTreeDepth, set: setFormTreeDepth, step: 1, min: 1, max: 5 },
                        { label: "Forest Consensus", value: formForestConsensus, set: setFormForestConsensus, step: 1, min: 1, max: 20 },
                        { label: "Lookback (days)", value: formLookbackDays, set: setFormLookbackDays, step: 1, min: 90, max: 2000 },
                        { label: "Fees (%)", value: formFees, set: setFormFees, step: 0.01, min: 0, max: 1 },
                        { label: "Slippage (%)", value: formSlippage, set: setFormSlippage, step: 0.01, min: 0, max: 1 },
                      ].map((p) => (
                        <div key={p.label}>
                          <label className="font-mono text-[9px] text-muted-foreground uppercase tracking-wider">{p.label}</label>
                          <input
                            type="number"
                            value={p.value}
                            onChange={(e) => p.set(parseFloat(e.target.value) || 0)}
                            step={p.step}
                            min={p.min}
                            max={p.max}
                            className="mt-0.5 w-full bg-background border border-border px-2 py-1 text-xs text-foreground font-mono outline-none focus:border-accent/50"
                          />
                        </div>
                      ))}
                    </div>
                    <button
                      onClick={handleSaveConfig}
                      disabled={!newConfigName.trim()}
                      className="flex items-center gap-1.5 px-3 py-1.5 bg-accent text-accent-foreground text-xs font-mono uppercase tracking-wider disabled:opacity-30 hover:bg-accent/90 transition-colors"
                    >
                      <Plus className="w-3 h-3" />
                      Save Config
                    </button>
                  </div>
                </div>
              )}

              {tab === "docs" && (
                <div className="space-y-3">
                  <p className="text-xs text-muted-foreground leading-relaxed">
                    OpenFlux mines thousands of potential trading strategies from historical data, then kills anything that doesn't survive blind validation.
                  </p>
                  <div className="space-y-2">
                    {[
                      { title: "Pipeline", desc: "INGEST → OBSERVE → ORACLE → SAMPLE → MINE → VALIDATE" },
                      { title: "Risk Kernel", desc: "Defines SL, TP, and time limit for trade simulation" },
                      { title: "Mining Engine", desc: "Random forest extracts rules, walk-forward validates" },
                      { title: "Validation", desc: "Out-of-sample backtest on unseen data" },
                    ].map((d) => (
                      <div key={d.title} className="terminal-card">
                        <div className="text-xs font-medium text-foreground">{d.title}</div>
                        <div className="text-[10px] text-muted-foreground mt-1 font-mono">{d.desc}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {tab === "support" && (
                <div className="space-y-3">
                  <p className="text-xs text-muted-foreground">Need help? Reach out through any of these channels.</p>
                  <div className="space-y-2">
                    {[
                      { label: "Discord Community", value: "discord.gg/openflux" },
                      { label: "Email Support", value: "support@openflux.io" },
                      { label: "GitHub Issues", value: "github.com/openflux/issues" },
                    ].map((item) => (
                      <div key={item.label} className="flex justify-between items-center p-2 border border-border">
                        <span className="text-xs text-foreground">{item.label}</span>
                        <span className="text-[10px] text-accent font-mono">{item.value}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
}
