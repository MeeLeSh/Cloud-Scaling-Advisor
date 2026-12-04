import { useEffect, useState } from "react";
import { evaluate, fetchModels } from "./api";
import { EmptyState } from "./components/EmptyState";
import { Results } from "./components/Results";
import { SetupPanel } from "./components/SetupPanel";
import type { Evaluation, ModelInfo, Settings } from "./types";

// Запасной список, если бэкенд недоступен при открытии страницы
const FALLBACK_MODELS: ModelInfo[] = [
  { name: "oracle", title: "Оракул", description: "Идеал: знает нагрузку заранее." },
  { name: "hpa", title: "HPA", description: "Реагирует на текущую нагрузку." },
  { name: "holt_winters", title: "Holt-Winters", description: "Сглаживание с суточной сезонностью." },
  { name: "lightgbm", title: "LightGBM", description: "Прогноз по прошлой нагрузке и календарю." },
];

const DEFAULT_SETTINGS: Settings = {
  models: ["hpa", "holt_winters", "lightgbm"],
  train_days: 10,
  sla_max_shortage_pct: 1,
  cpu_price_per_hour: 1.24,
  ram_price_per_hour: 0.33,
  pod_cpu: 1,
  pod_ram_gb: 2,
  node_cpu: 4,
  node_ram_gb: 8,
  currency: "RUB",
};

type Status = { kind: "idle" } | { kind: "loading" } | { kind: "error"; message: string };

export function App() {
  const [models, setModels] = useState<ModelInfo[]>(FALLBACK_MODELS);
  const [settings, setSettings] = useState<Settings>(DEFAULT_SETTINGS);
  const [file, setFile] = useState<File | null>(null);
  const [status, setStatus] = useState<Status>({ kind: "idle" });
  const [result, setResult] = useState<Evaluation | null>(null);

  useEffect(() => {
    fetchModels()
      .then(setModels)
      .catch(() => undefined); // останется запасной список
  }, []);

  async function run() {
    if (!file) return;
    setStatus({ kind: "loading" });
    try {
      setResult(await evaluate(file, settings));
      setStatus({ kind: "idle" });
    } catch (error) {
      setStatus({ kind: "error", message: error instanceof Error ? error.message : String(error) });
    }
  }

  return (
    <div className="layout">
      <SetupPanel
        models={models.filter((m) => m.name !== "oracle")}
        settings={settings}
        onSettings={setSettings}
        file={file}
        onFile={setFile}
        loading={status.kind === "loading"}
        onRun={run}
      />
      <main className="content" aria-busy={status.kind === "loading"}>
        {status.kind === "error" && (
          <div className="alert" role="alert">
            <strong>Расчёт не выполнен.</strong> {status.message}
          </div>
        )}
        {status.kind === "loading" && (
          <div className="progress" role="status">
            <span className="progress-bar" />
            Модели считают тестовую часть ряда. Обычно 5–15 секунд.
          </div>
        )}
        {result ? <Results data={result} /> : <EmptyState />}
      </main>
    </div>
  );
}
