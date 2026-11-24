import { SHORTAGE_OK_PCT, colorOf, costOf, money, number, percent, signedPercent } from "../format";
import type { Billing, ModelResult, Period } from "../types";

interface Props {
  results: ModelResult[];
  billing: Billing;
  period: Period;
  currency: string;
}

export function MetricsTable({ results, billing, period, currency }: Props) {
  const oracle = results.find((r) => r.is_reference);
  const ideal = oracle ? costOf(oracle, billing, period) : 0;
  // Переплата считается по затратам при выбранном способе оплаты — как в полосах выше
  const overpay = (r: ModelResult) => (ideal > 0 ? (costOf(r, billing, period) / ideal - 1) * 100 : 0);
  return (
    <div className="table-wrap">
      <table className="metrics">
        <thead>
          <tr>
            <th scope="col">Модель</th>
            <th scope="col">Затраты</th>
            <th scope="col" title="Насколько затраты больше, чем у оракула">Переплата к оракулу</th>
            <th scope="col" title="Сумма: поды × часы работы">Под-часы</th>
            <th scope="col">Узло-часы</th>
            <th scope="col">Подов в среднем / максимум</th>
            <th scope="col" title="Сколько раз менялось число подов">Изменений</th>
            <th scope="col" title="Доля интервалов, когда подов было меньше, чем требовала нагрузка">
              Нехватка мощности
            </th>
          </tr>
        </thead>
        <tbody>
          {results.map((r) => (
            <tr key={r.model}>
              <th scope="row">
                <span className="swatch" style={{ background: colorOf(r.model) }} />
                {r.title}
              </th>
              <td>{money(costOf(r, billing, period), currency)}</td>
              <td>{r.is_reference ? "—" : signedPercent(overpay(r))}</td>
              <td>{number(r.pod_hours, 1)}</td>
              <td>{number(r.node_hours, 1)}</td>
              <td>
                {number(r.mean_pods, 1)} / {r.max_pods}
              </td>
              <td>{number(r.scaling_events)}</td>
              <td>
                <Shortage value={r.shortage_intervals_pct} unserved={r.unserved_load_pct} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Shortage({ value, unserved }: { value: number; unserved: number }) {
  if (value === 0) return <span className="status status-ok">✓ не было</span>;
  const ok = value <= SHORTAGE_OK_PCT;
  return (
    <span
      className={`status ${ok ? "status-ok" : "status-warn"}`}
      title={`Не поместилось ${percent(unserved, 2)} всей нагрузки`}
    >
      {ok ? "✓" : "▲"} {percent(value, 2)} интервалов
    </span>
  );
}
