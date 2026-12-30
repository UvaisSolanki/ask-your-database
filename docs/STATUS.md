# Status

- [x] 1: sample database, read-only role, and tests that attack it
- [x] 2: SQL checker, timeout, row and memory limits
- [x] 3: question to SQL with a real model
- [x] 4: evaluation with 56 questions, 18 of them held out
- [x] 5: accuracy gate in CI, from recorded answers. A live run can be started by hand (not tried:
      needs the repository online and an `AI_API_KEY` secret)
- [x] 6: retry and prompt examples measured and kept. Table selection measured and dropped.
- [x] 7: web page
- [x] Failover to paid backups through LLM Relay, with each backup scored on its own
- [ ] 8: public demo. The production setup was tested locally over HTTPS. Not deployed: needs a
      server and a domain name.

## Next
1. Have a person check every question in `evals/questions.toml`. The questions and reference SQL were
   drafted by an AI, and each reference query runs, but no one else has reviewed them yet.
2. Choose where to host the demo, then follow "Put it online" in the README.
