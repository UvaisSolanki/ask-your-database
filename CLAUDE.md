# Ask Your Database

Read `docs/STATUS.md` first.

Ask a question in plain English, and get the answer as a table or chart with the SQL visible.

## Working mode
- Build slice by slice and commit each one.
- Stop only for: anything that could cost money, missing credentials, or irreversible actions.

## Rules
- Treat every query written by a model as hostile. The database role is the real protection, and the
  SQL checker is the second layer.
- Smallest thing that works. Add a tool only when it is needed, and say why.
- Secrets live in environment variables, never in git or logs.
- Never change a prompt because of a `held_out` question. Keep a prompt change only if the `dev`
  score improves.
- New ideas go in `docs/LATER.md`, not in the code.
- Documented commands must work in Windows PowerShell.

## Docs
- `docs/STATUS.md`: done and next. Update every session.
- `docs/DECISIONS.md`: each choice, the alternative, and why.
