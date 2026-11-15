import { useState } from "react";
import { SHORTAGE_OK_PCT, costOf, day, money, number, percent } from "../format";
import type { Billing, Evaluation, ModelResult, Period } from "../types";
import { CostBars } from "./CostBars";
import { MetricsTable } from "./MetricsTable";
import { TimelineChart } from "./TimelineChart";

export function Results({ data }: { data: Evaluation }) {
  const [billing, setBilling] = useState<Billing>("nodes");
  const [period, setPeriod] = useState<Period>("month");
  const { dataset, service, economics } = data;
  const periodLabel = period === "month" ? "в месяц" : `за ${number(dataset.test_days, 1)} сут. теста`;

  return (
    <div className="results">
      <Verdict data={data} billing={billing} />

      <section className="block">
        <div className="block-head">
          <div>
            <h3>Затраты на сервис {periodLabel}</h3>
            <p className="muted">
              Серая часть — столько стоил бы идеал. Цветная — переплата модели сверх него.
            </p>
          </div>
          <div className="toggles">
            <Segmented
              label="Способ оплаты"
              value={billing}
              onChange={setBilling}
              options={[
                ["nodes", "За узлы"],
                ["pods", "За поды"],
              ]}
            />
            <Segmented
              label="Период"
              value={period}
              onChange={setPeriod}
              options={[
                ["month", "Месяц"],
                ["period", "Тест"],
              ]}
            />
          </div>
        </div>
        <CostBars results={data.results} billing={billing} period={period} currency={economics.currency} />
        <p className="muted small">
          {billing === "pods"
            ? `Оплата за поды: под (${number(economics.pod_cpu, 2)} vCPU, ${number(economics.pod_ram_gb, 1)} ГБ) стоит ${money(economics.pod_price_per_hour, economics.currency, 2)} в час, платим за каждый час работы каждого пода. Так тарифицируются GKE Autopilot и AWS Fargate.`
            : `Оплата за узлы: узел (${number(economics.node_cpu)} vCPU, ${number(economics.node_ram_gb)} ГБ) стоит ${money(economics.node_price_per_hour, economics.currency, 2)} в час и вмещает подов: ${economics.pods_per_node}.${economics.node_scale_down_delay_minutes > 0 ? ` Пустой узел удаляется через ${number(economics.node_scale_down_delay_minutes)} мин.` : ""} Так тарифицируется обычный арендованный кластер Kubernetes.`}
          {period === "month" && " Месяц — затраты за тест, пересчитанные на 30 суток."}
        </p>
      </section>

      <section className="block">
        <div className="block-head">
          <div>
            <h3>Нагрузка и мощность, которую держала каждая модель</h3>
            <p className="muted">
              Мощность = поды × {number(service.pod_capacity_rps)} запросов в секунду на под. Зазор
              над нагрузкой — оплаченный запас; линия ниже нагрузки — нехватка мощности. По вертикали —
              запросов в секунду.
            </p>
          </div>
        </div>
        <TimelineChart data={data} />
      </section>

      <section className="block">
        <div className="block-head">
          <h3>Все показатели</h3>
        </div>
        <MetricsTable results={data.results} billing={billing} period={period} currency={economics.currency} />
      </section>

      <p className="muted small facts">
        {dataset.filename}: {number(dataset.points)} интервалов по {number(dataset.step_minutes)} мин.
        Обучение — {number(dataset.train_days)} сут., тест — {number(dataset.test_days, 1)} сут. (
        {day(dataset.test_start)} – {day(dataset.test_end)}). Мощность пода оценена по обучающей
        части: {number(service.pod_capacity_rps)} запросов в секунду.
      </p>
    </div>
  );
}

/** Главный вывод одной фразой: какая модель выгоднее и насколько. */
function Verdict({ data, billing }: { data: Evaluation; billing: Billing }) {
  const currency = data.economics.currency;
  const cost = (r: ModelResult) => costOf(r, billing, "month");
  const candidates = data.results.filter((r) => !r.is_reference);
  const oracle = data.results.find((r) => r.is_reference);
  if (candidates.length === 0 || !oracle) return null;

  const reliable = candidates.filter((r) => r.shortage_intervals_pct <= SHORTAGE_OK_PCT);
  const pool = reliable.length > 0 ? reliable : candidates;
  const best = pool.reduce((a, b) => (cost(b) < cost(a) ? b : a));
  const hpa = candidates.find((r) => r.model === "hpa");
  const overIdeal = (cost(best) / cost(oracle) - 1) * 100;

  let headline: string;
  if (hpa && best.model !== "hpa") {
    const saving = cost(hpa) - cost(best);
    headline = `${best.title} обходится на ${money(saving, currency)} в месяц дешевле, чем HPA: ${money(cost(best), currency)} против ${money(cost(hpa), currency)}`;
  } else if (candidates.length > 1) {
    headline = `Дешевле всех ${best.title}: ${money(cost(best), currency)} в месяц`;
  } else {
    headline = `${best.title} обходится в ${money(cost(best), currency)} в месяц`;
  }

  const shortage =
    best.shortage_intervals_pct === 0
      ? "Мощности хватало на всём тесте."
      : best.shortage_intervals_pct <= SHORTAGE_OK_PCT
        ? `Мощности не хватало в ${percent(best.shortage_intervals_pct, 2)} интервалов — в пределах допустимого 1 %.`
        : `Но мощности не хватало в ${percent(best.shortage_intervals_pct)} интервалов — это больше допустимого 1 %.`;

  return (
    <header className="verdict">
      <h2>{headline}</h2>
      <p>
        Это на {percent(Math.max(overIdeal, 0))} дороже идеала, который знает нагрузку наперёд (
        {money(cost(oracle), currency)}). {shortage}
        {reliable.length === 0 && " Ни одна модель не уложилась в допустимую нехватку."}
      </p>
    </header>
  );
}

function Segmented<T extends string>(props: {
  label: string;
  value: T;
  onChange: (value: T) => void;
  options: [T, string][];
}) {
  return (
    <div className="segmented" role="group" aria-label={props.label}>
      {props.options.map(([value, text]) => (
        <button
          key={value}
          type="button"
          aria-pressed={props.value === value}
          onClick={() => props.onChange(value)}
        >
          {text}
        </button>
      ))}
    </div>
  );
}
