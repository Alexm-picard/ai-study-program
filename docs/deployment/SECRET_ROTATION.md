# Secret rotation runbook

StudyForesight encrypts OAuth tokens at rest with Fernet, keyed from
`SECRET_KEY` via HKDF-SHA256. Rotating `SECRET_KEY` without a rotation
plan **breaks every existing encrypted token** because the derived Fernet
key changes. This document is the playbook that lets you rotate safely.

This runbook also applies when `SECRET_KEY` is believed compromised: the
same mechanism works for emergency rotation, just on a faster timeline.

## Scope of the rotation

`SECRET_KEY` is used for two things:

1. **Fernet OAuth token encryption** — `oauth_tokens.access_token_encrypted`
   and `oauth_tokens.refresh_token_encrypted` columns. This is the thing
   that breaks if rotated naively.
2. **JWT signing for internal endpoints** — only matters for short-lived
   tokens. Rotation here just invalidates in-flight internal tokens; no
   data-at-rest is affected.

The mechanism below addresses (1); (2) heals on its own within one token
lifetime.

## Mechanism: `MultiFernet` with a previous-key list

`services/encryption.py` uses `MultiFernet([primary, *previous])`:

- `primary` is derived from `SECRET_KEY` and is used for **all new writes**.
- `previous` is a list of keys derived from `PREVIOUS_SECRET_KEYS` (comma-
  separated env var). These are used **for decrypt only**.

Decryption tries keys in order; the first that succeeds wins. This means
an operator can flip `SECRET_KEY` to a new value, move the old value into
`PREVIOUS_SECRET_KEYS`, redeploy, and the app keeps reading old rows while
writing new rows under the new key.

## Planned rotation — step by step

1. **Generate the new secret** (32+ bytes, base64 or hex). Keep it in the
   secrets manager; do not commit.

2. **Stage the rollout** on the backend platform (Render → Environment):

   ```
   SECRET_KEY              = <new value>
   PREVIOUS_SECRET_KEYS    = <old value>   # comma-separate if multiple
   ```

   Order matters: set `PREVIOUS_SECRET_KEYS` *in the same deploy* that
   updates `SECRET_KEY`. If you split it, existing rows become undecryptable
   between deploys.

3. **Deploy the new config.** New writes go through the new key; reads fall
   back to the old key transparently.

4. **Re-encrypt at rest** — optional but recommended. Run the helper to
   upgrade every row in `oauth_tokens` to the new primary:

   ```bash
   DIRECT_DATABASE_URL=... venv/bin/python -m scripts.rotate_oauth_tokens
   ```

   (The helper calls `encryption_service.rotate(ciphertext)` per row; see
   `services/encryption.py::EncryptionService.rotate`.)

5. **Clear `PREVIOUS_SECRET_KEYS`** once the background job is complete.
   Redeploy. The rotation is fully finished; the compromised key is no
   longer in use by any code path.

## Emergency rotation

Follow steps 1–3 immediately. Skip step 4 and instead **invalidate every
OAuth token** so users reconnect Google Drive on their next visit:

```sql
-- Force re-auth: next /integrations/google-drive/* call will 401 and
-- trigger the re-authorize flow.
DELETE FROM oauth_tokens;
```

Then clear `PREVIOUS_SECRET_KEYS` in the next deploy. The compromised key
is out of the system within one deploy cycle.

## What the test suite covers

- `tests/test_encryption.py` verifies that a token encrypted under the
  previous key still decrypts after `SECRET_KEY` is rotated and the old
  value is moved into `PREVIOUS_SECRET_KEYS`.
- `tests/test_encryption.py` verifies that `encrypt` always produces
  ciphertext decryptable by the *new* primary (never the old key).

## Anti-patterns

- ❌ **Flipping `SECRET_KEY` without setting `PREVIOUS_SECRET_KEYS`.** All
  tokens become unreadable; every user must re-auth immediately, with no
  graceful fallback.
- ❌ **Leaving `PREVIOUS_SECRET_KEYS` set forever.** Each previous key in
  the list increases the decrypt cost and the attack surface. Clear it
  after rotation completes.
- ❌ **Reusing a compromised key anywhere else** (JWTs, HMAC signing,
  cookie signing). Rotate *all* uses together.
