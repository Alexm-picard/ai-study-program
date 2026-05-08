# Security suppression register

This file is the central audit trail for every `# nosec` / `# nosemgrep`
suppression in the codebase. Each entry justifies the exception, dates
the review, and names the re-evaluation trigger.

**Hard rule:** Every new `# nosec` or `# nosemgrep` line in the codebase
must add an entry here. CI doesn't enforce this yet (TODO: add a
pre-commit hook), but reviewers reject PRs that ship a new suppression
without a corresponding row.

---

## Logger credential-leak suppressions

| Site | Reason | Reviewed | Trigger to re-evaluate |
|---|---|---|---|
| `api/middleware.py:239` | JWT validation exception logged at DEBUG. The exception's `str()` from `jwt.PyJWTError` is the error class name + literal message; never the bearer value. | 2026-04-24 | If `pyjwt` ever changes its exception messages to include the token. |
| `api/auth.py:93` | JWKS signing-key lookup failure logged at DEBUG. Same `PyJWTError.__str__` analysis as `api/middleware.py:239`; only the error class + literal message is included, never the bearer. | 2026-05-08 | If `pyjwt` ever changes its exception messages to include the token. |
| `api/google_drive/oauth.py:117` | OAuth code-exchange failure logged at ERROR. The google-auth library's exceptions don't include the code or token; only network/status text. | 2026-04-24 | google-auth library upgrade — re-verify exception messages don't echo the code. |
| `api/google_drive/files.py:57` | Token-revocation failure logged at WARNING. Only the httpx error message is included; the token is in the request body, never in the exception text. | 2026-04-24 | httpx upgrade or migration to a different HTTP client. |
| `services/email_service.py:30` | "Resend not configured" warning. Names the env var but never includes its value. | 2026-04-24 | If the message ever templates an env var value. |
| `services/email_service.py:71` | Same pattern — Resend send failure. | 2026-04-24 | Same. |
| `services/email_service.py:138` | Same pattern — Resend templating failure. | 2026-04-24 | Same. |
| `services/email_service.py:180` | Same pattern — Resend send confirmation. | 2026-04-24 | Same. |

All seven of the above ride on the same Semgrep rule
(`python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure`).
The rule pattern-matches *any* `logger.*(... %s, exc)` shape inside an
`except` block, even when the exception text is bounded. We've audited
each site to confirm the exception's `__str__()` doesn't echo the
sensitive value.

## Parameterised SQL suppressions

| Site | Reason | Reviewed | Trigger to re-evaluate |
|---|---|---|---|
| `services/vector_search.py:282` (`# nosec B608`) | f-string SQL inside `vector_search_multi`. The interpolated portions are (a) an integer-index-only string built from `range(len(query_embeddings))` — no user input — and (b) one of two literal strings chosen by a bool. Every value is passed as a bound parameter (`:user_id`, `:query_embedding_0`, ...). See the multi-line safety comment above the suppression. | 2026-04-24 | When the f-string interpolates anything other than a `range(...)` index or a literal-pair selection — that's a refactor that needs a fresh review. |
| `services/vector_search.py:294` (`# nosemgrep avoid-sqlalchemy-text`) | `db.execute(text(sql), params)` — the `text()` use is required because pgvector's `<=>` operator isn't expressible via SQLAlchemy's ORM helpers, and the SQL itself is parameterised. | 2026-04-24 | If SQLAlchemy ships first-class pgvector support OR if we move the query to a stored procedure. |

---

## How to remove a suppression

1. Address the root cause (replace the `text()` query with ORM, narrow
   the exception type, etc.).
2. Remove the `# nosec` / `# nosemgrep` comment from the source line.
3. Delete the row from this file in the same commit.
4. Run `make lint` locally to confirm bandit/Semgrep don't re-flag it.

## How to add a suppression

1. Confirm the rule's positive — write a 1–2 sentence reason in code
   immediately above the suppression line.
2. Add a row to this file with:
   * full file path and line number,
   * the precise reason (matching the in-code comment),
   * today's date,
   * the condition that should make a future engineer reconsider
     (a library upgrade, a feature change, a finding from review).
3. Reviewers can grep this file by rule ID to confirm the new entry
   matches the rule being suppressed.
