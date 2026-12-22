# Consolidated blocker register

The JSON register is authoritative for root cause, affected components, corrections, tests and evidence. CORRECTED_LOCAL means local verification, not external qualification or final CI approval.

| ID | Severity | Kind | Status | Root cause |
|---|---|---|---|---|
| F001 | HIGH | software | CORRECTED_LOCAL | One1800s attach deadline included~1688s preparation, starving the six-round execution phase. |
| F002 | HIGH | software | RETAINED_CORRECTION | Private umask077 fixture unreadable by default container UID. |
| F003 | HIGH | software | RETAINED_CORRECTION | Unix-socket readiness could accept temporary PostgreSQL initialization server. |
| F004 | HIGH | software | CORRECTED_LOCAL | Bare installer bypassed guided preparation and required a pre-existing manifest; archive had no executable installation entry. |
| F005 | HIGH | software | CORRECTED_LOCAL | Bootstrap always installed Ubuntu Docker packages over existing operator assets. |
| F006 | HIGH | software | CORRECTED_LOCAL | Host preflight rejected Compose5.8.1 despite qualification accepting it. |
| F007 | HIGH | software | CORRECTED_LOCAL | Quiescing stopped core apps but omitted optional LibreQoS/fiber workers. |
| F008 | MEDIUM | software | CORRECTED_LOCAL | Unexpected progress JSON or attach interruption could bypass final diagnostic summary. |
| F009 | MEDIUM | CI evidence | CORRECTED_LOCAL | RF dependency gate failed, checkout was skipped, then always-run gallery packaging lacked its scripts. |
| F010 | MEDIUM | software | CORRECTED_LOCAL | Failed health browser/startup logs were deleted and previous output could be overwritten. |
| F011 | MEDIUM | software | CORRECTED_LOCAL | Compose failure stderr and lab-step elapsed/failure context were discarded or opaque. |
| F012 | MEDIUM | installation UX | CORRECTED_LOCAL | No authenticated first-run browser guide existed. |
| F013 | MEDIUM | documentation | CORRECTED_LOCAL | Older handbook described37migrations although current source has43. |
| F014 | HIGH | performance investigation | BLOCKED_ON_RAW_EVIDENCE | Reported seeding/backfill each~14min; memory/WAL/storage causes and actual monitoring values cannot be reconstructed from elapsed summary. |
| F015 | CRITICAL | qualification | NO_GO | Historical combined358/360timing passes and unresolved qualified six-hour gate. |
| F016 | HIGH | execution access | BLOCKED | Attached Cloud has3CPUs,VFS,unenforced cgroups; declared external VM connection refused before authentication. |
| F017 | MEDIUM | unsupported lifecycle | UNSUPPORTED | No automated destructive uninstall/data-wipe contract exists. |
| F018 | HIGH | security/licensing/operations | OPERATOR_REVIEW_REQUIRED | Vendor-native lower findings, licensing, production signing, registry, real VPN/MFA/TLS, definitions and physical off-site recovery remain outside offline approval. |
| F019 | MEDIUM | evidence availability | PARTLY_UNRECOVERABLE | Previous operator VM was removed; older raw attempts may be lost. One1078backend job log is unavailable from GitHub BlobNotFound404. |
| F020 | HIGH | software | CORRECTED_LOCAL | Legacy restore allowed force-overwrite of a nonempty database and suggested destructive volume deletion. |
| F021 | MEDIUM | static review inventory | CORRECTED_LOCAL | Changed subprocess fingerprints were not reviewed before first push; exact strict gate now passes locally without suppression. |

| F022 | HIGH | qualification image identity | AWAITING_CI_VERIFICATION | Independent VM download mismatched pinned digest; dated reference retains the old checksum and adds actual download diagnostics. |

| F023 | CRITICAL | installation package | CORRECTED_LOCAL | HEAD-only bundle omitted the non-ancestor PR86 commit required by the actual installer audit; corrected named audit history passes the differential. |

See [ROOT-CAUSE.md](ROOT-CAUSE.md), [PHASE-BUDGETS.md](PHASE-BUDGETS.md) and the final PR155 ledger. Nonproduction installation testing is assessed separately from production and long-duration qualification.
