# Contributing

Issues and pull requests are welcome.

## Run the checks

```bash
bash scripts/check.sh
```

This is what CI runs: `bash -n` and `shellcheck` (warning severity) on every shell script,
`py_compile`, the unit tests and the relay's `test` subcommand. It needs `python3` (3.12) and
`shellcheck`. Run it before you open a pull request.

If you change a script that the threat model quotes, update the `file:line` references in
`docs/threat-model.md`. `tests/test_hardening_claims.py` fails when they drift.

Before a release, also run `claude plugin validate . --strict` on the plugin manifest in
`.claude-plugin/`. CI does not run it.

## Rules for scripts

- **Idempotent.** Running a script twice must give the same result as running it once.
- **Never lock the user out.** Do not close or restrict SSH, change the firewall or remove a
  login path before a working replacement is verified. Keep the rescue path documented.
- Do not stop, restart or edit services you did not create.
- No secrets, personal names, real IPs or account ids in the repository. Use documentation
  ranges such as `203.0.113.10`.
- Say what is not tested. Do not claim a result you did not see.

## Report a provider change

Provider pages and prices change. If an order guide in `references/` or a figure in
`references/providers.md` is out of date, open an issue with:

- the date you checked,
- the URL of the page,
- what the repository says and what the page says now (a short quote or a screenshot).

## Style

Plain, short sentences, active voice, English, no marketing wording, no emojis.
