import type { Table } from "./api";

// Placed by hand so that tables which join sit next to each other. [x, y] of each label's centre.
const PLACES: Record<string, [number, number]> = {
  employee: [90, 50],
  customer: [90, 140],
  invoice: [90, 230],
  invoice_line: [90, 320],
  track: [250, 320],
  album: [250, 230],
  artist: [250, 140],
  genre: [400, 230],
  media_type: [400, 320],
  playlist_track: [250, 410],
  playlist: [400, 410],
};
const WIDTH = 126;
const HEIGHT = 40;

export function TableMap({ schema, lit }: { schema: Table[]; lit: string[] }) {
  const on = new Set(lit);
  const placed = schema.filter((t) => PLACES[t.name]);
  return (
    <svg
      className="map"
      viewBox="0 0 490 450"
      role="img"
      aria-label={lit.length ? `Tables used: ${lit.join(", ")}` : "The shop's tables and how they link"}
    >
      {placed.flatMap((table) =>
        table.links
          .filter((other) => other !== table.name && PLACES[other])
          .map((other) => {
            const [x1, y1] = PLACES[table.name]!;
            const [x2, y2] = PLACES[other]!;
            const used = on.has(table.name) && on.has(other);
            return (
              <line key={table.name + other} className={used ? "link lit" : "link"} {...{ x1, y1, x2, y2 }} />
            );
          }),
      )}
      {placed.map((table) => {
        const [x, y] = PLACES[table.name]!;
        const place = lit.indexOf(table.name);
        return (
          <g
            key={table.name}
            className={place >= 0 ? "table lit" : "table"}
            style={{ transitionDelay: `${Math.max(place, 0) * 140}ms` }}
          >
            <title>{table.columns.join(", ")}</title>
            <rect x={x - WIDTH / 2} y={y - HEIGHT / 2} width={WIDTH} height={HEIGHT} rx={3} />
            <text x={x} y={y + 5}>
              {table.name.replace("_", " ")}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
