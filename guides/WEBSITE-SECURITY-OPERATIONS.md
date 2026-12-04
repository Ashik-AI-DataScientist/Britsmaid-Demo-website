# Website security operations

This guide covers the website only. The separate app deployment is unchanged.

## Owner sign-in

Open https://britsmaid.in/admin and use the existing owner account. Under Website & SEO, choose **Manage two-factor sign-in and recovery codes** (also https://britsmaid.in/admin/security).

The owner must enter their current password, add the private setup key to a time-based authenticator, confirm a fresh six-digit code, and save the ten recovery codes privately. Do not share the setup key, codes or password with developers. Setup expires after ten minutes. MFA is not enabled until a valid code is confirmed. Existing sessions are revoked when MFA is enabled, disabled or recovery codes are replaced, except the session making the change.

Once enabled, the login requires a password and an authenticator code or unused recovery code. A code cannot be reused. Replacing recovery codes invalidates the old set. Keep a private recovery copy outside the website and its backups; losing both the authenticator and codes requires controlled server-side recovery. No public bypass endpoint exists.

## Backup monitoring

Website & SEO → Backup health shows the last successful check, latest local copy and latest receipt-confirmed off-site copy. Maintenance checks run every fifteen minutes while the website is running; encrypted backup creation is daily. A backup failure queues a generic operational email to the configured notification inbox, limited to one per UTC day. Notification retry behaviour is the same as enquiry alerts. An SMTP failure cannot be reported through that same failed SMTP connection; inspect Render logs and the notification queue if emails stop arriving.

R2 uploads are confirmed by object size and SHA-256 metadata. Status receipts show successful upload confirmation, not a new remote read on every page visit. Periodically test restoration and check the private website R2 bucket. Keep the backup encryption key separately: the archive excludes keys. Seven-day retention applies to backup copies, not current website data. Guest ID files follow their separate retention policy and are deliberately excluded from photo archives.

Do not disable BRITSMAID_CALENDAR_WORKER to defer calendar imports: this worker also runs backup and document-retention maintenance. Leaving calendar feeds empty is supported.

## Analytics

GA4 loads only after optional analytics consent. Ads and Google Signals are disabled. Page location excludes query strings and fragments; events contain only clean page paths and contact channel categories. The Google tag was migrated to Tag Manager; Version 2 disables automatic page views to avoid duplicating the website's explicit page-view events. Keep Enhanced Measurement disabled and do not add a second tag or automatic page-view trigger. Sensitive query parameter redaction is also configured in GA4 as defence in depth.

## Ongoing review

Review Search Console indexing, security issues and manual actions; GA4 organic visits; CRM enquiry quality; backup status and delivery failures. Keep pinned dependencies updated after testing. Recheck after deployment, new integrations, authentication changes and significant content edits. Safe Browsing and dependency checks are point-in-time signals, not a guarantee against future compromise or a substitute for an independent penetration test.
