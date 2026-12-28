# Odoo 20 compatibility (partial)
Manager-only aggregate active-company dashboard using native ORM permissions.
Old RPC endpoints with sudo, raw cross-company SQL, personal birthday/location,
attendance mutation, and external CDN were not carried forward. Use authorized
native attendance and personal leave screens. Legacy broad factor scoring and
report are deliberately disabled; do not use unverified metrics to judge workers.
The historic custom leave-type flag and native duration/new-hire overrides are
not loaded; preserve actual database metadata and review mapping to native
work entry types on separately approved historical copy. Actual historical
views, access group records and JS assets require cleanup validation. No data
migration or personnel changes are performed by this candidate.
