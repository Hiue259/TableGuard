# Contributing

TableGuard aims to make CSV contracts easy to re-run and quality diagnostics safe by default.

1. Reproduce a specific issue using a small fictional CSV and JSON contract.
2. Fork and branch from the default branch.
3. Add a failing test and implement the smallest clear change.
4. Run `python -m unittest discover -s tests -v` and both example CLI commands.
5. Open a pull request describing the behavior, test evidence and any AI assistance.

Do not publish actual customer rows, private column names, tokens, source filenames, or confidential reports. Tests should use synthetic inputs only. Keep runtime dependencies optional or absent; changes to diagnostic schemas require an explicit compatibility explanation. Useful starter ideas: a contract JSON Schema, portable report viewer using metadata only, and a documented composite-key ETL integration. No prerequisite to participate beyond following repository guidelines.

Please be respectful and focus feedback on behavior and evidence.
