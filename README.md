# AI-License

**Log the AI access, then use the work.** The AI Access License lets anyone use, change and sell a work, much like MIT. AI use, including training, is allowed too, but only after the person or company running the AI files a short public record.

- [File a record or see the log](https://kishoraditya.github.io/AI-License/)
- [Read the license](licenses/AI-Access-1.0.txt)
- [Use it on your project](docs/ADOPT.md)

> **Status: draft, version 1.0.** No lawyer has reviewed it and no court has tested it. It was drafted with AI help. Please [open an issue](https://github.com/Kishoraditya/AI-License/issues) to criticise it.

## What it cannot do

- **It cannot block AI.** It records people who declare themselves. Those who don't stay invisible to this log.
- **It is not open source.** It sets conditions on one kind of use, so it is "source-available".
- **It may not be enforceable everywhere.** Some laws allow AI training or data mining whatever a license says.
- **It does not override hosting terms.** Code on GitHub is also covered by the rights its owner gives GitHub.
- **It does not prove identity.** A record shows which account or address filed it. Organisation names are as stated until checked.

## How it works

1. The operator, or their AI with their approval, files a record: which project, which AI, what for, and who is responsible.
2. A script checks the fields and adds an entry to [`log/entries.jsonl`](log/entries.jsonl).
3. The operator gets a receipt that proves the record, even if this repository disappears.
4. Each entry contains the hash of the one before it. When the log has grown, a daily job signs its latest hash and publishes the signature in Sigstore's public log, which the owner of this repository does not control.

The entry leaves out the filer's name and contact details. The GitHub form itself is public. See [privacy](docs/PRIVACY.md).

## Check the log yourself

You need Python 3.9 or later and nothing else.

```sh
git clone https://github.com/Kishoraditya/AI-License && cd AI-License
python3 tools/ailog.py verify
python3 tools/ailog.py check-receipt my-receipt.json
```

Keep a copy of `log/entries.jsonl`. Later, `verify --previous your-copy.jsonl` shows whether anything in it was changed or removed. [SPEC.md](docs/SPEC.md) explains how to check the signatures.

## What is in here

| Path | Contents |
| --- | --- |
| `licenses/` | The license text, and an earlier draft that log entry 1 refers to |
| `log/`, `checkpoints/` | The public log and its signed checkpoints |
| `projects.json` | Projects covered by this log |
| `tools/`, `tests/` | The log tool, the issue processor and their tests |
| `site/` | The record page |
| `adopt/`, `examples/demo/` | Files to copy, and a small covered project |
| `docs/` | [Format](docs/SPEC.md), [privacy](docs/PRIVACY.md), [enforcement](docs/ENFORCEMENT.md), [adoption](docs/ADOPT.md), [decisions](docs/adr/0001-design.md) |

## Licensing of this repository

The tools, site and docs are under [Apache-2.0](LICENSE), so anyone can run their own log. The demo in `examples/demo/` is under the AI Access License. You may copy the license text unchanged for your own work; if you change its terms, give it another name.
