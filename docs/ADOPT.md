# Use the license on your project

Only the copyright owner can do this. Anyone who received an earlier version under MIT or another license keeps those rights, and other contributors must agree for their parts.

## Run your own log

1. Fork or copy this repository. Turn on Issues, and set Pages to publish from GitHub Actions.
2. Replace `Kishoraditya/AI-License` and the page address throughout. `git grep -il kishoraditya` lists the files.
3. Empty `log/entries.jsonl`, and delete everything in `checkpoints/`.
4. Add your projects to `projects.json` and to the project list in `.github/ISSUE_TEMPLATE/access-record.yml`. The tests check that they match.
5. Create the labels `access-record`, `recorded`, `needs-fix` and `needs-review`.

An address on a domain you own is safer than a GitHub one, because copies of your license will outlast any host.

## Add the license to a project

```sh
python3 tools/ailog.py adopt --owner "Your legal name" --contact "CONTACT ADDRESS" \
  --record-address "RECORD ADDRESS" --public-log "LOG ADDRESS" \
  --out ../your-project/LICENSE
```

Then, in that project:

- Add [`adopt/AGENTS.md`](../adopt/AGENTS.md), which coding agents often read first.
- Say in the README: *Source-available under the Human Use License 1.0. AI use, including training, needs a free access record.*
- Mark source files with `SPDX-License-Identifier: LicenseRef-Human-Use-1.0`.
- For npm, set `"license": "SEE LICENSE IN LICENSE"`.
- On a website, use [`adopt/robots.txt`](../adopt/robots.txt) and send the headers shown inside it.
