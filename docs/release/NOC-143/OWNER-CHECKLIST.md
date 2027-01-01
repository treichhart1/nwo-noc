# Owner checklist

The detailed form of the [final list](../NOC-144/README.md), for ticking off. Items that are already recorded are not repeated here. **Never send a password, key or private address through chat or GitHub.** Documents go to a private location, with their source and SHA-256.

## Do first, in this order

1. [ ] Check the [existing qualification VM](../NOC-144/QUALIFICATION-VM-CHECK.md). The commit to qualify must have passed all 26 CI jobs.
2. [ ] Decide on repository privacy and how CI runs afterwards: [assessment](REPOSITORY-PRIVACY.md).
3. [ ] Prepare the qualification machine and run the three phases: [procedure](QUALIFICATION-HOST.md). Moving the timing decision there is approved ([policy](../PERFORMANCE-POLICY.md)); return the evidence for review.
4. [ ] Review and accept the results in writing, then decide on the controlled installation on VM106 (section 10).

5. [x] Lasting copies of the [old artifacts CI needs](REPOSITORY-PRIVACY.md#artifacts-that-ci-still-needs) are in the repository. Nothing to do.

Everything else can be collected meanwhile.

## 1. Vendor documentation

- [ ] Aviat: MIB archive for the exact firmware, and whether SNMPv3 is licensed
- [ ] RACOM RAy3: MIB for the exact firmware, and a written answer on SNMPv3 authPriv
- [ ] Ubiquiti AF11: MIB or UISP field list, and the secure way to read it
- [ ] RouterOS 6: field list for BGP peers and power supplies, or a decision to upgrade those routers to 7
- [ ] UPS and sensors that lack the standard MIBs: the vendor MIB

## 2. Credentials, entered on the host or in the private screens only

- [ ] MikroTik read-only API-SSL accounts
- [ ] UISP read-only token for each server
- [ ] Powercode read-only API key
- [ ] LibreQoS read-only account
- [ ] SNMPv3 authPriv users (SHA-256, AES-128)

## 3. Device models and firmware

- [ ] A private list per device: exact model, firmware, site and management address
- [ ] A list of equipment that cannot use SNMPv3, with a decision to replace it or allow a time-limited SNMPv2c exception

## 4. Qualification host

- [ ] Approve one disposable machine for about 25 hours of runs ([specification](QUALIFICATION-HOST.md#requirements))
- [ ] Choose a Proxmox node or disk that VM106 and LibreNMS do not share
- [ ] Name who may start it and who deletes it
- [ ] Return the evidence archive and its SHA-256

## 5. Network approvals

- [ ] VM106 outbound during installation: Ubuntu, Docker, GitHub and package registries
- [ ] VM106 to each named management address, port 8729 for MikroTik, 161/UDP for SNMP, ICMP, and HTTPS to UISP, Powercode and LibreQoS
- [ ] Everything else denied, with no inbound access from the internet

## 6. TLS and signing

- [ ] Private certificate for the NOC, with a renewal owner
- [ ] CA bundle for the monitored equipment
- [ ] Monitoring authorization key pair, with the private key kept off VM106
- [ ] Production release signing key and its keeper
- [ ] A named approver who can sign at least weekly during the pilot

## 7. VPN and MFA

- [ ] VPN with MFA in front of the NOC, and the list of people allowed

## 8. Backup custody

- [ ] age recovery key pair created off VM106, with the private key in two protected places
- [ ] Physical off-site backup location, and a restore test there

## 9. Provider registration

- [ ] SMS: Twilio or Telnyx account, sender and carrier registration
- [ ] Pushover application and recipients
- [ ] Email domain and Slack workspace
- [ ] Decision on an outbound path for messages. The installed system has none, so no provider can send yet
- [ ] FCC Fabric license, if the filing module will hold Fabric data
- [ ] Legal review of the Redis and third-party licenses

## 10. Installation authorization

- [ ] Written approval to install on VM106, naming the accepted commit and archive SHA-256
- [ ] VM106 snapshot, and a named person who can restore it
- [ ] A protection rule for `main` ([R2](SECURITY-AUDIT.md#findings-to-act-on)); on a private repository this needs GitHub Pro

## 11. Live monitoring authorization

- [ ] Written approval for the first pilot: one MikroTik router and one UISP server, dates and approver
- [ ] A separate approval for every later stage of the [activation guide](ACTIVATION.md)
- [ ] A separate approval for the first test message of each provider
- [ ] LibreNMS stays on until its own written retirement decision
