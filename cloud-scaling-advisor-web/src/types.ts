// Типы повторяют ответы бэкенда (cloud-scaling-advisor-core/main/api/schemas.py)

export interface ModelInfo {
  name: string;
  title: string;
  description: string;
}

export interface Cost {
  period: number;
  month: number;
}

export interface ModelResult {
  model: string;
  title: string;
  is_reference: boolean;
  pod_hours: number;
  node_hours: number;
  mean_pods: number;
  max_pods: number;
  scaling_events: number;
  cost_pods: Cost;
  cost_nodes: Cost;
  overpay_vs_oracle_pct: number;
  shortage_intervals_pct: number;
  unserved_load_pct: number;
  seconds: number;
}

export interface RecommendationAlternative {
  model: string;
  title: string;
  scaling_events: number;
  other_scaling_events: number;
  /** Насколько альтернатива дороже (+) или дешевле (−) рекомендованной, % */
  diff_pct: number;
}

/** Причина выбора: код и числа, текст собирает интерфейс. */
export interface RecommendationReason {
  code: string;
  value: number | null;
  value2: number | null;
}

/** Готовое решение системы для одного способа оплаты. */
export interface RecommendationOption {
  model: string;
  title: string;
  cost_period: number;
  cost_month: number;
  overpay_vs_oracle_pct: number;
  shortage_intervals_pct: number;
  unserved_load_pct: number;
  scaling_events: number;
  mean_pods: number;
  max_pods: number;
  nodes_needed: number;
  pods_per_node: number;
  meets_sla: boolean;
  reasons: RecommendationReason[];
  alternative: RecommendationAlternative | null;
}

export interface Recommendation {
  sla_max_shortage_pct: number;
  nodes: RecommendationOption;
  pods: RecommendationOption;
}

export interface Evaluation {
  dataset: {
    filename: string;
    points: number;
    step_minutes: number;
    start: string;
    end: string;
    train_days: number;
    test_days: number;
    test_start: string;
    test_end: string;
  };
  service: { pod_capacity_rps: number; max_replicas: number };
  economics: {
    cpu_price_per_hour: number;
    ram_price_per_hour: number;
    pod_cpu: number;
    pod_ram_gb: number;
    node_cpu: number;
    node_ram_gb: number;
    pod_price_per_hour: number;
    node_price_per_hour: number;
    pods_per_node: number;
    node_scale_down_delay_minutes: number;
    currency: string;
  };
  results: ModelResult[];
  timeline: { timestamps: string[]; rps: number[]; replicas: Record<string, number[]> };
  recommendation: Recommendation;
}

/** То, что пользователь задаёт в форме. */
export interface Settings {
  models: string[];
  train_days: number;
  sla_max_shortage_pct: number;
  cpu_price_per_hour: number;
  ram_price_per_hour: number;
  pod_cpu: number;
  pod_ram_gb: number;
  node_cpu: number;
  node_ram_gb: number;
  currency: string;
}

export type Billing = "pods" | "nodes";
export type Period = "month" | "period";
