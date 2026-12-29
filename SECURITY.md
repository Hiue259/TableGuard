# Security and data handling

Supported release line: 0.1.x (early project, no guaranteed support SLA). The CLI validates local files; it does not transmit data. Output contains counts and locations and is **not** a guarantee of anonymization. Exception diagnostics avoid echoing raw CSV and contract contents. File limits, row limits and key storage budget mitigate ordinary mistakes, not adversarial service-level resource exhaustion.

Do not execute unfamiliar code in a repository without reviewing it. Do not upload confidential CSVs, contracts, reports, or real-world credentials to public GitHub issues. For a suspected vulnerability, use GitHub private vulnerability reporting if enabled. Otherwise share only a minimal non-sensitive description in an issue asking the maintainer for a private channel; never post an exploit carrying real data or secrets.

No clinical, financial, legal, compliance, or regulated data-handling certification is asserted.
