=== Northwest Ohio Broadband Customer Signup ===
Requires at least: 6.5
Requires PHP: 8.1
Stable tag: 129.3.0
License: GPL-2.0-or-later

Shortcode [nwo_customer_signup] and dynamic Gutenberg block embed the existing dedicated HTTPS signup application. No applicant data or NOC secrets are stored in WordPress. Disabled until an administrator approves public origin/DNS. TLS and DNS-pinned read-only diagnostics, bounded timeouts, no redirects, no private-destination fallback. Deactivation preserves configuration; uninstall removes only this plugin's options and preserves pages/applications. No live deployment or message authorization.

== Reviewed customer support integration ==
Support shortcode: [nwo_customer_support]. Dynamic block: NWO Customer Support.
Enable the support embed separately in administrator settings after approving the public HTTPS origin.
Default off. The restricted support gateway handles customer verification, conversations and tickets.
No customer messages, private API credentials or account data are stored in WordPress.
Use the direct secure support link when browser cookie restrictions prevent embedded verification.
