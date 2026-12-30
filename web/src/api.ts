export type Table = { name: string; columns: string[]; links: string[] };
export type Cell = string | number | boolean | null;
export type Result = { columns: string[]; rows: Cell[][]; truncated: boolean; message: string };

export type Step =
  | { kind: "sql"; sql: string; tables: string[] }
  | ({ kind: "result" } & Result)
  | { kind: "retry"; message: string }
  | { kind: "clarify"; message: string }
  | { kind: "refuse"; message: string }
  | { kind: "failed"; message: string };

export async function getSchema(): Promise<Table[]> {
  const response = await fetch("/api/schema");
  if (!response.ok) throw new Error();
  return response.json();
}

/** Calls onStep for every step the server reports, in order. */
export async function ask(question: string, onStep: (step: Step) => void, signal: AbortSignal) {
  const response = await fetch("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
    signal,
  });
  if (!response.ok || !response.body) {
    const detail = (await response.json().catch(() => null))?.detail;
    throw new Error(typeof detail === "string" ? detail : "The server isn't responding. Try again soon.");
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let waiting = "";
  let finished = false;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    const events = (waiting + value).split("\n\n");
    waiting = events.pop() ?? "";
    for (const event of events) {
      const [first = "", second = ""] = event.split("\n");
      const step = { kind: first.slice(7), ...JSON.parse(second.slice(6)) } as Step;
      finished = step.kind !== "sql" && step.kind !== "retry";
      onStep(step);
    }
  }
  if (!finished) throw new Error("The connection dropped before the answer arrived. Ask again.");
}
