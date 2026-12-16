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
