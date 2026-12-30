import { useState } from "react";
import type { Cell, Result } from "./api";

type Shape = { kind: "bar" | "line"; label: number[]; value: number };

const MAX_BARS = 25;
const isTime = (name: string, v: Cell) =>
  /year|month|date|day|quarter|week/i.test(name) || /^\d{4}-\d\d-\d\d/.test(String(v));
const isId = (name: string) => /(^|_)id$/i.test(name);

/** A chart only when it says more than the table: labels plus one measure, for 2 rows or more. */
export function pickShape({ columns, rows, truncated }: Result): Shape | null {
  if (rows.length < 2 || truncated) return null;
  const all = columns.map((_, i) => i);
  const numeric = all.filter((i) => rows.every((r) => typeof r[i] === "number"));
  const time = all.filter((i) => rows.every((r) => r[i] !== null && isTime(columns[i]!, r[i]!)));
  const measures = numeric.filter((i) => !time.includes(i) && !isId(columns[i]!));
  const words = all.filter((i) => !numeric.includes(i) && !time.includes(i) && !isId(columns[i]!));
  // With several measures there is no knowing which one matters, so leave it to the table.
  if (measures.length !== 1) return null;
  const value = measures[0]!;
  if (time.length === 1 && !words.length && rows.length > 2) {
    const once = new Set(rows.map((r) => r[time[0]!])).size === rows.length;
    return once ? { kind: "line", label: time, value } : null;
  }
  const label = [...time, ...words];
  if (!label.length || label.length > 3 || rows.length > MAX_BARS) return null;
  return { kind: "bar", label, value };
}

export const show = (v: Cell, name = "") => {
  if (v === null) return "none";
  if (typeof v === "number")
    return isId(name) || /year/i.test(name) ? String(v) : v.toLocaleString("en", { maximumFractionDigits: 2 });
  return String(v).replace(/ 00:00:00$/, "");
};

export function Chart({ result, shape }: { result: Result; shape: Shape }) {
  const { columns, rows } = result;
  const label = (r: Cell[]) => shape.label.map((i) => show(r[i]!, columns[i])).join(" ");
  const value = (r: Cell[]) => r[shape.value] as number;
  const title = columns[shape.value]!.replaceAll("_", " ");
  return shape.kind === "bar" ? (
    <Bars title={title} items={rows.map((r) => [label(r), value(r)])} />
  ) : (
    <Line
      title={title}
      items={rows
        .toSorted((a, b) => (a[shape.label[0]!]! < b[shape.label[0]!]! ? -1 : 1))
        .map((r) => [label(r), value(r)])}
    />
  );
}

type Items = [string, number][];

function Bars({ title, items }: { title: string; items: Items }) {
  const low = Math.min(0, ...items.map(([, v]) => v));
  const high = Math.max(0, ...items.map(([, v]) => v));
  const percent = (n: number) => (100 * n) / (high - low || 1);
  return (
    <figure className="bars">
      <figcaption>{title}</figcaption>
      {items.map(([name, v], i) => (
        <div className="bar-row" key={i}>
          <span className="bar-name" title={name}>
            {name}
          </span>
          <span className="bar-track">
            <span
              className={v < 0 ? "bar negative" : "bar"}
              style={{ left: `${percent(Math.min(v, 0) - low)}%`, width: `${percent(Math.abs(v))}%` }}
            />
          </span>
          <span className="bar-value">{show(v)}</span>
        </div>
      ))}
    </figure>
  );
}

function niceStep(range: number) {
  const rough = range / 4;
  const size = 10 ** Math.floor(Math.log10(rough));
  return size * ([1, 2, 5, 10].find((m) => m * size >= rough) ?? 10);
}

function Line({ title, items }: { title: string; items: Items }) {
  const [at, setAt] = useState<number | null>(null);
  const [W, H, left, right, top, bottom] = [640, 260, 56, 60, 14, 30];
  const values = items.map(([, v]) => v);
  const step = niceStep(Math.max(...values, 0) - Math.min(...values, 0) || 1);
  const low = Math.floor(Math.min(...values, 0) / step) * step;
  const high = Math.ceil(Math.max(...values, 0) / step) * step || step;
  const x = (i: number) => left + (i * (W - left - right)) / (items.length - 1);
  const y = (v: number) => top + ((high - v) * (H - top - bottom)) / (high - low);
  const ticks = Array.from({ length: Math.round((high - low) / step) + 1 }, (_, i) => low + i * step);
  const every = Math.ceil(items.length / 7);
  const last = items.length - 1;
  const shown = at ?? last;
  const move = (by: number) => setAt((n) => Math.min(last, Math.max(0, (n ?? last) + by)));
  return (
    <figure>
      <figcaption>{title}</figcaption>
      <svg
        className="line"
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        tabIndex={0}
        aria-label={`${title}, from ${items[0]![0]} to ${items[last]![0]}. ${items[shown]![0]}: ${show(items[shown]![1])}`}
        onPointerMove={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          const px = ((e.clientX - box.left) * W) / box.width;
          setAt(Math.min(last, Math.max(0, Math.round(((px - left) * last) / (W - left - right)))));
        }}
        onPointerLeave={() => setAt(null)}
        onBlur={() => setAt(null)}
        onKeyDown={(e) => {
          if (e.key === "ArrowLeft") move(-1);
          if (e.key === "ArrowRight") move(1);
        }}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line className="grid" x1={left} x2={W - right} y1={y(t)} y2={y(t)} />
            <text className="tick" x={left - 8} y={y(t) + 4} textAnchor="end">
              {show(t)}
            </text>
          </g>
        ))}
        {items.map(([name], i) =>
          i % every === 0 ? (
            <text key={i} className="tick" x={x(i)} y={H - 8} textAnchor="middle">
              {name}
            </text>
          ) : null,
        )}
        {at !== null && <line className="cross" x1={x(at)} x2={x(at)} y1={top} y2={H - bottom} />}
        <polyline className="stroke" points={values.map((v, i) => `${x(i)},${y(v)}`).join(" ")} />
        <circle className="dot" cx={x(shown)} cy={y(values[shown]!)} r={5} />
        {at === null ? (
          <text className="value" x={x(last) + 10} y={y(values[last]!) + 4}>
            {show(values[last]!)}
          </text>
        ) : (
          <text className="value" x={Math.min(Math.max(x(at), 90), W - 90)} y={12} textAnchor="middle">
            {`${show(values[at]!)} in ${items[at]![0]}`}
          </text>
        )}
      </svg>
    </figure>
  );
}
