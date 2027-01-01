# NOC-141B read-only operational worker

> Format 1 of the authorization is described here and still works. SNMP, ICMP, UPS, sensors,
> radio, microwave, extra UISP servers, Powercode and LibreQoS use format 2:
> [signed host authorization](../NOC-143/SIGNED-HOST-SCOPE.md).

Implementation candidate. Independent exact-archive Ubuntu activation, browser,
reboot and recovery results must be accepted before operator activation. This
document grants no live-network or production authorization. Keep PR155 draft.

## Boundary

The original installer, runtime.env,43 migrations, private TLS GUI, canonical
database, encrypted keys, durable scheduler/outbox and offline mode are retained.
No additional customer database, monitoring engine or notification queue exists.

Only the worker changes entry point after a separate Ed25519-signed authorization.
The API/GUI stays offline on its internal Docker network. The worker has a
systemd-cgroupv2 IPAddressDeny=any boundary permitting only exact approved IPv4
destinations, its existing PostgreSQL/Redis addresses and its own loopback.
Docker DNS relay access is denied; database/cache use explicit hosts entries.
Native API-SSL uses8729; UISP uses verified HTTPS443 and four fixed GET paths.
Docker can reassign private database/cache IPs after restart. Managed service
startup rebinds only those two image/project/internal-network-verified endpoints,
with the worker stopped, then reapplies and probes the kernel policy before
starting it. Signed management destinations and authorization bytes never change.
Unknown service images, foreign networks or partial configuration changes fail
closed to offline recovery.
The hardened boot/backup services keep `/etc` read-only. Local, nonportable
database/cache bindings live under private `/var/lib/nwo-noc/core-readonly`;
credentials and signed scope remain immutable under `/etc/nwo-noc`. The fixed
slice denies everything at boot. Verified allow entries are applied through
PID1's supported runtime resource API and checked/probed before starting the
worker. No new writable system directories or sandbox exceptions are granted.
Approved certificate DNS names may be used with an explicit management IP: native
sockets connect to that IP with verified SNI; UISP uses a signed static hosts
binding. This requires no external DNS or certificate-verification bypass.
Neither transport accepts arbitrary commands, endpoints, redirects or TLS bypass.

The slice must pass actual paired permitted/denied socket probes, including
Docker DNS denial. systemd documentation warns that IP filters can silently have
no effect without BPF support. Checking configuration text alone is insufficient.
The actual worker PID must inherit the slice and enforced2CPU/768MiB limits.
Existing benchmark quotas and all PostgreSQL durability settings are unchanged.
Recorded tower-health and Down Detector processing retains their existing
configured intervals in one bounded executor. A failure in one does not prevent
the other from processing its durable observations.

Planning is stopped and declaratively configured with no restart policy during
this profile, including daemon/OS restarts. Its persistent data is retained;
disable restores the original offline worker configuration. Only the collector
receives a different entry point or network scope. Public gateways, communications, AI,
provisioning, billing writes, configuration changes and remediation are absent
from its entry point. Existing unrelated private GUI modules remain in the shared
application; this is a restricted operational-worker profile, not a claim that
their source/dependencies were excised. All full-product CI jobs remain required.

Scope binds source commit/tree, machine identity, encrypted input/CA checksums,
named canonical devices, approved reads, polling interval and expiration.
The worker also binds the immutable authorization-byte digest; replacing even a
valid signed scope requires explicit reactivation. Authority is rechecked at
transport operations. Revocation/expiry stops new requests and preserves durable
in-flight work; bounded requests may drain during shutdown. Maximum scope7days;
the guided preparation defaults to a24-hour pilot.

Credentials use the existing notification-vault Fernet key. Preparation carries
plaintext through a local pipe, never disk, argv, environment or logs. Runtime
plaintext exists only in private worker tmpfs files and memory. Only the worker
mounts the encrypted scope bundle. Credentials are never returned to the browser.

## Included contracts and limits

