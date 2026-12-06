# Customer support web pilot

The public signup gateway also serves `/support.html`. The page offers guided checks for connectivity, speed, and intermittent service. A customer who still needs help submits a callback number and service address and receives a ticket reference. The private Customer Communications page in AI NOC includes the support queue.

In a staging environment, apply Alembic migration `0039_customer_support`, rebuild the signup gateway frontend image, and enable `CUSTOMER_SUPPORT_ENABLED=true` in the signup gateway. Keep the existing HTTPS origin, Turnstile configuration, proxy trust, and signup encryption key shared with the private app. The public database role needs execute access to `noc_support_submit` only for this feature. The private app reads the encrypted tickets and can close them. If roles were created after migrations, apply the support grant in `examples/signup/public-role.sql`.

Customers should use the public signup origin's `/support.html` URL. Run a staging submission through that page, verify the same reference appears in Customer Communications, and close the ticket there before enabling the public link.

The web pilot uses fixed troubleshooting prompts and AI NOC tickets. Conversational AI, live two-way SMS, verified Powercode account lookup, and tower/outage checks are pending. The public UI provides no account or tower details. Keep a separate text support number for an SMS pilot once a provider and sender are configured.

## Public intake limits

Support uses separate 15-minute budgets from signup and cancellations. Ticket requests are limited to 60 per IP and 2,000 globally per window. Requests that pass Turnstile also count toward five requests per normalized callback number per window across IPs, using a keyed digest. Public troubleshooting prompts remain usable when ticket intake is throttled. Ticket retries with the same submission key remain idempotent. Merging reports across separate submissions requires a verified service identity and remains follow-up work.

## Staging rehearsal

The guided support page was tested in desktop and mobile Chromium against an isolated PostgreSQL database migrated from an empty database through 0039. The rehearsal used the actual public gateway with its restricted database role, synthetic Turnstile, and the private operator API. It covered a trouble ticket submitted in the browser, same-reference retry, normalized callback throttling, authenticated queue access, and ticket closure. Live Turnstile and hosted ingress require validation on the intended staging origin.
