import { LineChart } from "echarts/charts";
import {
  DataZoomComponent,
  GridComponent,
  LegendComponent,
  TooltipComponent,
} from "echarts/components";
import * as echarts from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";
import { useEffect, useRef } from "react";
import { colorOf, dateTime, number } from "../format";
import type { Evaluation } from "../types";

echarts.use([LineChart, GridComponent, TooltipComponent, LegendComponent, DataZoomComponent, CanvasRenderer]);

const INK = "#0f1e33";
const MUTED = "#5b6778";
const GRID = "#e3e8ee";
const FONT = "'Golos Text Variable', system-ui, sans-serif";
const LOAD = "Нагрузка";

/** Нагрузка (заливка) и мощность каждой модели (ступеньки): поды × мощность пода. */
export function TimelineChart({ data }: { data: Evaluation }) {
  const element = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!element.current) return;
    const chart = echarts.init(element.current);
    const { timeline, service, results } = data;
    const times = timeline.timestamps.map((t) => new Date(t).getTime());
    const titles = Object.fromEntries(results.map((r) => [r.model, r.title]));
    const models = results.map((r) => r.model);
    const narrow = element.current.clientWidth < 560; // легенда переносится на вторую строку

    chart.setOption({
      textStyle: { fontFamily: FONT, color: MUTED },
      animationDuration: 400,
      grid: { left: 8, right: 16, top: narrow ? 64 : 40, bottom: 64, containLabel: true },
      legend: {
        top: 0,
        left: 0,
        itemWidth: 18,
        itemHeight: 3,
        itemGap: 16,
        icon: "rect",
        textStyle: { color: INK, fontSize: 13 },
      },
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "line", lineStyle: { color: MUTED, width: 1 } },
        backgroundColor: "#fff",
        borderColor: GRID,
        textStyle: { color: INK, fontSize: 13, fontFamily: FONT },
        formatter: (points: { dataIndex: number }[]) => {
          const i = points[0].dataIndex;
          const rows = models
            .map((m) => {
              const pods = timeline.replicas[m][i];
              const short = pods * service.pod_capacity_rps < timeline.rps[i];
              return `<tr><td><span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:${colorOf(m)};margin-right:6px"></span>${titles[m]}</td>
                <td style="text-align:right;padding-left:16px">подов: <b>${pods}</b>${short ? " ▲ не хватает" : ""}</td></tr>`;
            })
            .join("");
          return `<div style="margin-bottom:6px;color:${MUTED}">${dateTime(timeline.timestamps[i])}</div>
            <div style="margin-bottom:6px">Нагрузка <b>${number(timeline.rps[i])}</b> запр./с</div>
            <table>${rows}</table>`;
        },
      },
      xAxis: {
        type: "time",
        axisLine: { lineStyle: { color: GRID } },
        axisTick: { show: false },
        axisLabel: { color: MUTED, fontSize: 12, hideOverlap: true },
        splitLine: { show: false },
      },
      yAxis: {
        type: "value",
        axisLabel: { color: MUTED, fontSize: 12, formatter: (v: number) => number(v) },
        splitLine: { lineStyle: { color: GRID } },
      },
      dataZoom: [
        { type: "inside" },
        {
          type: "slider",
          height: 24,
          bottom: 8,
          borderColor: GRID,
          fillerColor: "rgba(15,30,51,0.08)",
          handleStyle: { color: "#fff", borderColor: MUTED },
          moveHandleSize: 0,
          showDetail: false,
          brushSelect: false,
          dataBackground: { lineStyle: { color: MUTED, opacity: 0.4 }, areaStyle: { color: MUTED, opacity: 0.12 } },
          selectedDataBackground: { lineStyle: { color: INK, opacity: 0.5 }, areaStyle: { color: INK, opacity: 0.15 } },
        },
      ],
      series: [
        {
          name: LOAD,
          type: "line",
          data: times.map((t, i) => [t, timeline.rps[i]]),
          showSymbol: false,
          lineStyle: { width: 1.5, color: INK },
          itemStyle: { color: INK },
          areaStyle: { color: INK, opacity: 0.1 },
          z: 1,
        },
        ...models.map((m) => ({
          name: titles[m],
          type: "line" as const,
          step: "end" as const,
          data: times.map((t, i) => [t, timeline.replicas[m][i] * service.pod_capacity_rps]),
          showSymbol: false,
          lineStyle: { width: m === "oracle" ? 1.5 : 2, color: colorOf(m) },
          itemStyle: { color: colorOf(m) },
          emphasis: { disabled: true },
          z: m === "oracle" ? 2 : 3,
        })),
      ],
    });

    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(element.current);
    return () => {
      observer.disconnect();
      chart.dispose();
    };
  }, [data]);

  return (
    <div
      ref={element}
      className="chart"
      role="img"
      aria-label="График нагрузки и мощности моделей по времени. Те же данные итогом — в таблице ниже."
    />
  );
}
