import { useState, useCallback } from "react";

export interface SavedConfig {
  id: string;
  name: string;
  sl: number;
  tp: number;
  timeLimitBars: number;
  treeDepth: number;
  forestConsensus: number;
  lookbackDays: number;
  fees: number;
  slippage: number;
  nTrees: number;
  nBins: number;
  minPrecision: number;
  holdoutPct: number;
  minHoldoutSamples: number;
  minSamplesLeaf: number;
}

const defaultConfigs: SavedConfig[] = [
  {
    id: "default-1",
    name: "Swing Hunter",
    sl: 1.0, tp: 3.0, timeLimitBars: 200,
    treeDepth: 5, forestConsensus: 2, lookbackDays: 730, fees: 0.05, slippage: 0.05,
    nTrees: 500, nBins: 5, minPrecision: 0.51, holdoutPct: 0.30,
    minHoldoutSamples: 10, minSamplesLeaf: 30,
  },
];

export function useConfigStore() {
  const [configs, setConfigs] = useState<SavedConfig[]>(defaultConfigs);

  const saveConfig = useCallback((config: Omit<SavedConfig, "id">) => {
    const newConfig: SavedConfig = { ...config, id: crypto.randomUUID() };
    setConfigs((prev) => [...prev, newConfig]);
    return newConfig;
  }, []);

  const deleteConfig = useCallback((id: string) => {
    setConfigs((prev) => prev.filter((c) => c.id !== id));
  }, []);

  return { configs, saveConfig, deleteConfig };
}

export const presetValues = {
  conservative: { sl: 1.5, tp: 3.0, timeLimitBars: 200, treeDepth: 3, forestConsensus: 4, lookbackDays: 1095, fees: 0.05, slippage: 0.05, nTrees: 500, nBins: 5, minPrecision: 0.55, holdoutPct: 0.35, minHoldoutSamples: 15, minSamplesLeaf: 50 },
  balanced: { sl: 1.0, tp: 3.0, timeLimitBars: 200, treeDepth: 5, forestConsensus: 2, lookbackDays: 730, fees: 0.05, slippage: 0.05, nTrees: 500, nBins: 5, minPrecision: 0.51, holdoutPct: 0.30, minHoldoutSamples: 10, minSamplesLeaf: 30 },
  aggressive: { sl: 0.8, tp: 4.0, timeLimitBars: 200, treeDepth: 7, forestConsensus: 2, lookbackDays: 365, fees: 0.05, slippage: 0.05, nTrees: 500, nBins: 4, minPrecision: 0.45, holdoutPct: 0.25, minHoldoutSamples: 5, minSamplesLeaf: 20 },
} as const;
