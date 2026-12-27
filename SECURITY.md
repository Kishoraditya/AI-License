# Security

Report problems privately through this repository's **Security** tab, using **Report a vulnerability**. If that button is missing, open an issue that only asks for a private contact and gives no details. Reporters are credited if they wish.

## Threats considered

| Threat | Defence | What remains |
| --- | --- | --- |
| Commands or AI instructions hidden in a form | Fields are parsed as data, limited in length and characters, and never executed; no AI processes them | People reading an issue still see its raw text |
| Someone files in another company's name | Shown "as stated" until the owner checks the company's domain | A false name can appear until it is redacted |
| Spam | 10 records per account per day, then manual review | Many accounts can still file |
| The owner or an intruder rewrites the log | Hash chain, signed checkpoints in a public log, operators' receipts | Entries added since the last checkpoint rely on receipts and older copies |
| The owner drops a record | The operator's receipt or sent email shows it was filed | Needs the operator to notice |
| A workflow dependency is compromised | Actions pinned to full commit hashes, minimum permissions, standard-library Python | GitHub itself is trusted |
| Private records leak | They never enter this repository; the tool refuses a vault inside it | The owner must secure the vault |

## Recommended repository settings

- Two-factor sign-in with a hardware key or passkey.
- A ruleset on `main` that blocks force pushes and deletion. Don't require pull requests for everyone: the log workflow must be able to push.
- Private vulnerability reporting turned on.
