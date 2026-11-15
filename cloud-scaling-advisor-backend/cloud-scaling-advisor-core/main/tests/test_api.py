"""Тесты API. Запуск из папки cloud-scaling-advisor-core: uv run pytest"""

import io

import numpy as np
import pandas as pd
import pytest
from api.app import app
from fastapi.testclient import TestClient

client = TestClient(app)


def make_dataset(days: int = 4) -> pd.DataFrame:
    """Синтетический сервис: суточная волна нагрузки, шаг 5 минут."""
    index = pd.date_range("2023-01-02", periods=days * 288, freq="5min", tz="UTC", name="timestamp")
    minutes = np.arange(len(index)) * 5
    rng = np.random.default_rng(0)
    rps = 1000 + 800 * np.sin(2 * np.pi * minutes / 1440) + rng.normal(0, 20, len(index))
    return pd.DataFrame(
        {
            "requests": rps * 300,
            "rps": rps,
            "instances": np.ceil(rps / 200),
            "cpu_usage": 0.5,
            "function_delay": 10.0,
        },
        index=index,
    )


def to_parquet(df: pd.DataFrame) -> bytes:
    buffer = io.BytesIO()
    df.to_parquet(buffer)
    return buffer.getvalue()


@pytest.fixture(scope="module")
def parquet() -> bytes:
    return to_parquet(make_dataset())


def post(parquet: bytes, **form):
    return client.post("/api/evaluate", files={"file": ("service.parquet", parquet)}, data=form)


def test_models():
    names = [m["name"] for m in client.get("/api/models").json()]
    assert names == ["oracle", "hpa", "holt_winters", "lightgbm"]


def test_evaluate(parquet):
    response = post(parquet, models="hpa,holt_winters,lightgbm", train_days=3)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["dataset"]["test_days"] == 1
    results = {r["model"]: r for r in body["results"]}
    assert list(results) == [
        "oracle",
        "hpa",
        "holt_winters",
        "lightgbm",
    ]  # оракул добавляется всегда
    assert results["oracle"]["is_reference"] and results["oracle"]["overpay_vs_oracle_pct"] == 0
    economics = body["economics"]
    assert economics["pod_price_per_hour"] == pytest.approx(1 * 1.24 + 2 * 0.33)
    assert economics["node_price_per_hour"] == pytest.approx(4 * 1.24 + 8 * 0.33)
    assert economics["pods_per_node"] == 4
    for r in results.values():
        assert r["cost_pods"]["period"] == pytest.approx(r["pod_hours"] * 1.90)
        assert r["cost_pods"]["month"] == pytest.approx(r["cost_pods"]["period"] * 30)
        assert r["cost_nodes"]["period"] == pytest.approx(r["node_hours"] * 7.60)
        assert r["node_hours"] * 4 >= r["pod_hours"]  # узлы вмещают все поды
    assert results["hpa"]["pod_hours"] > results["oracle"]["pod_hours"]
    timeline = body["timeline"]
    assert len(timeline["timestamps"]) == len(timeline["rps"]) == 288
    assert sum(timeline["replicas"]["hpa"]) / 12 == pytest.approx(results["hpa"]["pod_hours"])


def test_prices_change_cost(parquet):
    prices = {"cpu_price_per_hour": 1, "ram_price_per_hour": 0.5}
    cheap = post(parquet, models="hpa", train_days=3, **prices).json()
    prices = {"cpu_price_per_hour": 2, "ram_price_per_hour": 1}
    costly = post(parquet, models="hpa", train_days=3, **prices).json()
    assert costly["results"][1]["cost_pods"]["period"] == pytest.approx(
        2 * cheap["results"][1]["cost_pods"]["period"]
    )
    assert costly["results"][1]["pod_hours"] == cheap["results"][1]["pod_hours"]


def test_errors(parquet):
    assert post(parquet, models="arima").status_code == 422
    assert post(b"not a parquet", models="hpa").status_code == 400
    assert post(to_parquet(make_dataset().drop(columns="rps")), models="hpa").status_code == 422
    assert post(parquet, models="hpa", train_days=10).status_code == 422  # ряд всего 4 суток
    assert post(parquet, models="hpa", pod_cpu=0).status_code == 422
    assert post(parquet, models="hpa", pod_ram_gb=16).status_code == 422  # под больше узла


def test_pod_size_limits_pods_per_node(parquet):
    """Под 1 vCPU + 4 ГБ на узле 4 vCPU + 8 ГБ: по памяти помещается только два."""
    body = post(parquet, models="hpa", train_days=3, pod_ram_gb=4).json()
    assert body["economics"]["pods_per_node"] == 2
    hpa = body["results"][1]
    assert hpa["node_hours"] * 2 >= hpa["pod_hours"]
