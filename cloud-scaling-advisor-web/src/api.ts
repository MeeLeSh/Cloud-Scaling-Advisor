import type { Evaluation, ModelInfo, Settings } from "./types";

/** Достаёт текст ошибки из ответа FastAPI: {"detail": "..."} или список ошибок валидации. */
async function errorText(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) {
      return body.detail
        .map((e: { loc?: string[]; msg: string }) => `${e.loc?.at(-1) ?? ""}: ${e.msg}`)
        .join("; ");
    }
  } catch {
    /* ответ не JSON — ниже вернём код */
  }
  return `Сервер ответил с кодом ${response.status}`;
}

export async function fetchModels(): Promise<ModelInfo[]> {
  const response = await fetch("/api/models");
  if (!response.ok) throw new Error(await errorText(response));
  return response.json();
}

export async function evaluate(file: File, settings: Settings): Promise<Evaluation> {
  const form = new FormData();
  form.append("file", file);
  form.append("models", settings.models.join(","));
  form.append("train_days", String(settings.train_days));
  form.append("sla_max_shortage_pct", String(settings.sla_max_shortage_pct));
  form.append("cpu_price_per_hour", String(settings.cpu_price_per_hour));
  form.append("ram_price_per_hour", String(settings.ram_price_per_hour));
  form.append("pod_cpu", String(settings.pod_cpu));
  form.append("pod_ram_gb", String(settings.pod_ram_gb));
  form.append("node_cpu", String(settings.node_cpu));
  form.append("node_ram_gb", String(settings.node_ram_gb));
  form.append("currency", settings.currency);

  let response: Response;
  try {
    response = await fetch("/api/evaluate", { method: "POST", body: form });
  } catch {
    throw new Error("Не удалось связаться с сервером. Проверьте, что бэкенд запущен.");
  }
  if (!response.ok) throw new Error(await errorText(response));
  return response.json();
}
