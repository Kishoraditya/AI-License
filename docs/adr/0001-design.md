# 1. Design decisions

Date: 2026-12-27. Status: accepted.

| Decision | Reason | Cost |
| --- | --- | --- |
| Allow training once recorded | The goal is to know about AI access, not to stop it | No leverage over training beyond the record |
| GitHub Issues as the form | No server to run, and each filer has a verified account | Filing this way is public |
| Hash chain with Sigstore checkpoints, not a blockchain | Anyone can check it, it costs nothing, and personal data stays deletable | Relies on GitHub and Sigstore |
| Salted fingerprint in the log, details in the receipt | The log can be permanent while personal data is not | Proving a record needs the receipt |
| Every run handles all waiting issues | GitHub can cancel queued runs, and a missed record would harm the filer | A few more API calls |
| No AI in the workflow | Form text is written by strangers and could carry instructions | Unusual records need a person |
| Tools under Apache-2.0 | Others can check and run them without conditions | Competitors can too |

Left for later: a private web form and API, content that opens only with a receipt, one record shared across owners, and paid training licenses.
