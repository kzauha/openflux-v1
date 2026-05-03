export interface Chat {
  id: number;
  title: string;
  created_at: string;
}

export interface Message {
  id: number;
  chat_id: number;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  config_json?: string | null;
}

export interface ChatHistoryResponse {
  id: number;
  title: string;
  created_at: string;
  messages: Message[];
}

export interface SendMessageResponse {
  message_id: number;
  role: "assistant";
  content: string;
  strategy_id: number | null;
  action: "RUN_STRATEGY" | "CLARIFY" | "NONE";
}

const DEFAULT_BASE_URL = "http://localhost:8000";

function getBaseUrl() {
  const base = import.meta.env.VITE_API_BASE_URL || DEFAULT_BASE_URL;
  return base.replace(/\/$/, "");
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${getBaseUrl()}${path}`, init);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed: ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export async function listChats(): Promise<Chat[]> {
  return request<Chat[]>("/api/chats/");
}

export async function createChat(title?: string): Promise<Chat> {
  const query = title ? `?title=${encodeURIComponent(title)}` : "";
  return request<Chat>(`/api/chats/${query}`, { method: "POST" });
}

export async function getChatHistory(chatId: number): Promise<ChatHistoryResponse> {
  return request<ChatHistoryResponse>(`/api/chats/${chatId}`);
}

export async function sendChatMessage(
  chatId: number,
  text: string,
  customConfig?: CustomConfig
): Promise<SendMessageResponse> {
  const query = `?text=${encodeURIComponent(text)}`;
  return request<SendMessageResponse>(`/api/chats/${chatId}/message${query}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: customConfig ? JSON.stringify(customConfig) : undefined,
  });
}

export interface CustomConfig {
  // Global
  symbol?: string;
  timeframe?: string;
  sl_mult?: number;
  tp_mult?: number;
  max_bars?: number;

  // Data
  exchange_id?: string;
  days_back?: number;

  // Miner
  max_depth?: number;
  min_samples_leaf?: number;
  n_estimators?: number;
  n_bins?: number;
  min_forest_consensus?: number;
  n_splits?: number;
  holdout_pct?: number;
  min_precision?: number;
  min_holdout_samples?: number;
  similarity_threshold?: number;
  n_jobs?: number;

  // Backtest
  initial_capital?: number;
  fee_pct?: number;
  slippage_pct?: number;
}

export async function deleteChat(chatId: number): Promise<{ success: boolean }> {
  return request<{ success: boolean }>(`/api/chats/${chatId}`, { method: "DELETE" });
}

export async function runExperiment(
  chatId: number,
  config: CustomConfig
): Promise<SendMessageResponse> {
  return request<SendMessageResponse>(`/api/chats/${chatId}/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config),
  });
}

export interface StrategyStatus {
  id: number;
  name: string;
  symbol: string;
  timeframe: string;
  status: string;
  pipeline_run_id: string;
  metrics_json: string | null;
  config: Record<string, unknown> | null;
  created_at: string | null;
  completed_at: string | null;
}

export async function getStrategyStatus(strategyId: number): Promise<StrategyStatus> {
  return request<StrategyStatus>(`/api/strategies/${strategyId}`);
}

export interface MiningResults {
  summary: {
    total_trades: number;
    win_rate: number;
    avg_trade_return: number;
    net_profit: number;
    final_capital: number;
    profit_factor: number;
    max_drawdown: number;
  };
  rules: Array<Record<string, unknown>>;
  best_rules: Array<Record<string, unknown>>;
}

export async function getStrategyResults(strategyId: number): Promise<MiningResults> {
  return request<MiningResults>(`/api/strategies/${strategyId}/results`);
}

export async function renameChat(chatId: number, title: string): Promise<Chat> {
  const query = `?title=${encodeURIComponent(title)}`;
  return request<Chat>(`/api/chats/${chatId}${query}`, { method: "PATCH" });
}
