import { type FormEvent, useEffect, useRef, useState } from "react";
import { ask, getSchema, type Result, type Step, type Table } from "./api";
import { Chart, pickShape, show } from "./Chart";
import { TableMap } from "./TableMap";

const IDEAS = [
  "Which 5 genres have sold the most tracks?",
  "Show total revenue for each year",
  "Which artist has the most albums?",
  "Show me the best ones",
  "Delete all invoices from 2021",
];

export function App() {
  const [schema, setSchema] = useState<Table[]>([]);
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState("");
  const [steps, setSteps] = useState<Step[]>([]);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const current = useRef<AbortController>(null);

  useEffect(() => {
    getSchema()
      .then(setSchema)
      .catch(() => setProblem("The database isn't available. Reload the page in a moment."));
  }, []);

  async function run(text: string) {
    current.current?.abort();
    const mine = new AbortController();
    current.current = mine;
    setAsked(text);
    setSteps([]);
    setProblem("");
    setBusy(true);
    try {
      await ask(text, (step) => !mine.signal.aborted && setSteps((s) => [...s, step]), mine.signal);
    } catch (e) {
      if (mine.signal.aborted) return;
      setProblem(e instanceof TypeError ? "Can't reach the server. Try again soon." : (e as Error).message);
    }
    if (!mine.signal.aborted) setBusy(false);
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    if (question.trim().length >= 3) run(question.trim());
  }

  const query = steps.findLast((s) => s.kind === "sql");
  const retry = steps.find((s) => s.kind === "retry");
  const last = steps.at(-1);
  const failure = problem || (last?.kind === "failed" ? last.message : "");

  return (
    <div className="page">
      <aside>
        <h1>Ask Your Database</h1>
        <p>
          A record shop's sales, in eleven tables. Ask a question and watch which tables the answer comes
          from.
        </p>
        <TableMap schema={schema} lit={query?.tables ?? []} />
      </aside>

      <main>
        <form onSubmit={submit}>
          <label htmlFor="question">What do you want to know?</label>
          <div className="ask">
            <input
              id="question"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              maxLength={500}
              autoComplete="off"
              placeholder="Which country buys the most jazz?"
            />
            <button disabled={busy || question.trim().length < 3}>Ask</button>
          </div>
        </form>
        <ul className="ideas" aria-label="Questions to try">
          {IDEAS.map((idea) => (
            <li key={idea}>
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  setQuestion(idea);
                  run(idea);
                }}
              >
                {idea}
              </button>
            </li>
          ))}
        </ul>

        <div className="answer" aria-live="polite" aria-busy={busy}>
          {asked && <h2>{asked}</h2>}
          {busy && <p className="working">{query ? "Running the query" : "Writing the query"}</p>}
          {last?.kind === "result" && <Answer result={last} />}
          {last?.kind === "clarify" && (
            <Clarify
              key={asked}
              message={last.message}
              onReply={(reply) => run(`${asked}\nTo be clear: ${reply}`.slice(0, 500))}
            />
          )}
          {last?.kind === "refuse" && (
            <p className="note">
              <strong>That can't be answered here.</strong> {last.message}
            </p>
          )}
          {failure && (
            <p className="note" role="alert">
              <strong>No answer this time.</strong> {failure}
            </p>
          )}
          {query && (
            <section className="sql">
              <h3>The SQL that ran</h3>
              {retry && <p>The first attempt failed, so this is the second. The error was: {retry.message}</p>}
              <pre>{query.sql}</pre>
            </section>
          )}
        </div>
      </main>
    </div>
  );
}

function Answer({ result }: { result: Result }) {
  const { columns, rows, truncated, message } = result;
  const shape = pickShape(result);
  const single = rows.length === 1 && columns.length === 1;
  return (
    <section>
      <p>{message}</p>
      {single && <p className="figure">{show(rows[0]![0]!, columns[0])}</p>}
      {shape && <Chart result={result} shape={shape} />}
      {rows.length === 0 && <p className="note">The query ran, but nothing matches.</p>}
      {rows.length > 0 && !single && (
        <div className="scroll" tabIndex={0} role="region" aria-label="Result table">
          <table>
            <thead>
              <tr>
                {columns.map((c, i) => (
                  <th key={i}>{c.replaceAll("_", " ")}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, i) => (
                <tr key={i}>
                  {row.map((v, j) => (
                    <td key={j} className={typeof v === "number" ? "number" : undefined}>
                      {show(v, columns[j])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {truncated && <p>Only the first {rows.length} rows are shown.</p>}
    </section>
  );
}

function Clarify({ message, onReply }: { message: string; onReply: (reply: string) => void }) {
  const [reply, setReply] = useState("");
  return (
    <form
      className="note"
      onSubmit={(e) => {
        e.preventDefault();
        if (reply.trim()) onReply(reply.trim());
      }}
    >
      <label htmlFor="reply">{message}</label>
      <div className="ask">
        <input id="reply" value={reply} onChange={(e) => setReply(e.target.value)} maxLength={200} />
        <button disabled={!reply.trim()}>Reply</button>
      </div>
    </form>
  );
}
