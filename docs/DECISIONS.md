# Decisions

| Choice | Alternative | Why |
|---|---|---|
| Chinook sample data | Pagila, AdventureWorks | One small file with an MIT-style licence that loads into plain Postgres. Pagila now needs an extra extension. AdventureWorks has 68 tables, more than a first version needs. |
| Permissions in the database are the real protection | Trust the SQL checker | A checker can have a bug or read a query differently from Postgres. Missing permissions can't be talked around. |
| Hide contact details with column permissions | Hide them in the app | The model can't leak a column the role can't read. The schema is read as the same role, so the model never sees that the column exists. |
| Limit each Postgres process to 100 MB | Ban text-joining functions | A short query can double a text until memory runs out, which crashed the database for everyone. Too many functions can do it to ban them one by one. |
| Parse the SQL and allow known things | Search for forbidden words | Words hide in comments, quotes and odd spacing, and also appear in harmless text. |
| Run the SQL rebuilt from the parsed tree | Run the original text | If the parser and Postgres disagree about a query, Postgres still only gets what was checked. |
| sqlglot | pglast, which uses Postgres's own parser | pglast is GPL. Rebuilding the SQL removes most of the risk of using a different parser. |
| Limit rows by reading through a cursor | Add LIMIT to the query | The query shown is exactly the query that ran. |
| Refuse `WITH RECURSIVE` | Allow it | Few questions need it, and it makes endless queries easy. |
| All tables in the prompt | Pick relevant tables first | Measured, and dropped: see below. |
| One retry, only when the check or the database gives an error | Retry until it works, or retry odd-looking results | The error message is new information. Without one, a retry is just another guess that costs a call. |
| Compare results, not SQL | Compare query text | Many different queries are right. |
| Extra columns count as correct | Demand exactly the same columns | Showing the number beside the name isn't a wrong answer. Extra or missing rows are still wrong. |
| Recordings are keyed by the whole request | Keyed by question | After a prompt change, CI must not pass on old answers. |
| Server-sent events | WebSockets | Data only flows one way, and it is plain HTTP. |
| Charts drawn with plain HTML and SVG | A chart library | Two chart types don't justify a dependency. |
| Daily cap in a SQLite file | In memory | A restart must not reset the cap. |
| Failover between providers happens in LLM Relay | Handle several providers here | The relay already does it, with a budget per app. This app only knows one address. |
| The default model is free. Paid backups are a setting | Paid backups on by default | Nobody should spend money by following the README. |
| Score one fixed model at a time | Score through the failover route | If the model can change halfway, the score describes none of them. |

## Measured changes

Scores on the 38 `dev` questions with `gpt-oss-20b`, December 2026. One question is 2.6 points, so
treat small differences as rough.

| Change | Score | Kept? |
|---|---|---|
| Tables and rules only | 33 (87%) | Starting point |
| + one retry with the error message | 35 (92%) | Yes |
| + four examples in the prompt | 35 (92%) | Yes |
| + both | 37 (97%) | Yes |
| Only relevant tables in the prompt | Not run | No |

Relevant tables were picked by matching words in the question to table and column names, then adding the
tables between them. That needs no model call to judge: it leaves out a table the reference SQL needs in
4 of 34 questions. "AC/DC", for example, doesn't say "artist". It would save about 230 tokens per
question. Worth trying again with a much larger schema. Rerun it with
`uv run python -m evals.table_selection`.

The comparison was corrected once during this work, before the held-out questions were run: "13 days" and
13 now count as the same answer to "how many days".
