# Optional Algora legacy import

Algora's public bounty board is closed (the company pivoted in 2026), so live
Algora fetching is intentionally skipped. If you kept a local export of old
Algora bounties, drop `.json` or `.csv` files in this folder and enable
`algora_legacy = true` under `[paid_oss]` in `config.toml`.

- All files here except this README are gitignored (`data/algora/*`).
- Imported records are labelled **Algora legacy import** with a legacy caveat
  and are never presented as freshly live.
- Recognised JSON shapes: a list of records, or an object with `items`,
  `bounties`, `data`, `results` or `projects`. CSV: one record per row.
- Common fields (case-insensitive, a few aliases accepted): `title`, `org` /
  `organization`, `url` / `link`, `reward` / `amount` / `bounty`, `currency`,
  `status`, `createdAt`, `updatedAt`, `labels`, `skills`, `description`.
- Only open/unclaimed records with a positive reward are imported; expired,
  closed, assigned, spam-like or obviously unfunded records are skipped.

Nothing in this folder is sent anywhere; the agent only reads it on refresh.
