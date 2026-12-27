# Privacy notice

The log exists to show which AI systems use a covered work, for what purpose, and who is responsible. It is run by [Kishoraditya Chaudhari](https://github.com/Kishoraditya).

## What is collected

| Route | Public | Private |
| --- | --- | --- |
| GitHub form | Your account, the whole issue, the receipt and the log entry | Nothing |
| Email, when offered | The log entry: AI system, purpose, date, project, organisation name | Your name, contact address and message |

Records are used to measure AI use, contact operators and enforce the license. They are not used for marketing or sold. GitHub and any email provider process them under their own terms.

## File privately

If the owner has switched on the email route, the [record page](https://kishoraditya.github.io/AI-License/) shows a **File privately by email** button. You get your receipt by reply. Email records are logged by hand, so the entry will not appear at once; your sent email is your dated copy.

## How long it is kept

Personal data in a record is deleted within 24 months of submission, unless a dispute or the law requires it for longer. For GitHub records this means deleting the issue. The log entry stays, without a way to link it to an individual.

## Your choices

Ask to see, correct or delete your data by commenting on your issue, or by the email shown on the record page. Deletion removes the issue or private file. If the log entry itself identifies you, for example through a business in your own name, it is redacted too. Copies made by others, such as clones and web archives, are outside our control.

## For the owner

- Switch on the email route: in the repository's **Settings → Secrets and variables → Actions → Variables**, add `CONTACT_EMAIL`, then run the **Publish record page** workflow. The address becomes public on the page.
- Keep the private vault encrypted, backed up and outside any public repository.
- Log an email record: `python3 tools/ailog.py add record.json --vault ~/ai-access-vault`, then commit `log/entries.jsonl` and send the operator the receipt.
- Redact: `python3 tools/ailog.py redact AR-… --reason "Erasure request"`, then commit.
- Each month, delete GitHub issues and vault files older than 24 months that aren't part of a dispute. Find issues with `gh issue list --state closed --label recorded --search "created:<YYYY-MM-DD"`.
