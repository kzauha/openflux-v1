import { useState, useRef, useEffect, useMemo, useCallback } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Send, Hexagon, Loader2, TrendingUp, TrendingDown, BarChart3, Target } from "lucide-react";
import { getChatHistory, sendChatMessage, getStrategyStatus, type CustomConfig } from "@/lib/api";

interface Message {
  id: number;
  role: "user" | "assistant" | "system";
  content: string;
  phase?: string;
}

interface ChatPanelProps {
  chatId: number;
  customConfig?: CustomConfig;
  refreshKey?: number;
  pollStrategyId?: number | null;
  onPollingDone?: () => void;
}

export function ChatPanel({ chatId, customConfig, refreshKey, pollStrategyId, onPollingDone }: ChatPanelProps) {
  const systemMessage = useMemo(() => ({
    id: 0,
    role: "system" as const,
    content: "Welcome to the Lab. Form a hypothesis -- the engine will test it.",
  }), []);

  const [messages, setMessages] = useState<Message[]>(() => [systemMessage]);
  const [input, setInput] = useState("");
  const [isThinking, setIsThinking] = useState(false);
  const [activeStrategyId, setActiveStrategyId] = useState<number | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const chatIdRef = useRef(chatId);
  chatIdRef.current = chatId;

  // Load chat history
  const loadHistory = useCallback(() => {
    if (chatId <= 0) {
      setMessages([systemMessage]);
      return;
    }
    getChatHistory(chatId)
      .then((history) => {
        const apiMessages = history.messages.map((msg) => ({
          id: msg.id,
          role: msg.role,
          content: msg.content,
        } as Message));
        setMessages([systemMessage, ...apiMessages]);
      })
      .catch(() => {
        setMessages([systemMessage]);
      });
  }, [chatId, systemMessage]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  // Poll for strategy completion
  const completedStrategiesRef = useRef<Set<number>>(new Set());

  // Clear polling when switching chats to prevent cross-contamination
  useEffect(() => {
    if (pollingRef.current) {
      clearInterval(pollingRef.current);
      pollingRef.current = null;
    }
    setActiveStrategyId(null);
  }, [chatId]);

  const startPolling = useCallback((strategyId: number) => {
    // Guard: don't poll the same strategy twice
    if (completedStrategiesRef.current.has(strategyId)) return;
    setActiveStrategyId(strategyId);
    
    // Clear any existing polling
    if (pollingRef.current) clearInterval(pollingRef.current);
    
    const pollChatId = chatIdRef.current;
    pollingRef.current = setInterval(async () => {
      // Double-check guard inside interval
      if (completedStrategiesRef.current.has(strategyId)) {
        if (pollingRef.current) clearInterval(pollingRef.current);
        pollingRef.current = null;
        return;
      }
      // Stop polling if user switched to a different chat
      if (chatIdRef.current !== pollChatId) {
        if (pollingRef.current) clearInterval(pollingRef.current);
        pollingRef.current = null;
        return;
      }
      try {
        const status = await getStrategyStatus(strategyId);
        
        if (status.status === "COMPLETED" || status.status === "FAILED") {
          if (pollingRef.current) clearInterval(pollingRef.current);
          pollingRef.current = null;
          completedStrategiesRef.current.add(strategyId);
          setActiveStrategyId(null);
          
          // Only reload if still on the same chat
          if (chatIdRef.current === pollChatId) {
            loadHistory();
          }
        }
      } catch {
        // Silently retry on network errors
      }
    }, 3000); // Poll every 3 seconds
  }, [loadHistory]);

  // Reload when refreshKey changes (e.g., after Run Experiment)
  useEffect(() => {
    if (refreshKey && refreshKey > 0) {
      // Short delay to let backend save messages
      const timer = setTimeout(() => {
        getChatHistory(chatId)
          .then((history) => {
            const apiMessages = history.messages.map((msg) => ({
              id: msg.id,
              role: msg.role,
              content: msg.content,
            } as Message));
            setMessages([systemMessage, ...apiMessages]);
          })
          .catch(() => {});
      }, 300);
      return () => clearTimeout(timer);
    }
  }, [refreshKey, chatId, systemMessage]);

  // Cleanup polling on unmount
  useEffect(() => {
    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current);
    };
  }, []);

  // Start polling when a strategy ID is passed from parent (Run Experiment button)
  useEffect(() => {
    if (pollStrategyId && pollStrategyId > 0) {
      startPolling(pollStrategyId);
      onPollingDone?.();
    }
  }, [pollStrategyId, startPolling, onPollingDone]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  const handleSend = () => {
    if (!input.trim()) return;
    if (chatId <= 0) return;
    const newMsg: Message = {
      id: messages.length + 1,
      role: "user",
      content: input.trim(),
    };
    setMessages((prev) => [...prev, newMsg]);
    setInput("");
    setIsThinking(true);

    sendChatMessage(chatId, newMsg.content, customConfig)
      .then((response) => {
        setMessages((prev) => [
          ...prev,
          {
            id: response.message_id,
            role: "assistant",
            content: response.content,
          },
        ]);
        // Start polling if a strategy was created
        if (response.strategy_id) {
          startPolling(response.strategy_id);
        }
      })
      .catch((error) => {
        setMessages((prev) => [
          ...prev,
          {
            id: prev.length + 1,
            role: "assistant",
            content: `Error: ${error.message || "Failed to send message."}`,
          },
        ]);
      })
      .finally(() => {
        setIsThinking(false);
      });
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div className="h-full flex flex-col bg-background">
      <div ref={scrollRef} className="flex-1 overflow-y-auto custom-scrollbar p-4 space-y-4">
        <AnimatePresence initial={false}>
          {messages.map((msg) => (
            <motion.div
              key={msg.id}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.2 }}
              className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
            >
              <div
                className={`max-w-[85%] ${
                  msg.role === "user"
                    ? "bg-secondary border border-border p-3"
                    : msg.role === "system"
                    ? "bg-transparent border border-accent/20 p-3"
                    : "bg-card border border-border p-3"
                }`}
              >
                <div className="flex items-center gap-2 mb-1.5">
                  {msg.role === "assistant" && <Hexagon className="w-3 h-3 text-accent" />}
                  <span className="font-mono text-[10px] text-muted-foreground">
                    {msg.role === "system" ? "SYSTEM" : msg.role === "assistant" ? "OPENFLUX" : "YOU"}
                  </span>
                  {msg.phase && (
                    <span className="font-mono text-[10px] text-accent">[{msg.phase}]</span>
                  )}
                </div>
                <div className="text-[15px] text-foreground/95 leading-relaxed whitespace-pre-wrap">
                  {isResultsMessage(msg.content) ? (
                    <ResultsRenderer content={msg.content} />
                  ) : (
                    msg.content.split(/(\*\*.*?\*\*)/g).map((part, i) =>
                      part.startsWith("**") && part.endsWith("**") ? (
                        <strong key={i} className="font-semibold text-foreground">
                          {part.slice(2, -2)}
                        </strong>
                      ) : part.startsWith("```") ? (
                        <pre key={i} className="mt-2 p-3 bg-background border border-border font-mono text-xs text-data-positive overflow-x-auto">
                          {part.replace(/```\n?/g, "")}
                        </pre>
                      ) : (
                        <span key={i}>{part}</span>
                      )
                    )
                  )}
                </div>
              </div>
            </motion.div>
          ))}
        </AnimatePresence>

        {isThinking && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            className="flex items-center gap-2 text-muted-foreground"
          >
            <Loader2 className="w-3 h-3 animate-spin text-accent" />
            <span className="font-mono text-xs">Processing...</span>
          </motion.div>
        )}

        {activeStrategyId && !isThinking && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            className="flex items-center gap-2 text-muted-foreground"
          >
            <Loader2 className="w-3 h-3 animate-spin text-accent" />
            <span className="font-mono text-xs">Pipeline running... awaiting results</span>
          </motion.div>
        )}
      </div>

      <div className="border-t border-border p-3">
        <div className="flex items-end gap-2 bg-card border border-border p-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Describe your hypothesis..."
            rows={1}
            className="flex-1 bg-transparent text-sm text-foreground placeholder:text-muted-foreground resize-none outline-none font-mono min-h-[20px] max-h-[120px]"
            style={{ height: "auto" }}
            onInput={(e) => {
              const target = e.target as HTMLTextAreaElement;
              target.style.height = "auto";
              target.style.height = Math.min(target.scrollHeight, 120) + "px";
            }}
          />
          <button
            onClick={handleSend}
            disabled={!input.trim() || isThinking}
            className="p-2 text-muted-foreground hover:text-accent disabled:opacity-30 transition-colors"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────
// Results Message Renderer
// ─────────────────────────────────────────────────────────────────

function isResultsMessage(content: string): boolean {
  return content.includes("**Mining Complete**") || content.includes("**No Tradeable Edge Found**");
}

interface ParsedRule {
  condition: string;
  holdoutLine: string;
  backtestLine: string;
}

function parseResultsContent(content: string): { title: string; noEdge: boolean; rules: ParsedRule[]; backtestLines: string[] } {
  if (content.includes("**No Tradeable Edge Found**")) {
    return { title: "No Tradeable Edge Found", noEdge: true, rules: [], backtestLines: [] };
  }

  const rules: ParsedRule[] = [];
  const backtestLines: string[] = [];
  const lines = content.split("\n");
  let i = 0;
  let inBacktest = false;

  while (i < lines.length) {
    const line = lines[i];
    if (line.trim() === "BACKTEST") {
      inBacktest = true;
      i++;
      continue;
    }
    if (inBacktest) {
      if (line.trim()) backtestLines.push(line.trim());
      i++;
      continue;
    }
    const ruleMatch = line.match(/^Rule \d+:\s*(.+)/);
    if (ruleMatch) {
      const condition = ruleMatch[1].trim();
      const holdoutLine = (i + 1 < lines.length) ? lines[i + 1].trim() : "";
      const backtestLine = (i + 2 < lines.length) ? lines[i + 2].trim() : "";
      rules.push({ condition, holdoutLine, backtestLine });
      i += 3;
    } else {
      i++;
    }
  }

  return { title: "Mining Complete", noEdge: false, rules, backtestLines };
}

function parseMetricValue(line: string, key: string): string {
  const regex = new RegExp(`${key}:\\s*([^|]+?)(?:\\s*\\||$)`);
  const match = line.match(regex);
  return match ? match[1].trim() : "--";
}

function ResultsRenderer({ content }: { content: string }) {
  const { title, noEdge, rules, backtestLines } = parseResultsContent(content);

  if (noEdge) {
    return (
      <div className="space-y-2">
        <div className="flex items-center gap-2">
          <Target className="w-4 h-4 text-muted-foreground" />
          <span className="font-mono text-sm font-semibold text-muted-foreground">{title}</span>
        </div>
        <p className="text-xs text-muted-foreground">
          The pipeline ran successfully but no rules survived validation.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <BarChart3 className="w-5 h-5 text-accent" />
        <span className="font-mono text-base font-semibold text-foreground">{title}</span>
        <span className="font-mono text-xs text-muted-foreground ml-auto">{rules.length} rule{rules.length !== 1 ? "s" : ""}</span>
      </div>

      {rules.map((rule, i) => {
        // Parse backtest ROI to determine color
        const roiStr = parseMetricValue(rule.backtestLine, "ROI");
        const roiPositive = roiStr.startsWith("+");
        const Icon = roiPositive ? TrendingUp : TrendingDown;
        const roiColor = roiPositive ? "text-data-positive" : "text-data-negative";

        return (
          <div key={i} className="border border-border bg-background/50 p-4 space-y-2.5 rounded-sm">
            <div className="flex items-start gap-2.5">
              <span className="font-mono text-xs text-accent font-bold shrink-0 mt-1">R{i + 1}</span>
              <span className="font-mono text-[13px] text-foreground leading-relaxed break-all">{rule.condition}</span>
            </div>

            <div className="flex flex-wrap gap-x-5 gap-y-1 pl-6">
              {rule.holdoutLine && rule.holdoutLine !== "--" && (
                <div className="font-mono text-xs text-muted-foreground/90">
                  {rule.holdoutLine}
                </div>
              )}
            </div>

            {rule.backtestLine && rule.backtestLine.includes("Backtest:") && !rule.backtestLine.includes("No trades") && (
              <div className="flex items-center gap-2 pl-6 pt-0.5">
                <Icon className={`w-3.5 h-3.5 ${roiColor}`} />
                <span className={`font-mono text-xs ${roiColor} font-bold`}>
                  {roiStr}
                </span>
                <span className="font-mono text-xs text-muted-foreground/90">
                  {rule.backtestLine.replace(/Backtest:\s*/, "").replace(/\s*\|\s*ROI:[^|]*/, "")}
                </span>
              </div>
            )}
            {rule.backtestLine && rule.backtestLine.includes("No trades") && (
              <div className="pl-6 font-mono text-xs text-muted-foreground/60">
                No backtest trades
              </div>
            )}
          </div>
        );
      })}

      {backtestLines.length > 0 && (() => {
        const allText = backtestLines.join("  |  ");
        const get = (key: string) => {
          const m = allText.match(new RegExp(`${key}:\\s*([^|]+?)(?:\\s*\\||$)`));
          return m ? m[1].trim() : null;
        };
        const roiVal = get("ROI");
        const roiPos = roiVal ? roiVal.startsWith("+") : false;
        const RoiIcon = roiPos ? TrendingUp : TrendingDown;
        const roiColor = roiPos ? "text-data-positive" : "text-data-negative";

        const metrics: { label: string; value: string; color?: string; bold?: boolean }[] = [
          { label: "Trades", value: allText.match(/(\d+)\s*trades/)?.[1] ?? "--" },
          { label: "W / L", value: allText.match(/(\d+W\s*\/\s*\d+L)/)?.[1] ?? "--" },
          { label: "Win Rate", value: get("WR") ?? "--" },
          { label: "Avg R", value: get("Avg R") ?? "--" },
          { label: "Sharpe", value: get("Sharpe") ?? "--" },
          { label: "Profit Factor", value: get("PF") ?? "--" },
          { label: "Max DD", value: get("Max DD") ?? "--" },
          { label: "Final Capital", value: get("Final") ?? "--" },
        ];

        return (
          <div className="pt-2 space-y-2.5">
            <div className="flex items-center gap-2">
              <span className="font-mono text-xs font-semibold text-muted-foreground">BACKTEST</span>
              {roiVal && (
                <div className="flex items-center gap-1.5 ml-auto">
                  <RoiIcon className={`w-3.5 h-3.5 ${roiColor}`} />
                  <span className={`font-mono text-sm font-bold ${roiColor}`}>{roiVal}</span>
                </div>
              )}
            </div>
            <div className="grid grid-cols-2 gap-x-6 gap-y-1.5">
              {metrics.map((m, i) => (
                <div key={i} className="flex justify-between items-baseline">
                  <span className="font-mono text-[11px] text-muted-foreground/70">{m.label}</span>
                  <span className={`font-mono text-xs ${m.color ?? "text-foreground/80"} ${m.bold ? "font-bold" : ""}`}>{m.value}</span>
                </div>
              ))}
            </div>
          </div>
        );
      })()}
    </div>
  );
}