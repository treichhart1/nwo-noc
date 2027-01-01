# Trial on the owner's server, 2027-01-01

**Information only. Not a qualification, not a pass.** The owner ran the standard profile with support load once, in a new disposable VM on the production Proxmox server, with source `b9fe3c7849142de51ffebaf9624490f0e471f51d`. No scan, host check or evidence archive was made. The figures come from the owner's screenshot.

| Devices | Rounds | Slowest | Over 15 s |
|---:|---:|---:|---:|
| 250 | 18 | 4.9 s | 0 |
| 500 | 18 | 9.4 s | 0 |
| 1,000 | 18 | 18.8 s | **18** |

- VM: 8 CPUs of an older server processor, 16 GiB memory, ext4 on SATA SSDs shared with one running production system.
- Disk, measured with synchronous 8 kB writes: 2.6 to 2.9 ms each, with the machine almost idle.
- **Consequence:** 1,000 devices is NOT QUALIFIED on this server, and the failures stay recorded. No faster machine of the owner was available, so the owner approved the [500-device class](../PERFORMANCE-POLICY.md#500-device-class).

From the owner's counts, about 140 to 260 devices must be polled one by one. This is an estimate.

## Not covered

- Longer history, customer load and endurance. They are slower than this trial and decide the result: the three phases.
- Reading a UISP list of about 600 radios at the same time. Check it in the first live comparison.
