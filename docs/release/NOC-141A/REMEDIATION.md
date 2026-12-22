# NOC141A supported runtime correction — qualification pending

CVE-2026-150246 was recorded as HIGH in login/passwd by runs1108/1109.
Those reports remain historical evidence; they are not suppressed or rewritten.
Canonical's current official Ubuntu24.04 OSV record now identifies
`1:4.13+dfsg1-4ubuntu3.4` as fixed, no subscription required. The preserved
UBUNTU-CVE-2026-150246.json is from canonical/ubuntu-security-notices, blob
9dcd5ece29e16b0760e9eedc14a18e8778726d81, modified2026-12-17T11:43:25Z.
Both dependency-builder and deployed-runtime stages now reject older login/passwd
versions using Debian epoch-aware comparison. Normal signed vendor upgrades,
all existing security floors and unfiltered raw vulnerability reports remain.

Actual inspection found no application call to login/passwd/usermod. Account
creation tools are used at image construction; the host installer separately
needs host account tools. Ubuntu marks login Essential. No forced removal or
unsupported native patch is adopted.

## Executed supported alternatives

A Canonical Chisel prototype was actually built from pinned tool source
f007a419197945effc5aba9e4374cc86a7929ffd and Noble slice definitions
c4cf1e9df3801c8df1e5714f386a599e0e50cb20, using checksum-verified Go1.27.5.
It ran Python/TLS/SQLite/Expat as UID10001, read-only/no-capabilities/network-none,
without account-management executables and with a complete Chisel manifest.
However, current pinned Trivy enumerated zero native packages from that manifest.
Its apparent clean result was REJECTED. Adopting this runtime would require
supported manifest-aware scanning plus complete application/installation testing.
It is not the shortest current path, now that a vendor-supported existing-runtime
fix is verified. No architecture change or minimal-image release is approved.

The standard runtime prototype fresh scan independently enumerated105Ubuntu
packages, found login/passwd epoch1/version4.13+dfsg1/release4ubuntu3.4, and
reported0HIGH/0CRITICAL; CVE-2026-150246 was absent without filtering or VEX override.
This is local prototype evidence, not final-source installation qualification.
The scanner now uses the official GHCR database distribution by default (the
Cloud's default mirror returned403), permits only the two reviewed official
distributions, requests full package inventory, and fails closed on missing/empty
native inventory. It does not downgrade the scanner or use an older database.

An actual image ABI test additionally caught host-generated app.main timestamp
bytecode entering the build. Recursive cache/secret exclusions and forced
checked-hash compilation correct this reproducible build-context defect. The
original runtime checked-hash verification remains mandatory, not weakened.

## Deployment scope and release acceptance

Prioritize the existing private NOC dashboard, read-only MikroTik/UISP/verified
SNMP contracts, tower/backhaul/radio health, congestion evidence and canonical
customer-health associations. Keep public WordPress/signup/cancellation/callback
gateways and live communications absent; keep provisioning, billing writes and
advanced automation disabled. RF telemetry needed for monitoring is retained.

The current application has a shared backend, frontend and43-migration schema.
Unrelated private modules remain in that shared runtime; this is NOT falsely
claimed to be a technically excised core-only product. The shortest supported
path is first qualifying the corrected existing private application with its
FULL acceptance suite and a monitoring-only operational authorization. No tests
become optional. A future independently restricted core artifact would also need
explicit router/worker/service/volume/egress capabilities and negative tests;
merely hiding screens or relabeling failed full-product CI would not establish it.
Do not introduce that refactor to evade the common backend security gate.

Before delivery require exact-source/current image scans, migrations, RBAC,
actual archive/controlling-terminal installation on an independent Ubuntu24.04
VM, real admin login/HTTPS GUI/setup, health, reboot persistence, encrypted backup
and source-off independent recovery, plus all original CI/resource/durability/
monitoring gates. Retain the exact archive actually installed and its checksums.
No owner VM change/testing is requested while these gates remain incomplete.

## Local corrected-image execution (not release qualification)

The corrected full application image passed its actual nonroot/read-only/no-capability
runtime ABI, native geospatial/SQL/TLS imports and four checked-hash cache checks.
Fresh pinned-scanner security:0HIGH/0CRITICAL,46lower-severity findings;105native
Ubuntu packages enumerated. Full offline backend regression:2296passed/1410skipped,
3warnings. Skipped integration tests are not claimed as executed.

SBOM conversion additionally exposed a private0600evidence access problem in this
rootless Docker environment. Running the offline/read-only/no-network converter
as the evidence-owning caller UID/GID fixes it without widening file permissions.
The actual populated SPDX conversion passed; identity and report hash checks remain.
These local images used a temporary approved proxy CA mount outside the source
recipe. They are not substituted for exact-source CI or independent VM acceptance.

## Required historical-control build regression

The first corrected-source workflows1110/1111 exposed a separate required-CI
fixture defect: monitoring_control.py copied the current Dockerfile and dependency
lock into the archived NOC138 baseline but omitted the Dockerfile's newly required
ubuntu-apt.sh. Docker stopped with `/ubuntu-apt.sh: not found` before any control
monitoring round. This is not a measured timing or native vulnerability failure.
The control now copies/hashes all four current security build inputs (Dockerfile,
lock, APT helper and Docker ignore rules). Historical monitoring application files
and their source/image checks remain unchanged. A regression constructs the actual
archived source context and verifies every copied input and unchanged historical
application file before its mocked Docker invocation. Local full regression after
this correction:2297passed/1410skipped/3warnings. Actual final-source Docker/VM/CI
acceptance remains required; the failed runs and successful earlier image scans
are retained and not substituted for final-source qualification.
