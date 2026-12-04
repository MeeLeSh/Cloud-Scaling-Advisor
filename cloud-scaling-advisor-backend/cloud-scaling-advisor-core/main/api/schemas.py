"""Схемы ответов API (то, что получает фронтенд)."""

from __future__ import annotations

from pydantic import BaseModel


class ModelInfo(BaseModel):
    name: str
    title: str
    description: str


class DatasetInfo(BaseModel):
    filename: str
    points: int
    step_minutes: float
    start: str
    end: str
    train_days: float
    test_days: float
    test_start: str
    test_end: str


class ServiceInfo(BaseModel):
    pod_capacity_rps: float
    max_replicas: int


class Economics(BaseModel):
    # что задал пользователь
    cpu_price_per_hour: float
    ram_price_per_hour: float
    pod_cpu: float
    pod_ram_gb: float
    node_cpu: float
    node_ram_gb: float
    # что из этого получилось
    pod_price_per_hour: float
    node_price_per_hour: float
    pods_per_node: int
    node_scale_down_delay_minutes: float
    currency: str


class Cost(BaseModel):
    """Затраты: за тестовый период и в пересчёте на месяц (30 суток)."""

    period: float
    month: float


class ModelResult(BaseModel):
    model: str
    title: str
    is_reference: bool
    # ресурсы
    pod_hours: float
    node_hours: float
    mean_pods: float
    max_pods: int
    scaling_events: int
    # деньги
    cost_pods: Cost
    cost_nodes: Cost
    overpay_vs_oracle_pct: float
    # надёжность
    shortage_intervals_pct: float
    unserved_load_pct: float
    seconds: float


class Timeline(BaseModel):
    """Ряд по интервалам теста — для графиков."""

    timestamps: list[str]
    rps: list[float]
    replicas: dict[str, list[int]]  # модель -> число подов на каждом интервале


class RecommendationAlternative(BaseModel):
    """Запасной вариант: чем он отличается от рекомендованного."""

    model: str
    title: str
    scaling_events: int
    other_scaling_events: int
    diff_pct: float


class RecommendationReason(BaseModel):
    """Причина выбора: код и числа, текст собирает интерфейс."""

    code: str
    value: float | None = None
    value2: float | None = None


class RecommendationOption(BaseModel):
    """Готовое решение для одного способа оплаты."""

    model: str
    title: str
    cost_period: float
    cost_month: float
    overpay_vs_oracle_pct: float
    shortage_intervals_pct: float
    unserved_load_pct: float
    scaling_events: int
    mean_pods: float
    max_pods: int
    nodes_needed: int
    pods_per_node: int
    meets_sla: bool
    reasons: list[RecommendationReason]
    alternative: RecommendationAlternative | None


class Recommendation(BaseModel):
    """Рекомендация системы: какой метод взять и сколько ресурсов нужно."""

    sla_max_shortage_pct: float
    nodes: RecommendationOption
    pods: RecommendationOption


class EvaluationResponse(BaseModel):
    dataset: DatasetInfo
    service: ServiceInfo
    economics: Economics
    results: list[ModelResult]
    timeline: Timeline
    recommendation: Recommendation