| Capability | Contract / limitation |
|---|---|
| Native fleet | Up to256explicit unique inventory IDs/management addresses in one bounded registry. Existing leases, per-device fencing, receipts, outbox and scheduler. No duplicate workers. Single-device configuration remains supported and cannot be mixed with the registry. |
| RouterOS | Existing6.43+ and7 API-SSL fixed-print contracts. CCR1036/CCR2116/tower routers use the same version-verified protocol, not a blanket hardware certification. SwOS is not RouterOS. |
| CPU/memory/uptime | Existing normalized system resource reads. Unsupported hardware sensors stay unavailable. |
| Interfaces | Exact64-bit byte/error/drop counters, reset/uptime guards; existing advanced API derives directional Mbps from fresh consecutive samples. Interface throughput is not an internet speed test. |
| Connection tracking/OSPF | Optional existing router group and neighbor prints. Permission-denied/unsupported fields stay unavailable. |
| Queues, path packet loss, RTT | No new unverified command added. Queue backlog and end-to-end packet loss/latency are unavailable unless separately supplied by an already verified telemetry source. Error/drop counters are not path packet loss. No ping/scanning fallback. |
| UISP | Existing `/nms/api/v2.1/devices`, `/sites`, `/links`, `/sectors` GET-only contract, bounded pagination/response size/retries. Installed-version schema and hardware field compatibility still require acceptance. |
| RF/customer health | Explicit unit-bearing UISP fields feed the same stored-evidence hysteresis under the same device lock. Missing data is not healthy. Approved canonical associations, shared infrastructure correlation, existing alerts, history and reviewed ticket preparation are reused. |
| Congestion | Existing capacity/throughput/utilization evidence only. Airtime, retransmissions, queue pressure and undocumented vendor fields remain unavailable when the verified source does not supply them. Do not infer congestion from signal alone. |
| Powercode | Native connectivity remains blocked on version-specific authoritative documentation. The local reviewed inventory upsert below does not connect to billing. |

The existing Advanced MikroTik panel reads the matching stored native sample
through the existing bounded telemetry/advanced APIs. It shows CPU, memory,
temperature, uptime, directional derived Mbps and cumulative error/drop counters
with the observation timestamp. Stale or changed samples are withheld, zero
counters remain zero, and integers too large for exact browser representation
remain unavailable. The shared table retains filtering/pagination and mobile
scroll containment. Refresh reads stored evidence only; it never polls a router.

## Installation and authorization sequence

Do not execute on VM106 until the final source/archive qualification report says
the controlled operational profile passed. Reuse its existing Ubuntu24.04,
Docker/Compose, storage and private management; no rebuild, Docker reinstall or
Proxmox/MikroTik firewall change is required by this software procedure.

1. Download the exact independently tested archive through repository-authorized
   GitHub access. Verify its published ZIP/TAR SHA256 and CONTENTS.sha256. Preserve
   previous evidence and independent age backup-key custody. Use the existing
   guided `sudo bash install.sh`; it refuses to overwrite an existing install.
   Existing installations use the documented approved upgrade path, never volume
   deletion or an old database overwrite.
2. Validate the private HTTPS GUI/admin and `verify.sh` first. Use existing VPN/SSH
   management and the printed TLS fingerprint/tunnel. No public dashboard/API or
   WordPress gateway is needed. Follow NOC-140H/LAB-INSTALLATION.md for consolidated
   preparation-only signed package/registry download access and backup custody.
3. Separately approve named device IDs, exact firmware, read-only credentials,
   endpoint addresses, CA trust, polling interval, approval reference and time
   window. Existing inventory must be enabled/authorized and match each address
   and MikroTik vendor. Do not scan or silently follow changed addresses.
4. Independently establish the monitoring authorization public key at
   `/etc/nwo-noc-monitoring.pub`, root-owned0600, after comparing its fingerprint
   with the approving authority. The signing private key stays off the NOC VM;
   never reuse CI/disposable keys. Do not automatically trust a key supplied with
   an unsigned scope. This is separate from production release signing.
5. Put the reviewed CA bundle and authority public key in private root-owned0600
   files, then use the bounded controlling-terminal wizard:

```sh
sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py prepare \
  --scope-directory /root/noc-core-scope \
  --ca-file /root/approved-monitoring-ca.pem \
  --authority-file /root/monitoring-authority.pub
```

The wizard collects existing device IDs, exact addresses and hidden credentials;
blank device ID ends fleet entry and blank UISP origin omits UISP. It does not
connect or activate. It produces an **unsigned** private authorization and an
encrypted credentials bundle. Default pacing300seconds, minimum60. Do not pipe
passwords or authorization answers into the wizard.

6. Transfer only authorization.json privately to the separate approving signer.
   Review its source/tree, host binding, capabilities, endpoint scope and expiry.
   Sign its exact bytes on the signing machine:

```sh
openssl pkeyutl -sign -inkey monitoring-authority-private.pem -rawin \
  -in authorization.json -out authorization.sig
```

Return the signature through the private channel and install it in the scope
directory with owner10001:10001/mode0400. Do not change the reviewed JSON. Then:

