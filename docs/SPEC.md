# Log format, version 1

`log/entries.jsonl` holds one JSON object per line, oldest first. Values are strings or integers.

## Canonical form

Every hash covers the object encoded as UTF-8 JSON with keys sorted, no spaces between tokens, and non-ASCII characters written directly. Each line in the file is stored in this form. In Python:

```python
json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
```

## Entry types

| Type | Meaning |
| --- | --- |
| `record` | An access record |
| `redacted` | A record whose public details were later removed |
| `redaction` | Explains which record was redacted and why |
| `org-verified` | The owner confirmed the organisation named in a record |

Every entry has `v` (format version), `alg` (hash algorithm), `seq` (starting at 1), `prev` (the previous entry's `hash`, or 64 zeros for the first), `type`, `receipt` and `hash`. All but `redacted` have `date`.

`hash` is the SHA-256 of the canonical entry without `hash`.

A `record` also has `project`, `material`, `ai_system`, `provider`, `model`, `use`, `operator_type`, `organisation`, `verification`, `license`, `license_sha256` and `fingerprint`. `license_sha256` is the hash of the unfilled license template in `licenses/`, so it identifies the exact terms accepted. The first entry was filed under the earlier Human Use License draft, whose text stays in `licenses/` for that reason.

## Receipts and fingerprints

A receipt contains the full `record`, including who filed it, and a random 256-bit `salt`. The fingerprint is the SHA-256 of the canonical object `{"record": …, "salt": …}`. Only the fingerprint is logged. Once the record and salt are deleted, the fingerprint cannot practically be linked to a person.

## Redaction

Redacting replaces an entry's details with a `redacted` stub that keeps `seq`, `prev`, `receipt` and the original `hash`. The chain still holds, but the stub's own hash can no longer be recomputed. A verifier must therefore reject a stub that has no matching `redaction` entry. Git history still holds the old version until it is rewritten, which does not affect the chain.

## Checkpoints

A checkpoint in `checkpoints/` states the log's `size` and `head` hash at a time. The matching `.sigstore.json` file is its signature. To verify one, using [cosign](https://github.com/sigstore/cosign) 3 or later:

```sh
cosign verify-blob --bundle checkpoints/NNNNNNNN.sigstore.json \
  --certificate-identity https://github.com/Kishoraditya/AI-License/.github/workflows/checkpoint.yml@refs/heads/main \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  checkpoints/NNNNNNNN.json
```

What this proves: this repository's workflow signed that log state, and the signature was publicly recorded at that time. What it doesn't prove: that no record was left out before signing, or that the statements in a record are true. That is why operators keep receipts.

## Submitting from an agent or script

Open an issue whose title starts with `[AI access]` and whose body holds one `json` code block with these fields. The agent needs the approval of the person directing it.

```json
{
  "project": "demo",
  "material": "All files",
  "ai_system": "Example Agent",
  "provider": "Example Co",
  "model": "",
  "use": "Coding assistance",
  "operator_type": "Individual",
  "organisation": "",
  "accepted": true
}
```

`use` holds one or more options, separated by commas, from the [form](../.github/ISSUE_TEMPLATE/access-record.yml). An account can file 10 records in 24 hours; more wait for a person to review them.

## Changing the format

New algorithms or fields get a new `v`. Entries already written are never re-encoded.
