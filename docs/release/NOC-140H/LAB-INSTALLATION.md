# NOC-140H controlled installation and custody

Status: qualification in progress. This document does not authorize installing an
unqualified artifact or production operation. VM106 is preserved; no host firewall,
startup hook, Ubuntu or Docker changes are requested. The final PR ledger must bind
successful acceptance to the exact package SHA256 and source commit/tree first.

## One supported lab boundary

Use a dedicated nonproduction VM network/zone with a default-deny upstream policy,
separate from production device/customer networks. Approve the policy as one lab
boundary, rather than temporary per-error Proxmox host exceptions. Do not add a
Proxmox startup hook or change host-wide firewall behavior. Existing UFW is retained;
UFW alone is not proof that Docker forwarding is isolated.

- Inbound: SSH only from the authorized management workstation/VPN. Application
  HTTPS remains bound to VM loopback18090. Do not expose Docker, PostgreSQL, Redis,
  private APIs or the dashboard on WAN/LAN interfaces.
- Outbound: approved DNS and NTP plus HTTPS downloads through a controlled egress
  gateway/proxy, with certificate verification. Deny production management,
  Powercode, UISP, LibreQoS and customer/provider-delivery destinations. No public
  callback ingress is needed for offline installation. Minimal base images may
  first need the CA package through the original official HTTP APT sources. Permit
  only that bounded Ubuntu bootstrap through the approved download gateway with
  archive-signature/package-hash verification, or use an explicitly reviewed trust
  bundle preparation path. No general HTTP grant, unsigned package or TLS bypass.
- During preparation only, approve official Ubuntu archive/security repositories;
  DockerHub registry/auth/blob CDN endpoints needed by the pinned image manifests;
  ghcr.io and its blob endpoints for the pinned Trivy scanner/database;
  pypi.org/files.pythonhosted.org; registry.npmjs.org; and GitHub/release-assets for
  authenticated repository artifacts. Resolve redirect/CDN destinations at the
  egress gateway; never approve arbitrary private-address redirects or disable TLS.
  A domain allowlist is not a static IP list. Restrict access by purpose and log it
  without bearer tokens, signed URLs, private credentials or message bodies.
- Native collectors, real customer data, messages, public publication and AI
  providers stay disabled. A synthetic lab is not production authorization.

If the existing VM network cannot meet that boundary, document the missing control
before activation. Do not silently change the owner's host or request exploratory
installation tests. Automated disposable VM acceptance must finish first.

## Download access and verification

A repository-authorized GitHub account with read access to Actions artifacts is
required to download a private repository's installation/evidence artifacts. Artifact
links expire; save the exact archive plus published checksums and acceptance ledger
in a restricted owner-controlled location before expiration. GitHub account/MFA,
registry and DNS credentials must not be pasted into install commands or this repo.
A checksum detects corruption; trust comes from the authorized release channel and
source-bound acceptance/provenance, not a checksum fetched from an untrusted link.

After qualification, the minimal sequence from an interactive SSH session is:

1. Download the approved exact archive and SHA256SUMS from the final PR artifact;
   compare the checksum against the final accepted ledger, then run
   `sha256sum -c SHA256SUMS` in a new private directory. Stop on any mismatch.
2. Extract only that reviewed archive into that private directory. Its entry point
   checks its internal CONTENTS.sha256, clean exact source history, source tree,
   authorization and existing-data protections.
3. Run `sudo bash install.sh` directly in the controlling terminal. Do not pipe
   passwords or approval responses, and do not use `curl | bash`. Review the four
   guided stages and their actual authorization prompts. Never reuse a signed
   production approval for the unsigned controlled-test path.
4. Follow the displayed health/GUI instructions. From the management workstation,
   use `ssh -N -L 18090:127.0.0.1:18090 USER@VM_ADDRESS` with the independently
   verified SSH host key. Visit https://localhost:18090 and trust only the reviewed
   lab certificate through a private trust store. No browser TLS bypass or public
   port forwarding. Complete the real administrator login and setup guide.

The final delivery must supply actual filenames/URLs/checksums before this sequence
is actionable. No new approved archive exists merely because this guide exists.
The package is source/evidence bound; preparation may still require approved
pinned-image/dependency retrieval. It is not falsely described as an offline image
bundle. No unnecessary Docker reinstall or VM rebuild is part of this procedure.

## Independent backup custody

Generate the age private identity on a separate authorized custody machine, not on
the application VM. Provide only its public age recipient to installation. Keep the
private identity in two separately protected, access-controlled locations under
named owner custody, with documented recovery access and secure transfer. Never
commit/upload the identity, include it in diagnostics, or keep its only copy on the
VM being backed up. The temporary diagnostic encryption recipient is not a backup
identity, production certificate or release-signing trust.

Store encrypted backups at the approved independent destination. A local encrypted
file alone is not off-site recovery. Record destination, retention, successful copy,
checksums and owner restore access without passwords. Preserve application encryption
keys/configuration through the documented encrypted recovery bundle; losing these
can make restored credential/document records unusable. Restore rehearsal needs an
independent host plus the separately held identity and verified backup. Disposable
VM recovery does not prove physical off-site disaster recovery.

Existing installations are not overwritten. Keep the previous package, protected
configuration, certificates and independently verified encrypted backup for approved
upgrade/rollback. Do not delete database volumes to recover a failed installation.
