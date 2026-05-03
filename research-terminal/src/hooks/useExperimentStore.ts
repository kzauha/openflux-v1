import { useState, useCallback, useEffect } from "react";
import { createChat, deleteChat, listChats, renameChat } from "@/lib/api";

export interface Experiment {
  id: number;
  title: string;
  asset: string;
  timeframe: string;
  favorited: boolean;
}

const UNKNOWN_ASSET = "N/A";
const UNKNOWN_TIMEFRAME = "N/A";

function mapChatToExperiment(chat: { id: number; title: string }): Experiment {
  return {
    id: chat.id,
    title: chat.title,
    asset: UNKNOWN_ASSET,
    timeframe: UNKNOWN_TIMEFRAME,
    favorited: false,
  };
}

export function useExperimentStore() {
  const [experiments, setExperiments] = useState<Experiment[]>([]);
  const [selectedId, setSelectedId] = useState<number>(-1);

  useEffect(() => {
    let isMounted = true;
    listChats()
      .then((chats) => {
        if (!isMounted) return;
        const mapped = chats.map(mapChatToExperiment);
        setExperiments(mapped);
        if (mapped.length > 0) {
          setSelectedId((current) => (current === -1 ? mapped[0].id : current));
        }
      })
      .catch(() => {
        if (!isMounted) return;
        setExperiments([]);
      });
    return () => {
      isMounted = false;
    };
  }, []);

  const createExperiment = useCallback(() => {
    const placeholder: Experiment = {
      id: Date.now(),
      title: "New Chat",
      asset: UNKNOWN_ASSET,
      timeframe: UNKNOWN_TIMEFRAME,
      favorited: false,
    };
    setExperiments((prev) => [placeholder, ...prev]);
    setSelectedId(placeholder.id);

    createChat()
      .then((chat) => {
        setExperiments((prev) => {
          const mapped = mapChatToExperiment(chat);
          const next = prev.map((exp) => (exp.id === placeholder.id ? mapped : exp));
          return next;
        });
        setSelectedId(chat.id);
      })
      .catch(() => {
        setExperiments((prev) => prev.filter((exp) => exp.id !== placeholder.id));
        setSelectedId((current) => (current === placeholder.id ? -1 : current));
      });

    return placeholder;
  }, []);

  const deleteExperiment = useCallback((id: number) => {
    setExperiments((prev) => prev.filter((e) => e.id !== id));
    setSelectedId((curr) => {
      if (curr === id) {
        const remaining = experiments.filter((e) => e.id !== id);
        return remaining[0]?.id ?? -1;
      }
      return curr;
    });

    if (id > 0) {
      deleteChat(id).catch(() => {
        // Keep UI responsive; errors can be handled via toast later.
      });
    }
  }, [experiments]);

  const toggleFavorite = useCallback((id: number) => {
    setExperiments((prev) =>
      prev.map((e) => (e.id === id ? { ...e, favorited: !e.favorited } : e))
    );
  }, []);

  const renameExperiment = useCallback((id: number, title: string) => {
    setExperiments((prev) =>
      prev.map((e) => (e.id === id ? { ...e, title } : e))
    );
    if (id > 0) {
      renameChat(id, title).catch(() => {});
    }
  }, []);

  return { experiments, selectedId, setSelectedId, createExperiment, deleteExperiment, toggleFavorite, renameExperiment };
}
