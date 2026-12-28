# Owner checklist

The single list of what is still needed. Items that are already recorded are not repeated here. **Never send a password, key or private address through chat or GitHub.** Documents go to a private location, with their source and SHA-256.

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

- [ ] Approve one disposable machine for about 25 hours of runs ([specification](QUALIFICATION-HOST.md#machine))
- [ ] Name who may start it and who deletes it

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
- [ ] FCC Fabric license, if the filing module will hold Fabric data
- [ ] Legal review of the Redis and third-party licenses

## 10. Installation authorization

- [ ] Written approval to install on VM106, naming the accepted commit and archive SHA-256
- [ ] VM106 snapshot, and a named person who can restore it
- [ ] Repository decisions from the [security audit](SECURITY-AUDIT.md#findings-to-act-on): private or public, and a protection rule for `main`

## 11. Live monitoring authorization

- [ ] Written approval for the first pilot: one MikroTik router and one UISP server, dates and approver
- [ ] A separate approval for every later stage of the [activation guide](ACTIVATION.md)
- [ ] A separate approval for the first test message of each provider
- [ ] LibreNMS stays on until its own written retirement decision
