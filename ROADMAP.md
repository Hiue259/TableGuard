# Roadmap

Version 0.1.0 is an early, tested release, not a claim of third-party adoption.

## Starter contributions

- **Contract JSON Schema**: add a draft 2020-12 JSON Schema for version 1, plus fixtures covering valid/invalid options. The engine still performs cross-field validation. Acceptance: document editor setup and demonstrate both valid and rejected inputs.
- **Metadata-only report viewer**: a standalone local HTML file consuming exported JSON reports without rendering untrusted strings as HTML or network requests. Acceptance: handle passed/failed/error/incomplete reports and sample-limit zero, with accessible labels.
- **CI quality-gate integration**: a small reusable example showing one fictional data export check in an existing job pipeline, explicitly preserving the exit code and not uploading diagnostics to public artifacts. Acceptance: clean and corrupted examples with expected exit statuses.

Priorities are compatibility, privacy-minimized reports, repeatable benchmarks, and real feedback before adding complex features. No commitments to timelines or production support SLAs.
