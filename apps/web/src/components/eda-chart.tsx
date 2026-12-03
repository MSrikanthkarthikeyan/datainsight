"use client";

import { useEffect, useRef } from "react";
import type { Data, Layout } from "plotly.js-dist-min";

export type EDAChartData = {
  chart_id: string;
  field: string;
  title: string;
  chart_type: "bar";
  labels: string[];
  values: number[];
};

export function EDAChart({ chart }: { chart: EDAChartData }) {
  const host = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let disposed = false;
    const element = host.current;
    if (!element) return;

    void import("plotly.js-dist-min").then((plotly) => {
      if (disposed || !host.current) return;
      const data: Data[] = [{
        type: "bar",
        x: chart.labels,
        y: chart.values,
        marker: { color: "#5e9d7c", cornerradius: 4 },
        hovertemplate: "%{x}<br>%{y:,} records<extra></extra>",
      }];
      const layout: Partial<Layout> = {
        autosize: true,
        height: 245,
        margin: { l: 42, r: 15, t: 10, b: 56 },
        paper_bgcolor: "rgba(0,0,0,0)",
        plot_bgcolor: "rgba(0,0,0,0)",
        bargap: 0.18,
        showlegend: false,
        font: { family: "Arial, sans-serif", size: 10, color: "#819087" },
        xaxis: { automargin: true, tickangle: chart.labels.length > 6 ? -35 : 0, showgrid: false, linecolor: "#edf1ee", tickfont: { size: 9 } },
        yaxis: { rangemode: "tozero", gridcolor: "#eef2ef", zeroline: false, tickfont: { size: 9 }, title: { text: "Records", font: { size: 9 } } },
      };
      void plotly.react(element, data, layout, { responsive: true, displaylogo: false, displayModeBar: "hover" });
    });

    return () => {
      disposed = true;
      void import("plotly.js-dist-min").then(({ purge }) => purge(element));
    };
  }, [chart]);

  return <div className="plotly-host" ref={host} role="img" aria-label={`${chart.title} interactive bar chart`} />;
}
