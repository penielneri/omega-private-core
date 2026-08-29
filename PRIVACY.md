# Privacy Policy

This repository must not contain personal user data.

## Prohibited

- raw conversations, private prompts, email, Telegram messages, or session history;
- personal names when sensitive, email addresses, phone numbers, addresses, or government identifiers;
- user memories, episodic memory, preferences, private knowledge, embeddings, or memory databases;
- live runtime databases, logs, caches, uploads, debug dumps, or operational artifacts;
- private URLs, cookies, account identifiers, or credentials.

## Allowed

Generic architecture, source code, schemas, configuration templates, synthetic fixtures, tests, documentation, and sanitized integration contracts.

## Gate

Staging is built by explicit allowlist/classification. `scripts/pii_scan.py` and `scripts/private_memory_scan.py` must pass before a commit can be pushed. Findings are reported by location and class only; matched values are never written to receipts.
