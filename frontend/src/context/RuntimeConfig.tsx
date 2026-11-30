import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

export interface RuntimeConfig {
  demo_mode: boolean;
  mock_mode: boolean;
  knowledge_ready: boolean;
  document_count: number;
  sample_questions: string[];
  visitor_daily_limit: number | null;
}

const RuntimeContext = createContext<{
  config: RuntimeConfig | null;
  error: string;
  refresh: () => void;
}>({ config: null, error: "", refresh: () => {} });

export function RuntimeProvider({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<RuntimeConfig | null>(null);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const refresh = useCallback(() => setRevision(value => value + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    setError("");
    fetch("/api/v1/config", { signal: controller.signal })
      .then(async response => {
        if (!response.ok) throw new Error("暂时无法连接问答服务，请稍后重试。");
        return response.json() as Promise<RuntimeConfig>;
      })
      .then(setConfig)
      .catch(reason => {
        if (!controller.signal.aborted) setError(reason.message || "连接失败，请重试。");
      });
    return () => controller.abort();
  }, [revision]);

  return <RuntimeContext.Provider value={{ config, error, refresh }}>{children}</RuntimeContext.Provider>;
}

export const useRuntimeConfig = () => useContext(RuntimeContext);
