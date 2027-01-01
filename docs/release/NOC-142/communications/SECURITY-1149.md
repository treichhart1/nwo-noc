# New dependency blocker in inbox checkpoint qualification

Source: `ce41d5b923a08e2423899d83cca7f04664a48e9e`.
PR workflow1149: https://github.com/treichhart1/nwo-noc/actions/runs/51877446684
Push workflow1148: https://github.com/treichhart1/nwo-noc/actions/runs/51877441462

The independently verified c5 baseline workflows1146/1147 each passed all13 jobs. Those historical results do not prove the later checkpoint secure against newly published findings.

## Confirmed shared cause

The dependency audit and tested backend image reports identify **pypdf7.1.0, CVE-2026-150312 / GHSA-vxwm-8m4v-3m2w**, fixed upstream in7.2.0. The advisory describes excessive memory consumption from CMap parsing, where oversized input was checked after splitting. pypdf is used by existing private maintenance/document PDF validation; it was not introduced by the inbox increment. Application-layer PDF limits do not replace the supported dependency fix.

Official advisory: https://github.com/py-pdf/pypdf/security/advisories/GHSA-vxwm-8m4v-3m2w
Official release: https://github.com/py-pdf/pypdf/releases/tag/7.2.0
Retrieved advisory HTML SHA256: `02a85ee9eba523d6fe2ede393f8bf5b6844bf25297c817ece001a9aaa661769d`.

Exact retained PR artifacts:

| Evidence | Artifact ID | ZIP SHA256 |
|---|---|---|
| source-dependency-evidence |17883959077|`dc367256b695e4fef8efbdd627f31042b7fafb447a0c07c31bc32abc04eca50e`|
| ubuntu-tested-runtime-security-evidence |17884164717|`a272d899f1d4fcd04d447db7592f216e446eb8e1caf2bcff093ef9e602509174`|

Runtime reports image-2, image-5, image-9 and image-12 each contain this HIGH Python-package finding. The checked frontend/PostgreSQL/Redis image reports do not share it. WordPress signup and cancellation jobs failed at their backend image gates; missing GUI artifacts are downstream because those runs never started browser acceptance. The Ubuntu host job failed its immutable runtime image gate; the missing pilot artifact is downstream, not an observed monitoring timing failure. Dependency-security failed for the same pypdf advisory. Independent second-host recovery was skipped by its dependency gate. RF offline release acceptance failed its required-dependency check and complete-gallery requirement. Required tests are not made optional.

## Supported correction and validation

Runtime and test lock pins updated to7.2.0. PyPI release metadata and wheel SHA256 verified, then installed with `--require-hashes --only-binary=:all: --no-deps`:

- wheel: `5edb9b033dd55cecead9303370e6854c1a3b979669bde1c46024cde0228405b1`
- source archive: `b2c637b6f0be3def1f762fd8be20118736bafdffc75badab80db003d7a9ed110`

No unrelated dependency version was changed. The exact CI-style pip-audit over both test and audit locks reports **86 dependencies, zero known findings**, with pypdf7.2.0. The first local attempt failed because `/home/agent/.cache/pip-audit` is read-only; a private workspace cache fixed that execution limitation without changing audit checks or findings. Image scans and complete final-source CI are still required; zero HIGH/CRITICAL in rebuilt images is not yet claimed. No scanner suppression, ignore list, insecure package source or downgrade was introduced.

Actual PDF regression after the fix:49 PostgreSQL-backed tests passed,2 warnings,45.08seconds, including static PDF acceptance and JavaScript/active-content rejection. The initial default-only run passed6 and skipped43; those skips are not counted as passes.
