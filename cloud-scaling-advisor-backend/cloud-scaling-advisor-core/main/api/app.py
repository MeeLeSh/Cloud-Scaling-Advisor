"""HTTP API приложения.

Запуск из папки main:
    uvicorn api.app:app --reload
Документация и ручная проверка: http://127.0.0.1:8000/docs
"""

from __future__ import annotations

import io
import math
import os
import warnings
from dataclasses import asdict
from typing import Annotated

import pandas as pd
from experiment import run_backtest, validate_dataset
from experiment.run import DEFAULT_MODELS
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from .economics import EconomicParams, compute_costs
from .schemas import EvaluationResponse, ModelInfo, Recommendation

REFERENCE = "oracle"
MAX_FILE_BYTES = 50 * 1024 * 1024
# Адреса фронтенда, которым разрешено обращаться к API (через запятую)
CORS_ORIGINS = os.getenv("ADVISOR_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")

MODELS_INFO = {
    "oracle": (
        "Оракул",
        "Идеал: знает нагрузку заранее.",
    ),
    "hpa": (
        "HPA",
        "Реагирует на текущую нагрузку.",
    ),
    "holt_winters": (
        "Holt-Winters",
        "Сглаживание с суточной сезонностью.",
    ),
    "lightgbm": (
        "LightGBM",
        "Прогноз по прошлой нагрузке и календарю.",
    ),
}

app = FastAPI(title="Cloud Scaling Advisor API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in CORS_ORIGINS.split(",") if origin.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/models")
def list_models() -> list[ModelInfo]:
    """Модели, которые можно указать в /api/evaluate."""
    return [
        ModelInfo(name=name, title=title, description=description)
        for name, (title, description) in MODELS_INFO.items()
    ]


def _parse_models(raw: str) -> list[str]:
    """'hpa, holt_winters' -> ['oracle', 'hpa', 'holt_winters']. Оракул нужен всегда — он эталон."""
    names = [name.strip() for name in raw.split(",") if name.strip()]
    unknown = [name for name in names if name not in DEFAULT_MODELS]
    if unknown:
        raise HTTPException(422, f"неизвестные модели {unknown}; доступны {list(DEFAULT_MODELS)}")
    if not names:
        raise HTTPException(422, "не указано ни одной модели")
    return list(dict.fromkeys([REFERENCE, *names]))


def _read_dataset(file: UploadFile) -> pd.DataFrame:
    data = file.file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, "файл больше 50 МБ")
    try:
        df = pd.read_parquet(io.BytesIO(data))
    except Exception as error:
        raise HTTPException(400, f"не удалось прочитать файл как Parquet: {error}") from error
    if "timestamp" in df.columns:  # время лежит колонкой, а не индексом — тоже принимаем
        df = df.set_index("timestamp")
    try:
        return validate_dataset(df, name=file.filename or "датасет")
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


def _recommendation_reasons(
    best: dict, results: list[dict], billing: str, sla: float, overpay: float
) -> list[dict]:
    """Причины выбора в виде кодов: текст собирает интерфейс."""
    cost_key = f"cost_{billing}"
    hpa = next((r for r in results if r["model"] == "hpa"), None)
    reasons: list[dict] = []

    if hpa and best["model"] != "hpa" and hpa[cost_key]["month"] > 0:
        saving = (1 - best[cost_key]["month"] / hpa[cost_key]["month"]) * 100
        if saving > 0:
            reasons.append({"code": "cheaper_than_hpa", "value": round(saving, 1)})
        else:
            reasons.append({"code": "pricier_than_hpa", "value": round(-saving, 1)})
    if best["model"] == "hpa":
        reasons.append({"code": "hpa_standard"})

    reasons.append({"code": "overpay", "value": round(overpay, 1)})

    shortage = best["shortage_intervals_pct"]
    if shortage == 0:
        reasons.append({"code": "no_shortage"})
    elif shortage <= sla:
        reasons.append(
            {"code": "shortage_within_sla", "value": round(shortage, 2), "value2": sla}
        )
    else:
        reasons.append(
            {"code": "shortage_above_sla", "value": round(shortage, 2), "value2": sla}
        )

    reasons.append({"code": "scaling_events", "value": best["scaling_events"]})
    return reasons


def _recommendation_option(
    results: list[dict], economics: EconomicParams, billing: str, sla: float
) -> dict:
    """Метод и ресурсы для одного способа оплаты.

    Правило выбора: сначала отбрасываем варианты с нехваткой выше порога,
    из оставшихся берём самый дешёвый, при равенстве — менее «дёрганый».
    """
    cost_key = f"cost_{billing}"
    candidates = [r for r in results if not r["is_reference"]] or results
    viable = [r for r in candidates if r["shortage_intervals_pct"] <= sla]
    meets_sla = bool(viable)
    best = min(viable or candidates, key=lambda r: (r[cost_key]["month"], r["scaling_events"]))

    oracle = next((r for r in results if r["is_reference"]), None)
    best_cost = best[cost_key]["month"]
    overpay = 0.0
    if oracle and oracle[cost_key]["month"] > 0:
        overpay = (best_cost / oracle[cost_key]["month"] - 1) * 100

    alternative = None
    others = [r for r in viable if r["model"] != best["model"]]
    if others and best_cost > 0:
        alt = min(others, key=lambda r: (r["scaling_events"], r[cost_key]["month"]))
        diff = (alt[cost_key]["month"] / best_cost - 1) * 100
        alternative = {
            "model": alt["model"],
            "title": alt["title"],
            "scaling_events": alt["scaling_events"],
            "other_scaling_events": best["scaling_events"],
            "diff_pct": round(diff, 1),
        }

    pods_per_node = economics.pods_per_node
    return {
        "model": best["model"],
        "title": best["title"],
        "cost_period": best[cost_key]["period"],
        "cost_month": best_cost,
        "overpay_vs_oracle_pct": overpay,
        "shortage_intervals_pct": best["shortage_intervals_pct"],
        "unserved_load_pct": best["unserved_load_pct"],
        "scaling_events": best["scaling_events"],
        "mean_pods": best["mean_pods"],
        "max_pods": best["max_pods"],
        "nodes_needed": math.ceil(best["max_pods"] / pods_per_node) if pods_per_node else 0,
        "pods_per_node": pods_per_node,
        "meets_sla": meets_sla,
        "reasons": _recommendation_reasons(best, results, billing, sla, overpay),
        "alternative": alternative,
    }


