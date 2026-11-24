import { colorOf, costOf, money, signedPercent } from "../format";
import type { Billing, ModelResult, Period } from "../types";

interface Props {
  results: ModelResult[];
  billing: Billing;
  period: Period;
  currency: string;
}

/** Полоса на модель: серая часть — стоимость оракула, цветная — переплата сверх него. */
export function CostBars({ results, billing, period, currency }: Props) {
  const oracle = results.find((r) => r.is_reference);
  const ideal = oracle ? costOf(oracle, billing, period) : 0;
  const max = Math.max(...results.map((r) => costOf(r, billing, period)), 1e-9);

  return (
    <div className="bars">
      {results.map((result) => {
        const cost = costOf(result, billing, period);
        const base = Math.min(cost, ideal);
        const over = Math.max(cost - ideal, 0);
        const overPct = ideal > 0 ? (cost / ideal - 1) * 100 : 0;
        return (
          <div className="bar-row" key={result.model}>
            <div className="bar-name">
              <span className="swatch" style={{ background: colorOf(result.model) }} />
              {result.title}
            </div>
            <div
              className="bar-track"
              title={`${result.title}: ${money(cost, currency)}, из них переплата ${money(over, currency)}`}
            >
              <span className="bar-base" style={{ width: `${(base / max) * 100}%` }} />
              {over > 0 && (
                <span
                  className="bar-over"
                  style={{ width: `${(over / max) * 100}%`, background: colorOf(result.model) }}
                />
              )}
            </div>
            <div className="bar-value">{money(cost, currency)}</div>
            <div className="bar-delta">
              {result.is_reference ? "оракул" : `${signedPercent(overPct)} к оракулу`}
            </div>
          </div>
        );
      })}
    </div>
  );
}
