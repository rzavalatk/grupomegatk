# MEDITEK quotation archive — Odoo 18

Adds reversible archive/restore to `sale.order`. It hides archived quotations from normal searches without changing `state`, cancelling, confirming or deleting them. The existing Sales ACLs and record rules remain mandatory. A separate group with no implied groups/ACL grants permits only the new archive operation. The installation hook adds that role only to the exact existing Noely identity UID 63 / `nfuentes@meditekhn.com`, active, internal and authorized for company 9.

Only company 9 quotations in `draft` or `sent` with no linked invoices or stock pickings may be archived/restored. A mixed unauthorized selection is rejected before any record changes. Direct `active` writes receive the same checks as `action_archive`; archive cannot be combined with business edits. An archived quotation must be restored before editing, confirming or deleting. Row locks and a second validation prevent an order confirmed concurrently from being hidden. No sudo is used for a quotation write; a sudo archive is rejected. Native chatter tracks `active`, and read-only server-set fields retain the last archive user and UTC date. A retry of an already completed archive preserves those fields.

The field is added on the shared sales model, but attempts to archive companies other than MEDITEK or confirmed/cancelled orders are blocked. Administrators do not implicitly receive the archive role. Test this interaction with installed custom modules on staging before production. Do not uninstall casually: dropping the archive field loses the hidden/visible distinction.

## Local MCP integration still required

The existing server is Noely's local `odoo-readonly.mjs`, launched by `command` and `args` in her `.codex/config.toml`. Its source and the redacted MCP configuration must be inspected before editing. This change does **not** alter Odoo Sentinel or publish a new connector, and does not claim the local tool has been installed.

Add one fixed-purpose tool, for example `odoo_archive_meditek_quotations`, to that server and to its existing `enabled_tools` list, preserving `odoo_search`, `odoo_count`, `odoo_fields`, runtime paths and credential handling. Do not introduce arbitrary model, method, company or `write` parameters.

Required contract:

- Authenticate as Noely's own verified Odoo identity UID 63 / `nfuentes@meditekhn.com`; never reuse Luis's or Administration's credentials. Never put keys in this repository or in chat.
- Explicit input: 1–100 distinct positive quotation IDs; fixed company 9; exact native RPC method `sale.order.action_archive`; native context `allowed_company_ids: [9], active_test: false`.
- Read and display the exact quotations, dates, customer, state and totals before applying the requested archive. Require a deliberate approval of that selection. Re-read `write_date` before execution and reject changed selections. The server-side scope checks remain authoritative even if the local preview is stale.
- Call the method once on the entire validated ID set; never partially archive per-record loops. Do not expose create/unlink, cancellation, confirmation, reactivation or arbitrary writes through this tool.
- Verify afterward that every selected record is inactive and its commercial state is unchanged. Return IDs, names, archive timestamp and authenticated user, reporting any uncertainty accurately.
- MCP annotations: `readOnlyHint: false`, `destructiveHint: false`, `idempotentHint: true`, `openWorldHint: false`. Local tool enablement is separate from the Odoo group permission.

## Validation and deployment

The GitHub workflow runs nine integration tests on Odoo 18 / PostgreSQL in a disposable synthetic database: exact state/company scope, permission denial, atomic mixed selection, retries, restoration, metadata integrity, blocked business edits, sudo denial and forged context defaults. Local syntax/XML checks do not replace those ORM tests.

Deploy to an Odoo.sh staging clone first; install and verify as the authorized administrator, including existing SAR and commercial addons. Take a production database/filestore backup before production installation. Do not create real invoices, consume fiscal sequences or archive customer quotations merely to test. Finish the local MCP edit and verify the tool in Noely's own Codex session before reporting end-to-end availability.
