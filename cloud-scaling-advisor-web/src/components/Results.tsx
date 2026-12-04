import { useState } from "react";
import { day, money, number, percent, plural } from "../format";
import type { Billing, Evaluation, Period, RecommendationReason } from "../types";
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
      <Recommendation data={data} billing={billing} period={period} />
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

/** Главный результат работы системы: что выбрать и сколько это стоит. */
function Recommendation({
  data,
  billing,
  period,
}: {
  data: Evaluation;
  billing: Billing;
  period: Period;
}) {
  const rec = data.recommendation[billing];
  const { economics, dataset } = data;
  const currency = economics.currency;
  const cost = period === "month" ? rec.cost_month : rec.cost_period;
  const periodLabel = period === "month" ? "в месяц" : `за ${number(dataset.test_days, 1)} сут. теста`;

  return (
    <section className={`rec${rec.meets_sla ? "" : " rec-warn"}`}>
      <p className="rec-label">Рекомендация</p>
      <h2 className="rec-title">
        {rec.title}: {money(cost, currency)} {periodLabel}
      </h2>
      <p className="rec-facts">
        Переплата к идеалу {percent(rec.overpay_vs_oracle_pct)} · нехватка{" "}
        {percent(rec.shortage_intervals_pct, 2)} интервалов · {rec.scaling_events}{" "}
        {plural(rec.scaling_events, "изменение", "изменения", "изменений")} подов
      </p>

      <ul className="rec-reasons">
        {rec.reasons.map((reason) => (
          <li key={reason.code}>{reasonText(reason)}</li>
        ))}
      </ul>

      <p className="rec-plan">
        Ресурсы: на пике {rec.max_pods} {plural(rec.max_pods, "под", "пода", "подов")} — это{" "}
        {rec.nodes_needed} {plural(rec.nodes_needed, "узел", "узла", "узлов")} по{" "}
        {number(economics.node_cpu)} vCPU и {number(economics.node_ram_gb)} ГБ ({rec.pods_per_node}{" "}
        {plural(rec.pods_per_node, "под", "пода", "подов")} на узле). В среднем{" "}
        {number(rec.mean_pods, 1)} {plural(rec.mean_pods, "под", "пода", "подов")}.
      </p>

      {rec.alternative && (
        <p className="rec-alt">
          Альтернатива — {rec.alternative.title}: {rec.alternative.scaling_events}{" "}
          {plural(rec.alternative.scaling_events, "изменение", "изменения", "изменений")} подов
          против {rec.alternative.other_scaling_events}, но на{" "}
          {number(Math.abs(rec.alternative.diff_pct), 0)} %{" "}
          {rec.alternative.diff_pct >= 0 ? "дороже" : "дешевле"}.
        </p>
      )}

      {!rec.meets_sla && (
        <p className="rec-warn-text">
          Ни одна модель не уложилась в порог {number(data.recommendation.sla_max_shortage_pct, 1)} %
          — показан лучший компромисс, порог стоит ослабить.
        </p>
      )}
    </section>
  );
}

/** Текст причины по коду: backend отдаёт данные, формулировки живут здесь. */
function reasonText(reason: RecommendationReason): string {
  const value = reason.value ?? 0;
  const value2 = reason.value2 ?? 0;
  switch (reason.code) {
    case "cheaper_than_hpa":
      return `на ${number(value)} % дешевле HPA на этом же ряду`;
    case "pricier_than_hpa":
      return `на ${number(value)} % дороже HPA, но выигрывает по нехватке`;
    case "hpa_standard":
      return "стандартный автоскейлер Kubernetes: без прогноза и обучения";
    case "overpay":
      return `переплата к идеалу ${percent(value)}`;
    case "no_shortage":
      return "мощности хватало на всём тесте";
    case "shortage_within_sla":
      return `нехватка ${percent(value, 2)} интервалов, в пределах порога ${number(value2, 1)} %`;
    case "shortage_above_sla":
      return `нехватка ${percent(value, 2)} интервалов — больше порога ${number(value2, 1)} %`;
    case "scaling_events":
      return `${number(value)} ${plural(value, "изменение", "изменения", "изменений")} числа подов`;
    default:
      return reason.code;
  }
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
