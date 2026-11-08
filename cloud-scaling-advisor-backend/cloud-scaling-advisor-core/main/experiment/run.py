"""Запуск эксперимента из командной строки.

Из папки main (DATA = researchDatasets/huaweiDataset/processed):
    python -m experiment.run --data DATA/service28_day28_14d_5min.parquet
    python -m experiment.run --data DATA/*.parquet

Для каждого файла — результаты в experiment/results/<имя файла>/,
для всех вместе — сводка experiment/results/summary.md.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from pathlib import Path

import pandas as pd
from model import HoltWintersModel, HPAModel, LightGBMModel, OracleModel

from .backtest import ModelFactory, run_backtest
from .dataset import load_dataset

RESULTS_DIR = Path(__file__).resolve().parent / "results"

# Модели по умолчанию: имя -> фабрика (профиль сервиса, весь датасет) -> модель
DEFAULT_MODELS: dict[str, ModelFactory] = {
    "oracle": lambda profile, df: OracleModel(profile, actual=df),
    "hpa": lambda profile, df: HPAModel(profile),
    "holt_winters": lambda profile, df: HoltWintersModel(profile),
    "lightgbm": lambda profile, df: LightGBMModel(profile),
}

LABELS = {
    "cost_vs_reference": "Переплата к оракулу, %",
    "sla_violation_rate": "Нехватка мощности, % интервалов",
    "unserved_share": "Необслуженная нагрузка, %",
    "overprovision_pods": "Лишних подов, в среднем",
    "pod_hours": "Под-часы",
    "mean_pods": "Подов, в среднем",
    "scaling_events": "Изменений числа подов",
    "coverage": "Покрытие плана",
    "mape": "Ошибка прогноза, %",
    "seconds": "Время, с",
}


def pretty(table: pd.DataFrame) -> pd.DataFrame:
    """Таблица метрик для чтения человеком: проценты, русские названия."""
    t = table.copy()
    for column in ("sla_violation_rate", "unserved_share"):
        t[column] *= 100
    return t[[c for c in LABELS if c in t.columns]].rename(columns=LABELS)


def run_one(
    path: Path, models: dict[str, ModelFactory], train_days: float, out: Path
) -> pd.DataFrame:
    df = load_dataset(path)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # statsmodels предупреждает о сходимости — не мешает
        result = run_backtest(df, models, train_days=train_days)
    out.mkdir(parents=True, exist_ok=True)
    result.metrics.to_csv(out / "metrics.csv")
    (out / "metrics.md").write_text(
        pretty(result.metrics).to_markdown(floatfmt=".2f"), encoding="utf-8"
    )
    result.decisions.to_parquet(out / "decisions.parquet")
    result.reasons.to_parquet(out / "reasons.parquet")
    params = result.params | {"dataset": str(path), "models": list(models)}
    (out / "params.json").write_text(
        json.dumps(params, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return result.metrics


def summarize(results_dir: Path) -> pd.DataFrame:
    """Сводка по всем прогонам в results_dir."""
    tables = []
    for path in sorted(results_dir.glob("*/metrics.csv")):
        t = pd.read_csv(path)
        t["run"] = path.parent.name
        tables.append(t)
    if not tables:
        raise SystemExit(f"в {results_dir} нет результатов")
    runs = pd.concat(tables, ignore_index=True)
    runs.to_csv(results_dir / "all_runs.csv", index=False)

    # Победитель прогона: самая дешёвая модель с нехваткой мощности не больше 1% (кроме эталона)
    ok = runs[(runs["model"] != "oracle") & (runs["sla_violation_rate"] <= 0.01)]
    winners = ok.loc[ok.groupby("run")["pod_hours"].idxmin(), "model"].value_counts()

    g = runs.groupby("model")
    summary = pd.DataFrame(
        {
            "Прогонов": g.size(),
            "Переплата к оракулу, медиана %": g["cost_vs_reference"].median(),
            "Переплата к оракулу, p90 %": g["cost_vs_reference"].quantile(0.9),
            "Нехватка мощности, ср. %": g["sla_violation_rate"].mean() * 100,
            "Прогонов с нехваткой ≤1%, %": g["sla_violation_rate"].apply(
                lambda s: (s <= 0.01).mean() * 100
            ),
            "Изменений подов, медиана": g["scaling_events"].median(),
            "Ошибка прогноза, медиана %": g["mape"].median() if "mape" in runs else None,
            "Побед": winners,
        }
    ).fillna({"Побед": 0})
    summary = summary.sort_values("Переплата к оракулу, медиана %")
    summary.to_csv(results_dir / "summary.csv")
    (results_dir / "summary.md").write_text(summary.to_markdown(floatfmt=".1f"), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Прогон моделей масштабирования на датасетах")
    parser.add_argument(
        "--data",
        nargs="+",
        type=Path,
        required=True,
        help="один или несколько Parquet-файлов из конвертера",
    )
    parser.add_argument(
        "--models",
        default=",".join(DEFAULT_MODELS),
        help=f"модели через запятую (по умолчанию все: {', '.join(DEFAULT_MODELS)})",
    )
    parser.add_argument(
        "--train-days", type=float, default=10, help="суток на обучение (по умолчанию 10)"
    )
    parser.add_argument("--out", type=Path, default=RESULTS_DIR, help="папка результатов")
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="не пересчитывать файлы, для которых уже есть результаты",
    )
    args = parser.parse_args()

    names = [m.strip() for m in args.models.split(",")]
    unknown = [m for m in names if m not in DEFAULT_MODELS]
    if unknown:
        sys.exit(f"неизвестные модели {unknown}; есть: {', '.join(DEFAULT_MODELS)}")
    models = {name: DEFAULT_MODELS[name] for name in names}

    for path in args.data:
        out = args.out / path.stem
        if args.skip_existing and (out / "metrics.csv").exists():
            print(f"{path.name}: уже посчитан, пропускаю")
            continue
        started = time.time()
        try:
            table = run_one(path, models, args.train_days, out)
        except ValueError as error:
            print(f"{path.name}: ОШИБКА — {error}")
            continue
        print(f"\n{path.name} ({time.time() - started:.0f} с) -> {out}")
        with pd.option_context("display.width", 200, "display.float_format", "{:.2f}".format):
            print(pretty(table).to_string())

    if len(list(args.out.glob("*/metrics.csv"))) > 1:
        summary = summarize(args.out)
        print(f"\nСводка по {int(summary['Прогонов'].max())} прогонам -> {args.out / 'summary.md'}")
        with pd.option_context("display.width", 200, "display.float_format", "{:.1f}".format):
            print(summary.to_string())


if __name__ == "__main__":
    main()