```sh
sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py activate \
  --scope-directory /root/noc-core-scope
```

Activation verifies the installed image identities, independent signature,
scope/checksums, real kernel enforcement and worker resource limits. It replaces
only the existing worker and stops planning. Startup failure restores the offline
worker without restoring/deleting the database. Preserve protected diagnostics.

7. Compare timestamped measurements with the separately authorized device/UISP
   UI. Inspect canonical scheduler errors, RF diagnostics, native advanced
   interface rates and Customer Health attention/unknown counts. Only after
   evidence review expand the named pilot. Source/time/context/counter resets
   remain meaningful; no speed or restoration guarantee is inferred.

Immediate supported return to offline:

```sh
sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py disable
sudo /opt/nwo-noc/current/verify.sh --controlled-test
```

The activation marker is root-owned and durably withdrawn. Encrypted credentials,
configuration, history, receipts and audit evidence remain. Explicitly approved
reactivation is required; do not edit runtime.env or marker files. Upgrades
suspend the profile; approve the new exact source before reactivation. On a
foreign-host restoration the activation marker is not transported, so the
recovered installation starts offline and requires new host-bound authorization.

## Reviewed native inventory — routers absent from UISP

> Since NOC-144 a row may also carry `vendor` (MikroTik if left out) and may name `site` instead of `site_id`,
> so switches, UPS units and sensors can be enrolled for SNMP and ICMP.

The existing device screen can edit canonical records but has no create action.
Do not insert rows manually or manufacture UISP exports. This root-only local
import uses the same canonical devices and integration provenance records. It
requires an existing active administrator, dry-run review and exact-byte SHA256
approval. It never contacts equipment, stores credentials or enables collectors.

Create the actual sites in the existing private Sites screen first. Prepare a
private root-owned0600 file with reviewed site IDs and stable equipment
references. The following is **synthetic format documentation**, not real network
inventory; replace it only with separately reviewed authorized metadata:

```json
{"format":"noc-native-inventory-v1","devices":[
  {"external_id":"example-core-router","name":"Example core router","address":"192.0.2.10","site_id":1},
  {"external_id":"example-tower-router","name":"Example tower router","address":"192.0.2.11","site_id":2}
]}
```

One file supports1–256devices. No password, status claim, discovery range or
configuration command is accepted. Preview:

```sh
sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py import-devices \
  --snapshot-file /root/reviewed-native-inventory.json --administrator admin
```

Review the counts, canonical matches and source SHA256, then approve exact bytes:

```sh
sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py import-devices \
  --snapshot-file /root/reviewed-native-inventory.json --administrator admin \
  --approve-sha256 REVIEWED_SHA256
```

Use the **committed** returned device IDs in the credential preparation wizard;
preview IDs are provisional because its transaction is rolled back. Existing
unambiguous MikroTik identities with the same reviewed site/address are reused
without changing their source, metadata or permissions. Ambiguous addresses,
changed stable identities, different vendors/sites, disabled or unauthorized
existing records fail closed. Review those through existing operator workflows.
Omitted devices are never removed. New records have unknown status and no ping
monitoring; only a separately signed collector scope can authorize network reads.
Repeated approved imports preserve IDs and metadata and do not duplicate audit
approval. All imports are atomic under the existing UISP reconciliation lock.

## Reviewed local customer inventory — independent of native Powercode

Use the existing `noc-powercode-export-v1` JSON envelope as a **NOC-owned local
mapping contract**, not a claim about Powercode's native schema. Obtain an
operator-authorized current export, review stable account/service identifiers,
status, service technology, plan/speeds and timestamp provenance. Keep the local
file root-owned0600; do not upload customer records to GitHub/CI.

The monitoring import requires mode=full and complete=true for the **submitted
file**, but operates as an upsert: absent accounts/services are never deleted,
disconnected or refreshed. No explicit deletion, package publication or financial
package/revenue fields are accepted. Omit unavailable optional fields to retain
existing canonical values. An explicit null is a reviewed clearing request.
Contacts/consent/opt-outs, stable IDs, associations and source conflicts reuse
existing synchronization. Changed references require mapping review. Native
cursors/watermarks are not advanced; status is operator_snapshot, not connected.
Export as_of must be current within24hours; never fabricate timestamps.

Preview against current canonical state, which is rolled back:

```sh
sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py import-customers \
  --snapshot-file /root/reviewed-customer-inventory.json --administrator admin
```

After reviewing the counts, mapping requirements and exact returned SHA256:

