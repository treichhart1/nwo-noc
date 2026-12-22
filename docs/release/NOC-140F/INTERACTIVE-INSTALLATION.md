# Interactive installation correction — acceptance pending

The earlier controlled-installation GO is withdrawn pending the actual operator
entry-point qualification below. Do not ask the operator to install another
candidate based only on unit tests or earlier explicit-manifest VM results.

## Confirmed defect and missed coverage

On a real controlling PTY, `open('/dev/tty', 'r+')` raises
`io.UnsupportedOperation: File or stream is not seekable`. Buffered random-access
text I/O requires seeking; a terminal cannot seek. This occurs in the guided lab
authorization dialog before the reviewed installation operation can proceed.

The independent Ubuntu VM acceptance previously passed an authorization file and
`--password-stdin`. Those supported automation paths did not execute the bare
operator installation or interactive authorization/password dialogs. Passing
those tests did not establish that the documented interactive command worked.

The correction uses separate read/write terminal streams, bounded responses and
explicit EOF rejection. Both shell launchers and the guided entry check for a
controlling terminal before prerequisite changes. Password entry still requires
an actual terminal; getpass warnings become failures rather than echoed-input
fallback. Missing terminals produce an actionable SSH-terminal instruction.
Interrupted dialogs retain state/evidence and never grant implicit approval.

The dependency review also found that the source Dockerfiles require BuildKit
`RUN --mount`, while the minimal Ubuntu bootstrap omitted Buildx under
`--no-install-recommends` and did not check it. Preparation now rejects a missing
plugin before builds. Fresh Ubuntu dependencies include docker-buildx; an
existing packaged engine receives only its matching missing Buildx plugin
(Ubuntu docker-buildx or Docker CE docker-buildx-plugin). An existing engine is
not replaced, enabled or restarted to add a plugin. Unknown custom distributions
fail closed rather than guessing a replacement. Synthetic bootstrap regression
tests exercise both supported package providers; actual Ubuntu execution still
must establish complete dependency/build acceptance.

## Full path under qualification

The existing disposable Ubuntu24.04 independent-VM workflow now:

1. Builds and scans the existing four-role source-bound image preparation through
   the real PREPARE authorization dialog in a controlling PTY.
2. Assembles the real source/history/checksum/evidence installation TAR with the
   existing package builder and transfers its exact checked bytes to the VM.
3. Retains all prior negative authorization/evidence tests. In the clean VM,
   extracts the archive, checks its entire CONTENTS inventory and runs its
   `bash install.sh` entry with no arguments in a controlling PTY.
4. Exercises the real isolated-lab selection, reuse of the exact audited
   preparation, separate installation authorization and two hidden password
   prompts. No successful-entry authorization file, password-stdin, patched
   production code or test-specific approval bypass is used.
5. Runs the existing full database/migration/administrator/TLS/service/security,
   upgrade/failure/backup/restore checks and actual source-kernel reboot.
6. Opens the installed application's private TLS endpoint through pinned SSH.
   Playwright trusts only the guest's public test certificate in a temporary
   browser trust store; certificate verification remains enabled. Actual browser
   login, first-run guide and dashboard must render without uncaught exceptions.
   Captures original PNGs and a small HTML gallery without recording passwords.
7. Preserves independent source-off second-host restoration and receiver reboot.
   Only on success retains the exact installed TAR and its acceptance/hash
   record; a later rebuilt archive is not substituted as the tested artifact.

The expensive audited preparation is performed once on the disposable controller
and transported/revalidated in the guest, matching the documented reuse path.
The real PREPARE dialog and all preparation commands are executed, rather than
mocked. The guest's package entry exercises the documented already-prepared
case. Bootstrap/dependency tests and the existing clean-host provisioning remain
distinct evidence; they are not falsely described as the same invocation.

## Execution limits and reporting

The current development Cloud is Debian13, three CPUs, Docker VFS with cgroup
driver `none`, no KVM device and no running host systemd. It cannot establish the
supported Ubuntu system installation, enforced resources or real kernel reboot.
Do not override the installer preflight, substitute a container for a kernel
reboot, or call local PTY regressions complete installation evidence.

Actual current-source VM/job conclusions, archive hash, browser screenshots and
service checks must be reconciled after execution in the existing disposable
Ubuntu CI environment. Any failed stage keeps installation acceptance pending;
partial diagnostic evidence is retained. No external operator retry is requested
until that path succeeds. No performance investigation or threshold change is
part of this correction. All production NO-GO gates remain.

## Additional acceptance findings

The first corrected-source workflows retained registry authentication failures
before container initialization/builds, plus a newly reported moderate
`semver` advisory GHSA-rfgr-cjwv-66j6. The lockfile now selects the supported
6.3.2 patch with the registry-published integrity value; current local npm audit
reports zero findings and all three frontend production builds pass. No advisory
was suppressed and no package security floor was lowered.

The disposable independent-VM job uses a new private, job-local empty Docker
client configuration for public digest-pinned materials. It preserves existing
credential stores, original image identities and registry authentication for
private resources. This is a bounded configuration correction to investigate the
recorded public-image authentication failures, not a claim their cause is proven.
The runtime path must be assigned in a step through GITHUB_ENV; using runner.temp
at job-env evaluation caused a rejected workflow and that failure is retained.
The corrected workflow was checked with checksum-verified actionlint1.7.11.

A complete current-source installation result is still required. Green local
tests or an HTTP200 registry token alone do not establish container preparation,
guest installation, browser login or recovery acceptance.

Private build/guest-command failure output is retained as CMS AES256-GCM
ciphertext in diagnostic artifacts. DIAGNOSTIC-RECIPIENT.pem is a temporary public
encryption recipient for this investigation, not an installer/TLS trust anchor,
production signature or activation approval. Its private decryption key is held
only in the preserved review workspace and is never committed or uploaded by CI.
Generic logs remain protected; public summaries contain fixed classifications
and ciphertext checksums, not raw credential-bearing exception output. Earlier
provisioning exit100 and image-build failures remain failed; the new capture
does not turn them into successful installation evidence.

## Measured Ubuntu package transport failure

Encrypted failure artifact17046364717 was independently hashed and authenticated
decryption succeeded. The backend image failed during APT, exit100: the signed
metadata selected Python3.12 package version3.12.3-1ubuntu0.19, but the official
HTTP package URLs returned404. A matched read-only check observed HTTP404,
HTTP with no-cache headers404, and HTTPS for the same official package path200.
This establishes the observed transport discrepancy; it does not prove whether
an origin mirror, intermediate cache or proxy generated the HTTP failure.

The shared Ubuntu package helper retains all original source files and installed
certificates. It first bootstraps missing CA certificates through the existing
signed/hash-verified APT chain, then uses private temporary copies of source
definitions with only official Ubuntu HTTP hosts changed to HTTPS. TLS peer and
hostname verification are explicit. Signed-By keys, suites, package hashes,
upgrade behavior and all native security floors remain unchanged. Custom sources
are retained rather than silently disabled. Package/version substitution,
allow-unauthenticated, fix-missing and TLS bypass are not used. Failure retains
protected diagnostic configuration; success removes only its own temporary copy.

The helper is used by the reviewed image recipes, source/archive bootstrap,
existing manager's missing-dependency path and disposable Ubuntu provisioning.
The archive inventory and build provenance include its exact source. Synthetic
shell tests check transport rewriting, unchanged source configuration, verified
APT options and fail-closed errors. Full real Ubuntu execution remains mandatory
before claiming the observed failure has been corrected end to end.
