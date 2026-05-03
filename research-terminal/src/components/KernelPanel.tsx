import { useState, useEffect, useCallback } from "react";
import { motion } from "framer-motion";
import { ChevronDown, ChevronRight, Play, AlertTriangle, Info, Save, PanelRightClose } from "lucide-react";
import { Button } from "@/components/ui/button";
import { presetValues, type SavedConfig } from "@/hooks/useConfigStore";
import type { CustomConfig } from "@/lib/api";

interface KernelPanelProps {
  configs: SavedConfig[];
  onSaveConfig: (config: Omit<SavedConfig, "id">) => SavedConfig;
  onConfigChange?: (config: CustomConfig) => void;
  onRunExperiment?: (config: CustomConfig) => void;
  onCollapse: () => void;
}

const timeframes = ["15m", "1h", "4h", "1d"];

const presets = [
  { id: "conservative", label: "Conservative", desc: "Tight risk, fewer entries" },
  { id: "balanced", label: "Balanced", desc: "Battle-tested defaults" },
  { id: "aggressive", label: "Aggressive", desc: "Loose risk, high variance" },
  { id: "custom", label: "Custom", desc: "Your saved configs" },
];

export function KernelPanel({ configs, onSaveConfig, onConfigChange, onRunExperiment, onCollapse }: KernelPanelProps) {
  const [selectedTimeframe, setSelectedTimeframe] = useState("4h");
  const [selectedPreset, setSelectedPreset] = useState("balanced");
  const [selectedCustomConfigId, setSelectedCustomConfigId] = useState<string>("new");
  const [customDropdownOpen, setCustomDropdownOpen] = useState(false);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [saveName, setSaveName] = useState("");
  const [showSaveInput, setShowSaveInput] = useState(false);
  const [asset, setAsset] = useState("BTC/USDT");

  // Slider values
  const [sl, setSl] = useState(1.0);
  const [tp, setTp] = useState(3.0);
  const [timeLimitBars, setTimeLimitBars] = useState(200);
  const [treeDepth, setTreeDepth] = useState(5);
  const [forestConsensus, setForestConsensus] = useState(5);
  const [lookbackDays, setLookbackDays] = useState(730);
  const [fees, setFees] = useState(0.05);
  const [slippage, setSlippage] = useState(0.05);
  const [nTrees, setNTrees] = useState(500);
  const [nBins, setNBins] = useState(5);
  const [minPrecision, setMinPrecision] = useState(0.51);
  const [holdoutPct, setHoldoutPct] = useState(0.30);
  const [minHoldoutSamples, setMinHoldoutSamples] = useState(10);
  const [minSamplesLeaf, setMinSamplesLeaf] = useState(30);

  // Auto-switch to "custom" when any slider changes manually
  const cs = <T,>(setter: React.Dispatch<React.SetStateAction<T>>) => {
    return (v: T) => {
      setter(v);
      if (selectedPreset !== "custom") setSelectedPreset("custom");
    };
  };

  // When selecting a preset, update values
  useEffect(() => {
    if (selectedPreset !== "custom") {
      const vals = presetValues[selectedPreset as keyof typeof presetValues];
      if (vals) {
        setSl(vals.sl); setTp(vals.tp); setTimeLimitBars(vals.timeLimitBars);
        setTreeDepth(vals.treeDepth); setForestConsensus(vals.forestConsensus);
        setLookbackDays(vals.lookbackDays); setFees(vals.fees); setSlippage(vals.slippage);
        setNTrees(vals.nTrees); setNBins(vals.nBins); setMinPrecision(vals.minPrecision);
        setHoldoutPct(vals.holdoutPct); setMinHoldoutSamples(vals.minHoldoutSamples);
        setMinSamplesLeaf(vals.minSamplesLeaf);
      }
    }
  }, [selectedPreset]);

  // When selecting a custom config
  useEffect(() => {
    if (selectedPreset === "custom" && selectedCustomConfigId !== "new") {
      const cfg = configs.find((c) => c.id === selectedCustomConfigId);
      if (cfg) {
        setSl(cfg.sl); setTp(cfg.tp); setTimeLimitBars(cfg.timeLimitBars);
        setTreeDepth(cfg.treeDepth); setForestConsensus(cfg.forestConsensus);
        setLookbackDays(cfg.lookbackDays); setFees(cfg.fees); setSlippage(cfg.slippage);
        setNTrees(cfg.nTrees); setNBins(cfg.nBins); setMinPrecision(cfg.minPrecision);
        setHoldoutPct(cfg.holdoutPct); setMinHoldoutSamples(cfg.minHoldoutSamples);
        setMinSamplesLeaf(cfg.minSamplesLeaf);
      }
    }
  }, [selectedCustomConfigId, selectedPreset, configs]);

  // Notify parent of config changes
  const buildConfig = useCallback((): CustomConfig => {
    return {
      symbol: asset,
      timeframe: selectedTimeframe,
      sl_mult: sl,
      tp_mult: tp,
      max_bars: timeLimitBars,
      days_back: lookbackDays,
      max_depth: treeDepth,
      min_samples_leaf: minSamplesLeaf,
      n_estimators: nTrees,
      n_bins: nBins,
      min_forest_consensus: forestConsensus,
      n_splits: 4,
      holdout_pct: holdoutPct,
      min_precision: minPrecision,
      min_holdout_samples: minHoldoutSamples,
      similarity_threshold: 0.75,
      n_jobs: 2,
      initial_capital: 10000,
      fee_pct: fees,
      slippage_pct: slippage,
    };
  }, [asset, selectedTimeframe, sl, tp, timeLimitBars, lookbackDays, treeDepth, minSamplesLeaf, forestConsensus, fees, slippage, nTrees, nBins, minPrecision, holdoutPct, minHoldoutSamples]);

  useEffect(() => {
    if (onConfigChange) {
      onConfigChange(buildConfig());
    }
  }, [buildConfig, onConfigChange]);

  const rr = tp / sl;
  const breakeven = (1 / (1 + rr)) * 100;
  const slDanger = sl < 0.8;

  const handleSaveCurrent = () => {
    if (!saveName.trim()) return;
    onSaveConfig({
      name: saveName.trim(), sl, tp, timeLimitBars,
      treeDepth, forestConsensus, lookbackDays, fees, slippage,
      nTrees, nBins, minPrecision, holdoutPct,
      minHoldoutSamples, minSamplesLeaf,
    });
    setSaveName("");
    setShowSaveInput(false);
  };

  return (
    <div className="h-full flex flex-col bg-background border-l border-border">
      <div className="flex-1 px-4 py-3 space-y-3 overflow-y-auto custom-scrollbar">
        {/* Universe */}
        <div>
          <div className="section-label text-muted-foreground mb-1.5 text-[10px] flex items-center gap-1.5">
            <button onClick={onCollapse} className="p-0.5 -ml-0.5 hover:text-foreground transition-colors">
              <PanelRightClose className="w-3 h-3" />
            </button>
            Universe
          </div>
          <div className="terminal-card !p-2.5">
            <label className="font-mono text-[10px] text-muted-foreground uppercase tracking-wider">Asset</label>
            <input
              value={asset}
              onChange={(e) => setAsset(e.target.value.toUpperCase())}
              placeholder="BTC/USDT"
              className="mt-0.5 w-full bg-background border border-border px-2.5 py-1.5 text-xs text-foreground font-mono outline-none focus:border-accent/50 transition-colors"
            />
          </div>
          <div className="mt-1.5">
            <label className="font-mono text-[10px] text-muted-foreground uppercase tracking-wider">Timeframe</label>
            <div className="flex gap-1 mt-1">
              {timeframes.map((tf) => (
                <button
                  key={tf}
                  onClick={() => setSelectedTimeframe(tf)}
                  className={`flex-1 py-1 font-mono text-[11px] transition-all border ${
                    selectedTimeframe === tf
                      ? "bg-accent text-accent-foreground border-accent"
                      : "bg-transparent text-muted-foreground border-border hover:border-muted-foreground/50"
                  }`}
                >
                  {tf}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Risk Kernel */}
        <div>
          <div className="section-label text-muted-foreground mb-1 text-[10px]">Risk Kernel</div>
          <div className="space-y-0">
            {presets.map((preset) => (
              <div key={preset.id}>
                <button
                  onClick={() => {
                    setSelectedPreset(preset.id);
                    if (preset.id === "custom") setCustomDropdownOpen(!customDropdownOpen);
                    else setCustomDropdownOpen(false);
                  }}
                  className={`w-full text-left px-2.5 py-1.5 border transition-all ${
                    selectedPreset === preset.id
                      ? "bg-card border-accent/40"
                      : "bg-transparent border-transparent hover:bg-card/50"
                  }`}
                >
                  <div className="flex items-center gap-2">
                    <div className={`w-1.5 h-1.5 rounded-full ${selectedPreset === preset.id ? "bg-accent" : "bg-muted-foreground/30"}`} />
                    <span className="text-[12px] text-foreground font-medium">{preset.label}</span>
                    <span className="text-[9px] text-muted-foreground ml-auto">{preset.desc}</span>
                    {preset.id === "custom" && (
                      <ChevronDown className={`w-3.5 h-3.5 text-muted-foreground transition-transform ${customDropdownOpen ? "rotate-180" : ""}`} />
                    )}
                  </div>
                </button>

                {/* Custom dropdown */}
                {preset.id === "custom" && selectedPreset === "custom" && customDropdownOpen && (
                  <motion.div
                    initial={{ opacity: 0, height: 0 }}
                    animate={{ opacity: 1, height: "auto" }}
                    className="ml-5 mt-1 space-y-0.5 border-l border-border pl-3"
                  >
                    <button
                      onClick={() => setSelectedCustomConfigId("new")}
                      className={`w-full text-left px-2 py-1.5 text-[11px] font-mono transition-colors ${
                        selectedCustomConfigId === "new" ? "text-accent" : "text-muted-foreground hover:text-foreground"
                      }`}
                    >
                      + New (manual)
                    </button>
                    {configs.map((cfg) => (
                      <button
                        key={cfg.id}
                        onClick={() => setSelectedCustomConfigId(cfg.id)}
                        className={`w-full text-left px-2 py-1.5 text-[11px] font-mono transition-colors ${
                          selectedCustomConfigId === cfg.id ? "text-accent" : "text-muted-foreground hover:text-foreground"
                        }`}
                      >
                        {cfg.name}
                      </button>
                    ))}
                  </motion.div>
                )}
              </div>
            ))}
          </div>
        </div>

        {/* Sliders */}
        <div className="space-y-3">
          <EditableSlider label="Stop Loss" unit="ATR" value={sl} onChange={cs(setSl)} min={0.5} max={5} step={0.1} decimals={1} />
          {slDanger && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              className="p-1.5 border border-destructive/30 bg-destructive/5 text-[10px] text-destructive flex items-start gap-1.5"
            >
              <AlertTriangle className="w-3 h-3 mt-0.5 flex-shrink-0" />
              <span>Stop is inside the noise floor. ~87% stopped by noise.</span>
            </motion.div>
          )}

          <EditableSlider label="Take Profit" unit="ATR" value={tp} onChange={cs(setTp)} min={1} max={10} step={0.1} decimals={1} />

          <div>
            <EditableSlider label="Time Limit" unit="bars" value={timeLimitBars} onChange={cs(setTimeLimitBars)} min={12} max={200} step={1} decimals={0} />
            <div className="flex items-center gap-1 mt-0 text-[10px] text-muted-foreground/90">
              <Info className="w-2.5 h-2.5" />
              <span>{timeLimitBars} bars = {Math.round(timeLimitBars * (selectedTimeframe === "4h" ? 4 : selectedTimeframe === "1h" ? 1 : selectedTimeframe === "15m" ? 0.25 : 24) / 24)} days</span>
            </div>
          </div>
        </div>

        {/* Live Math */}
        <div className="terminal-card !p-2.5 space-y-1">
          <div className="flex justify-between">
            <span className="font-mono text-[10px] text-foreground/85 font-bold">Risk:Reward</span>
            <span className="font-mono text-[12px] text-foreground font-semibold">1:{rr.toFixed(2)}</span>
          </div>
          <div className="flex justify-between">
            <span className="font-mono text-[10px] text-foreground/85 font-bold">Breakeven WR</span>
            <span className="font-mono text-[12px] text-foreground font-semibold">{breakeven.toFixed(1)}%</span>
          </div>
          <div className="flex justify-between">
            <span className="font-mono text-[10px] text-foreground/85 font-bold">Max Risk/Trade</span>
            <span className="font-mono text-[12px] text-foreground font-semibold">~2.1%</span>
          </div>
        </div>

        {/* Advanced Physics */}
        <button
          onClick={() => setAdvancedOpen(!advancedOpen)}
          className="w-full flex items-center gap-2 text-muted-foreground hover:text-foreground transition-colors py-1"
        >
          {advancedOpen ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
          <span className="font-mono text-[10px] uppercase tracking-wider">Advanced Physics</span>
        </button>
        {advancedOpen && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            className="space-y-3 pb-2"
          >
            <p className="text-[10px] text-muted-foreground leading-relaxed">
              These control the mining engine. Defaults are calibrated.
            </p>
            <EditableSlider label="Tree Depth" unit="" value={treeDepth} onChange={cs(setTreeDepth)} min={1} max={10} step={1} decimals={0} />
            <EditableSlider label="Num Trees" unit="" value={nTrees} onChange={cs(setNTrees)} min={50} max={1000} step={10} decimals={0} />
            <EditableSlider label="Min Leaf" unit="samples" value={minSamplesLeaf} onChange={cs(setMinSamplesLeaf)} min={5} max={100} step={1} decimals={0} />
            <EditableSlider label="Bin Resolution" unit="bins" value={nBins} onChange={cs(setNBins)} min={3} max={10} step={1} decimals={0} />
            <EditableSlider label="Forest Consensus" unit="trees" value={forestConsensus} onChange={cs(setForestConsensus)} min={1} max={20} step={1} decimals={0} />
            <EditableSlider label="Min Precision" unit="" value={minPrecision} onChange={cs(setMinPrecision)} min={0.35} max={0.80} step={0.01} decimals={2} />
            <EditableSlider label="Holdout Split" unit="%" value={holdoutPct * 100} onChange={(v) => { setHoldoutPct(v / 100); if (selectedPreset !== "custom") setSelectedPreset("custom"); }} min={10} max={50} step={5} decimals={0} />
            <EditableSlider label="Min HO Samples" unit="" value={minHoldoutSamples} onChange={cs(setMinHoldoutSamples)} min={3} max={30} step={1} decimals={0} />
            <EditableSlider label="Lookback" unit="days" value={lookbackDays} onChange={cs(setLookbackDays)} min={90} max={2000} step={10} decimals={0} />
            <EditableSlider label="Fees" unit="%" value={fees} onChange={cs(setFees)} min={0} max={1} step={0.01} decimals={2} />
            <EditableSlider label="Slippage" unit="%" value={slippage} onChange={cs(setSlippage)} min={0} max={1} step={0.01} decimals={2} />
          </motion.div>
        )}

        {/* Save current config */}
        {!showSaveInput ? (
          <button
            onClick={() => setShowSaveInput(true)}
            className="flex items-center gap-1.5 text-[10px] font-mono text-muted-foreground hover:text-accent transition-colors"
          >
            <Save className="w-3 h-3" />
            Save current as config
          </button>
        ) : (
          <div className="flex gap-1">
            <input
              value={saveName}
              onChange={(e) => setSaveName(e.target.value)}
              placeholder="Config name..."
              className="flex-1 bg-background border border-border px-2 py-1 text-xs text-foreground font-mono outline-none focus:border-accent/50"
              autoFocus
              onKeyDown={(e) => e.key === "Enter" && handleSaveCurrent()}
            />
            <button onClick={handleSaveCurrent} className="px-2 py-1 bg-accent text-accent-foreground text-[10px] font-mono">Save</button>
            <button onClick={() => setShowSaveInput(false)} className="px-2 py-1 border border-border text-[10px] text-muted-foreground font-mono">✕</button>
          </div>
        )}
      </div>

      {/* Run Button */}
      <div className="p-4 border-t border-border">
        <Button 
          variant="accent" 
          size="lg" 
          className="w-full font-mono uppercase tracking-wider gap-2"
          onClick={() => onRunExperiment?.(buildConfig())}
        >
          <Play className="w-4 h-4" />
          Run Experiment
        </Button>
      </div>
    </div>
  );
}

// Reusable slider with editable value
function EditableSlider({
  label, unit, value, onChange, min, max, step, decimals,
}: {
  label: string; unit: string; value: number; onChange: (v: number) => void;
  min: number; max: number; step: number; decimals: number;
}) {
  const [editing, setEditing] = useState(false);
  const [editValue, setEditValue] = useState("");

  const handleEditStart = () => {
    setEditValue(value.toFixed(decimals));
    setEditing(true);
  };

  const handleEditEnd = () => {
    const parsed = parseFloat(editValue);
    if (!isNaN(parsed) && parsed >= 0) {
      // Accept any non-negative value — text input is NOT clamped to slider range
      onChange(parsed);
    }
    setEditing(false);
  };

  // Slider value is clamped to range, but actual value can exceed it
  const sliderValue = Math.min(max, Math.max(min, value));

  return (
    <div className="space-y-0.5">
      <div className="flex justify-between items-center">
        <label className="font-mono text-[11px] text-foreground/90 font-bold uppercase tracking-wider">{label}</label>
        {editing ? (
          <input
            value={editValue}
            onChange={(e) => setEditValue(e.target.value)}
            onBlur={handleEditEnd}
            onKeyDown={(e) => e.key === "Enter" && handleEditEnd()}
            className="w-16 bg-background border border-accent/50 px-1.5 py-0.5 text-[13px] text-foreground font-mono text-right outline-none"
            autoFocus
          />
        ) : (
          <button
            onClick={handleEditStart}
            className={`font-mono text-[13px] hover:text-accent transition-colors cursor-text font-semibold ${
              value < min || value > max ? "text-accent" : "text-foreground"
            }`}
          >
            {value.toFixed(decimals)}{unit ? ` ${unit}` : ""}
          </button>
        )}
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={sliderValue}
        onChange={(e) => onChange(parseFloat(e.target.value))}
        className="styled-slider w-full"
      />
      <div className="flex justify-between text-[9px] font-mono text-muted-foreground/60">
        <span>{min}</span><span>{max}</span>
      </div>
    </div>
  );
}