```sh
sudo python3 /opt/nwo-noc/current/scripts/host/core_monitoring.py import-customers \
  --snapshot-file /root/reviewed-customer-inventory.json --administrator admin \
  --approve-sha256 REVIEWED_SHA256
```

Use the actual existing active administrator username. The atomic apply repeats
conflict checks under the existing reconciliation lock. Replays are idempotent;
changed bytes require review. These commands never contact Powercode or authorize
messages. Review service-to-device/site/AP associations through existing private
customer workflows; ambiguous or unmapped services remain unknown.

Native Powercode dependency: installed edition/OS/build/API generation; official
base origin and authentication/read-only permission contract; customer/account,
service, status, package, equipment/address and stable-ID schemas; pagination,
snapshot completeness, incremental cursors, timestamps, rate/error behavior and
sanitized representative responses. References: NOC-130/API-CAPABILITIES.md and
POWERCODE-GUIDE.md. No undocumented endpoint or separate gateway is invented.

## Qualification evidence required

Full original13-job push and PR workflows remain mandatory. The independent
Ubuntu archive test additionally performs the actual controlling-terminal
encrypted fleet enrollment, signed activation, paired kernel allow/deny probes,
enforced limits, simultaneous TLS RouterOS6/7 polling, UISP GET collection, shared
degradation evaluation, actual local inventory preview/apply, canonical Customer
Health counts, credential non-exposure, actual GUI screenshots, real reboot,
encrypted backup and source-off second-host recovery. Original performance gates
remain unchanged; no new general benchmark campaign is introduced.

Synthetic protocols and disposable VM recovery do not certify owner equipment,
real VPN/MFA, physical off-site recovery, licensing, signing or production
capacity. Existing combined/six-hour production NO-GO requirements remain.

systemd authoritative contract: systemd/systemd v255,
`man/systemd.resource-control.xml` (IPAddressAllow/IPAddressDeny), reviewed blob
42f265c9502b391ddffde0444cad2bba6c0f7d08. Docker Compose uses the documented
`cgroup_parent`, service resource limits, read-only mounts and explicit networks.
The v255 runtime property parser (`src/shared/bus-unit-util.c`, blob
4ee9706847d93231d1dc3fefd56b26d7f1d9a8fe) verifies empty-list reset, `any`,
and space-separated exact IP prefixes. `src/systemctl/systemctl-show.c`, blob
963ba69ab6e339ee8e1df7d90d8857d2879daf14, verifies the prefix-list output format
used by the fail-closed property comparison.

## Retained qualification failures and diagnostic correction

The original installation baseline remains distinct from this new collector
profile's acceptance. Do not treat a working offline dashboard as profile PASS.

- Push1122 retained a collector deadline with sample counts3/1, four receipts,
  one alert and successful UISP collection. Its old evidence lacks per-job error
  codes and fixture memory counters. The cause is unproven; no quota, polling
  deadline or workload reduction is justified from that record.
- PR1123 passed actual fleet/UISP/Customer Health activation and OS reboot with
  the planning worker stopped, then failed the installed browser phase after
  the login/setup/dashboard captures. The controller's sanitized subprocess
  error omitted the underlying browser exception. Exact stderr was not exported
  by that controller path; no claim is made that the old error is recovered.
- A controlled real HTTPS/Playwright API experiment reproduced the harness trust
  defect: untrusted synthetic certificate failed, the exact certificate supplied
  through NODE_EXTRA_CA_CERTS returned200, and the same trusted certificate with
  a wrong hostname failed. Chromium NSS trust does not configure Playwright's
  Node API client. The VM harness now supplies the exact installed guest
  certificate to Node too; certificate and hostname checks remain enabled.
- Controller failures now retain authenticated encrypted stdout/stderr to the
  existing reviewer certificate. Browser progress records contain phase and
  exception class only. Collector checkpoints include bounded sanitized job
  results, container restart/OOM state and actual cgroup memory counters; no
  environment, tokens, passwords or raw Docker inspect records are exported.

These corrections require fresh exact-source end-to-end acceptance. Historical
failed artifacts and measurements remain valid failures, never converted to PASS.

Push1128 additionally retained an enrollment CLI output failure after88 successful
installation checks: JSONDecodeError Extra data while reading its preview. The
mandatory installation verification printed a separate report on stdout before
the import result. Verification diagnostics now go to stderr; stdout contains one
JSON result. Verification failures still prevent the import, and no acceptance
condition is loosened. Both equipment and customer import paths have regression
coverage for successful output separation and rejection without database work.
