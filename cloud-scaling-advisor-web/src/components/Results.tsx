import { useState } from "react";
import { day, money, number } from "../format";
import type { Billing, Evaluation, Period } from "../types";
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
      <p className="results-lead muted">
        Расчёты ниже: затраты по моделям, нагрузка и мощность, таблица показателей.
      </p>

      <section className="block">
        <div className="block-head">
          <div>
            <h3>Затраты на сервис {periodLabel}</h3>
            <p className="muted">
              Серая часть — стоимость оракула, цветная — переплата сверх неё.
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
            ? `Оплата за поды: под (${number(economics.pod_cpu, 2)} vCPU, ${number(economics.pod_ram_gb, 1)} ГБ) стоит ${money(economics.pod_price_per_hour, economics.currency, 2)} в час. Платим за каждый час работы каждого пода. Так тарифицируются GKE Autopilot и AWS Fargate.`
            : `Оплата за узлы: узел (${number(economics.node_cpu)} vCPU, ${number(economics.node_ram_gb)} ГБ) стоит ${money(economics.node_price_per_hour, economics.currency, 2)} в час и вмещает подов: ${economics.pods_per_node}.${economics.node_scale_down_delay_minutes > 0 ? ` Пустой узел удаляется через ${number(economics.node_scale_down_delay_minutes)} мин.` : ""} Так тарифицируется арендованный Kubernetes.`}
          {period === "month" && " Месяц — затраты за тест в пересчёте на 30 суток."}
        </p>
      </section>

      <section className="block">
        <div className="block-head">
          <div>
            <h3>Нагрузка и мощность по моделям</h3>
            <p className="muted">
              Линии моделей — сколько запросов в секунду они могли обслужить. Полоса над
              нагрузкой — оплаченный запас, провал ниже — нехватка. По вертикали — запросов в
              секунду.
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
