# Later

- Remember answers to repeated questions, so popular ones don't use up the daily cap.
- Follow-up questions ("and for 2023?"). Each question stands alone for now, apart from replies to a
  clarifying question.
- Ask the model the same hard question several times and prefer the answer most attempts agree on.
  Costs several calls per question.
- Bring your own database. Needs a way to pick the hidden columns, and table selection for big schemas.
- Show which model answered, now that a relay can switch between them.
- Rate limits in Redis, to run several copies of the app.

## Known limitations

- A query can be valid, safe and still wrong. That is why the SQL is always shown.
- `WITH RECURSIVE` is refused, so "everyone below this manager" at any depth can't be answered.
- Extra columns don't count as wrong in the evaluation, so a one-number answer beside an unrelated
  column would pass.
