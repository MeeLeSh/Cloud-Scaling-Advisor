import type { Billing, ModelResult, Period } from "./types";

/** Цвет модели закреплён за ней навсегда и не зависит от того, какие модели выбраны. */
export const MODEL_COLORS: Record<string, string> = {
  oracle: "#8792a2",
  hpa: "#eb6834",
  holt_winters: "#2a78d6",
  lightgbm: "#1baf7a",
};

export const colorOf = (model: string) => MODEL_COLORS[model] ?? "#6250d6";

/** Порог «нехватки мощности практически нет», % интервалов. */
export const SHORTAGE_OK_PCT = 1;

export function number(value: number, digits = 0): string {
  return value.toLocaleString("ru-RU", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function money(value: number, currency: string, digits = 0): string {
  try {
    return value.toLocaleString("ru-RU", {
      style: "currency",
      currency,
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });
  } catch {
    return `${number(value, digits)} ${currency}`; // нестандартный код валюты
  }
}

export function percent(value: number, digits = 1): string {
  return `${number(value, digits)} %`;
}

export function signedPercent(value: number): string {
  return `${value > 0 ? "+" : value < 0 ? "−" : ""}${number(Math.abs(value), 1)} %`;
}

/** Русское склонение: 1 под, 2 пода, 5 подов. */
export function plural(value: number, one: string, few: string, many: string): string {
  const mod10 = Math.abs(Math.round(value)) % 10;
  const mod100 = Math.abs(Math.round(value)) % 100;
  if (mod10 === 1 && mod100 !== 11) return one;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few;
  return many;
}

export function costOf(result: ModelResult, billing: Billing, period: Period): number {
  return (billing === "pods" ? result.cost_pods : result.cost_nodes)[period];
}

/** Цена пода и узла и вместимость узла — те же формулы, что на бэкенде (api/economics.py). */
export function derive(s: {
  cpu_price_per_hour: number;
  ram_price_per_hour: number;
  pod_cpu: number;
  pod_ram_gb: number;
  node_cpu: number;
  node_ram_gb: number;
}) {
  return {
    podPrice: s.pod_cpu * s.cpu_price_per_hour + s.pod_ram_gb * s.ram_price_per_hour,
    nodePrice: s.node_cpu * s.cpu_price_per_hour + s.node_ram_gb * s.ram_price_per_hour,
    podsPerNode: Math.floor(Math.min(s.node_cpu / s.pod_cpu, s.node_ram_gb / s.pod_ram_gb) + 1e-9),
  };
}

export function dateTime(iso: string): string {
  return new Date(iso).toLocaleString("ru-RU", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
  });
}

export function day(iso: string): string {
  return new Date(iso).toLocaleDateString("ru-RU", {
    day: "numeric",
    month: "long",
    timeZone: "UTC",
  });
}