def _build_recommendation(
    results: list[dict], economics: EconomicParams, sla: float
) -> Recommendation:
    return Recommendation(
        sla_max_shortage_pct=sla,
        nodes=_recommendation_option(results, economics, "nodes", sla),
        pods=_recommendation_option(results, economics, "pods", sla),
    )


@app.post("/api/evaluate")
def evaluate(
    file: Annotated[UploadFile, File(description="Датасет в формате Parquet")],
    models: Annotated[str, Form(description="Модели через запятую")] = "hpa,holt_winters,lightgbm",
    train_days: Annotated[float, Form(gt=0, description="Суток на обучение")] = 10,
    cpu_price_per_hour: Annotated[float, Form(ge=0, description="Цена 1 vCPU в час")] = 1.24,
    ram_price_per_hour: Annotated[float, Form(ge=0, description="Цена 1 ГБ памяти в час")] = 0.33,
    pod_cpu: Annotated[float, Form(gt=0, description="vCPU, которые заказывает под")] = 1,
    pod_ram_gb: Annotated[float, Form(gt=0, description="ГБ памяти, которые заказывает под")] = 2,
    node_cpu: Annotated[float, Form(gt=0, description="vCPU на узле")] = 4,
    node_ram_gb: Annotated[float, Form(gt=0, description="ГБ памяти на узле")] = 8,
    node_scale_down_delay_minutes: Annotated[float, Form(ge=0)] = 0,
    currency: Annotated[str, Form()] = "RUB",
    sla_max_shortage_pct: Annotated[
        float, Form(ge=0, le=100, description="Допустимая доля интервалов с нехваткой мощности, %")
    ] = 1.0,
) -> EvaluationResponse:
    """Прогоняет модели на загруженном датасете и считает затраты по каждой."""
    names = _parse_models(models)
    df = _read_dataset(file)
    economics = EconomicParams(
        cpu_price_per_hour=cpu_price_per_hour,
        ram_price_per_hour=ram_price_per_hour,
        pod_cpu=pod_cpu,
        pod_ram_gb=pod_ram_gb,
        node_cpu=node_cpu,
        node_ram_gb=node_ram_gb,
        node_scale_down_delay_minutes=node_scale_down_delay_minutes,
        currency=currency,
    )
    try:
        economics.check()
    except ValueError as error:
        raise HTTPException(422, str(error)) from error

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            result = run_backtest(
                df,
                {name: DEFAULT_MODELS[name] for name in names},
                train_days=train_days,
                reference=REFERENCE,
            )
    except ValueError as error:
        raise HTTPException(422, str(error)) from error

    results = []
    for name in names:
        metrics = result.metrics.loc[name]
        costs = compute_costs(result.decisions[f"{name}.replicas"], economics)
        results.append(
            {
                "model": name,
                "title": MODELS_INFO[name][0],
                "is_reference": name == REFERENCE,
                "pod_hours": costs["pod_hours"],
                "node_hours": costs["node_hours"],
                "mean_pods": metrics["mean_pods"],
                "max_pods": int(metrics["max_pods"]),
                "scaling_events": int(metrics["scaling_events"]),
                "cost_pods": {
                    "period": costs["cost_pods_period"],
                    "month": costs["cost_pods_month"],
                },
                "cost_nodes": {
                    "period": costs["cost_nodes_period"],
                    "month": costs["cost_nodes_month"],
                },
                "overpay_vs_oracle_pct": metrics["cost_vs_reference"],
                "shortage_intervals_pct": 100 * metrics["sla_violation_rate"],
                "unserved_load_pct": 100 * metrics["unserved_share"],
                "seconds": metrics["seconds"],
            }
        )

    step = df.index[1] - df.index[0]
    params = result.params
    return EvaluationResponse(
        dataset={
            "filename": file.filename or "",
            "points": len(df),
            "step_minutes": step / pd.Timedelta(minutes=1),
            "start": str(df.index[0]),
            "end": str(df.index[-1]),
            "train_days": train_days,
            "test_days": params["test_points"] * step / pd.Timedelta(days=1),
            "test_start": params["test_start"],
            "test_end": params["test_end"],
        },
        service={
            "pod_capacity_rps": params["pod_capacity_rps"],
            "max_replicas": params["max_replicas"],
        },
        economics={
            **asdict(economics),
            "pod_price_per_hour": economics.pod_price_per_hour,
            "node_price_per_hour": economics.node_price_per_hour,
            "pods_per_node": economics.pods_per_node,
        },
        results=results,
        recommendation=_build_recommendation(results, economics, sla_max_shortage_pct),
        timeline={
            "timestamps": [t.isoformat() for t in result.decisions.index],
            "rps": result.decisions["rps"].round(2).tolist(),
            "replicas": {
                name: result.decisions[f"{name}.replicas"].astype(int).tolist() for name in names
            },
        },
    )
