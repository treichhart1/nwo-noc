# Security and privacy audit

Audited 2026-12-28 on the NOC-143 source. This is a source, test and scanner review. It is **not** an outside penetration test or a live network test.

**Result:** no critical defect found in the application. One exposure of private information in the public repository needs an owner decision (R1).

## Findings to act on

| ID | Finding | Severity | What to do | Who |
|---|---|---|---|---|
| R1 | The repository is **public**. Its Git history contains two private network addresses and the billing server origin, from an earlier version of one NOC-142 guide. The current files no longer hold them; the old version stays readable. The exact place was reported to the owner privately. No password or key was found. | Medium | Preferred: make the repository private. Then treat the addresses as known, and confirm the billing server only accepts approved sources. A history rewrite is not advised: it breaks the evidence chain, and copies may exist. | Owner |
| R2 | The `main` branch has no protection rule. | Medium | Require a pull request and the 13 checks before merging. | Owner |
| R3 | The NOC has no second login factor of its own. | High if exposed | Keep it behind VPN and MFA. Never publish its address. | Owner |
| R4 | The login token is kept in browser local storage, so script injection could read it. | Low | Already limited by a strict content policy, 15-minute tokens and server-side logout. No change now. | Accepted; review later |
| R5 | Commit author details in the public history include business and personal email domains. | Low | Use GitHub's private address for future commits if unwanted. | Owner |
| R6 | Lower-severity image findings and license questions remain. | Low to medium | Review [the licensing package](../NOC-140/SECURITY-LICENSING.md). High and critical findings block the build. | Owner |
| R7 | Production signing key, TLS certificate lifetime and backup key custody are not set up. | Blocks production | See the [owner checklist](OWNER-CHECKLIST.md). | Owner |
| R8 | The database and Redis containers do not drop Linux capabilities or use a read-only root. | Low | Only the private internal network reaches them and no port is published. Tightening needs a recovery test first. | Later change |

The effects of making the repository private are in the [privacy assessment](REPOSITORY-PRIVACY.md).

No history was rewritten, repository visibility was not changed and no credential was rotated.

## Repository exposure scan

| Scope | Checked | Result |
|---|---|---|
| Current files | All tracked files | No private keys, provider tokens or live credentials. Private-range addresses elsewhere are test values, network rules or generic examples |
| Full history | 4,389 file versions across every branch | No match for 10 credential patterns |
| Pull requests 155 and 156 | Description text | No private-range addresses |

The patterns cover private keys, age keys, GitHub, Slack, AWS, SendGrid, Twilio, Telnyx, signed web tokens and AI provider keys. A pattern scan cannot prove that no secret exists. Workflow logs and artifacts of a public repository can also be downloaded; the tests use synthetic data, and host diagnostics are encrypted to a reviewer certificate.

## Areas reviewed

| Area | Control | Evidence |
|---|---|---|
| Authentication | bcrypt passwords, 15-minute tokens, durable logout, live role checks | `test_auth_security.py`, `test_final_release_security.py` |
| Login limits | 30 per account, 120 per address and 600 overall per minute, stored in PostgreSQL | `test_comprehensive_audit.py` |
| API authorization | 589 of 593 routes require a session. The other four are health, login, and two machine endpoints with their own signature or token. A new test fails if another open route appears | `test_route_authentication.py` |
| Sessions and CSRF | The private API uses a header token, not a cookie, so another site cannot send it. The public forms' cookies are separate | `test_auth_security.py` |
| Credential vault | Fernet encryption; keys outside the database; API shows only that a credential exists | `test_customer_private_fields.py`, `test_pushover_postgres.py` |
| Customer data at rest | Contact fields encrypted, with keyed indexes for lookup | `test_customer_private_fields.py` |
| Public and private separation | Separate public applications with fixed fields; no administrator route | `test_customer_network_status.py`, `test_staging_isolation.py` |
| AI prompt injection | The model output is a validated plan, malformed plans are rejected, evidence comes from stored records, and the AI has no device commands or billing writes | `test_support_conversations.py` |
| SMS consent | STOP blocks every provider before sending; START does not restore consent by itself | `test_sms_postgres.py`, `test_support_channels.py` |
| Backup encryption | age public key on the host, private key kept elsewhere | `test_host_installer.py`; VM restore |
| Recovery permissions | Root-only files; a restored host starts offline | VM second-host recovery |
| Host authorization | [Signed scope](SIGNED-HOST-SCOPE.md) | Unit, PostgreSQL and VM tests |
| Containers | Application containers: non-root, read-only, no capabilities, no new privileges, no published database port | `test_container_security.py`; VM checks |
| Emergency stop | A stop file ends every live integration and survives restarts | `test_final_release_security.py` |

## Dependency and code scans

| Scan | Result on this source |
|---|---|
| `pip-audit`, all locked Python packages | No known vulnerabilities |
| `npm audit` | 0 findings at every level |
| Bandit, application | 79 reviewed results, 0 unreviewed, 0 high |
| Bandit, installer and release tools | 47 reviewed results, 0 unreviewed, 0 high |
| Supply chain gate | 88 pinned actions, 6 pinned images, hashed Python locks |
| Container images | Scanned by CI for each commit; high or critical findings fail the job |

## Not tested

Live VPN, MFA and firewall; real provider callbacks; the owner's certificates; an outside penetration test.
