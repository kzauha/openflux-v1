import { useState, useCallback } from "react";
import { Header } from "@/components/Header";
import { ChatHistory } from "@/components/ChatHistory";
import { ChatPanel } from "@/components/ChatPanel";
import { KernelPanel } from "@/components/KernelPanel";
import { SettingsModal } from "@/components/SettingsModal";
import { useExperimentStore } from "@/hooks/useExperimentStore";
import { useConfigStore } from "@/hooks/useConfigStore";
import { PanelLeftOpen, PanelRightOpen } from "lucide-react";
import type { CustomConfig } from "@/lib/api";
import { runExperiment, createChat } from "@/lib/api";

const Index = () => {
  const { experiments, selectedId, setSelectedId, createExperiment, deleteExperiment, toggleFavorite, renameExperiment } = useExperimentStore();
  const { configs, saveConfig, deleteConfig } = useConfigStore();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [leftOpen, setLeftOpen] = useState(true);
  const [rightOpen, setRightOpen] = useState(true);

  // Current config state from KernelPanel
  const [currentConfig, setCurrentConfig] = useState<CustomConfig | undefined>();

  // Trigger ChatPanel to refresh messages
  const [chatRefreshKey, setChatRefreshKey] = useState(0);

  const handleNewExperiment = () => {
    createExperiment();
  };

  // Track active strategy for polling
  const [activeStrategyId, setActiveStrategyId] = useState<number | null>(null);

  const handleRunExperiment = useCallback(async (config: CustomConfig) => {
    let chatId = selectedId;
    
    // Create a new chat if none selected
    if (chatId <= 0) {
      const newChat = await createChat(`${config.symbol || "BTC/USDT"} ${config.timeframe || "4h"}`);
      chatId = newChat.id;
      setSelectedId(chatId);
      // Wait a tick for state to propagate
      await new Promise(r => setTimeout(r, 100));
    }
    
    try {
      const response = await runExperiment(chatId, config);
      if (response.strategy_id) {
        setActiveStrategyId(response.strategy_id);
      }
      // Trigger ChatPanel to reload messages
      setChatRefreshKey(prev => prev + 1);
    } catch (err) {
      console.error("Run experiment failed:", err);
    }
  }, [selectedId, setSelectedId]);

  return (
    <div className="h-screen flex flex-col bg-background">
      <Header onSettingsClick={() => setSettingsOpen(true)} />
      <div className="flex-1 flex overflow-hidden">
        {/* Left sidebar or collapsed toggle */}
        {leftOpen ? (
          <div className="w-44 flex-shrink-0">
            <ChatHistory
              experiments={experiments}
              selectedId={selectedId}
              onSelect={setSelectedId}
              onNew={handleNewExperiment}
              onDelete={deleteExperiment}
              onToggleFavorite={toggleFavorite}
              onRename={renameExperiment}
              onCollapse={() => setLeftOpen(false)}
            />
          </div>
        ) : (
          <div className="flex-shrink-0 border-r border-border flex items-start">
            <button onClick={() => setLeftOpen(true)} className="p-2 text-muted-foreground hover:text-foreground transition-colors">
              <PanelLeftOpen className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Chat - Center */}
        <div className="flex-1 min-w-0 border-r border-border">
          <ChatPanel chatId={selectedId} customConfig={currentConfig} refreshKey={chatRefreshKey} pollStrategyId={activeStrategyId} onPollingDone={() => setActiveStrategyId(null)} />
        </div>

        {/* Right sidebar or collapsed toggle */}
        {rightOpen ? (
          <div className="w-[340px] xl:w-[420px] flex-shrink-0">
            <KernelPanel 
              configs={configs} 
              onSaveConfig={saveConfig} 
              onConfigChange={setCurrentConfig}
              onRunExperiment={handleRunExperiment}
              onCollapse={() => setRightOpen(false)} 
            />
          </div>
        ) : (
          <div className="flex-shrink-0 border-l border-border flex items-start">
            <button onClick={() => setRightOpen(true)} className="p-2 text-muted-foreground hover:text-foreground transition-colors">
              <PanelRightOpen className="w-4 h-4" />
            </button>
          </div>
        )}
      </div>

      <SettingsModal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        configs={configs}
        onSaveConfig={saveConfig}
        onDeleteConfig={deleteConfig}
      />
    </div>
  );
};

export default Index;
