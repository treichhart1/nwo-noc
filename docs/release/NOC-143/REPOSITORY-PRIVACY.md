# Repository privacy and Actions usage

Assessed 2026-12-28. **The repository is still public. Nothing was changed.** The owner intends to make it private and does that in person after a separate decision.

## Recommendation

1. Let one commit pass all 26 jobs while the repository is public.
2. Download the installation candidate and the evidence you want to keep.
3. Set a GitHub Actions budget with *Stop usage when budget limit is reached*.
4. Make the repository private.
5. Decide how CI runs afterwards. **The current workflow will probably not pass on GitHub's standard private runners.**

If privacy is more urgent than CI, step 4 can come first. The cost is that further required checks are blocked until step 5 is settled.

## Why CI changes

| Item | Public now | Private | Effect here |
|---|---|---|---|
| Standard Linux runner | 4 CPUs, 16 GB | [2 CPUs, 8 GB](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) | The independent VM test starts a guest with 4 CPUs and 8 GiB, which leaves the runner no memory of its own. The timed gates give 2 CPUs each to the application and PostgreSQL |
| Minutes | Free | [Charged](https://docs.github.com/en/billing/concepts/product-billing/github-actions) after the included amount | See the estimate below |
| Artifact storage | Not known to be charged | 500 MB included on Free, 1 GB on Pro | One complete run stores about 870 MB |
| Larger runners | Not used | [Organizations on Team or Enterprise Cloud only](https://docs.github.com/en/actions/concepts/runners/larger-runners) | Not available to this personal account |
| Self-hosted runners | Free | Free. A $0.002 per minute charge was announced and then [postponed](https://github.com/resources/insights/2026-pricing-changes-for-github-actions) | The realistic long-term choice |

The gates must not be weakened to fit a smaller runner.

## Measured usage

From the GitHub records of this repository, 2026-11-28 to 2026-12-28, with each job rounded up to a full minute:

| Measure | Value |
|---|---:|
| Workflow runs | 300 |
| Runner minutes | about 49,700 |
| Minutes for one commit, push and pull request together | about 500 |
| Stored artifacts | 6,179 files, about 120 GB |
| Artifacts of one complete run | about 870 MB |

## Estimated cost if private

Prices: [$0.006 per minute](https://docs.github.com/en/billing/reference/actions-runner-pricing) for the 2-CPU Linux runner and $0.25 per GB per month for artifact storage. Included: [$12 per month on Free, $18 on Pro](https://docs.github.com/en/billing/reference/product-usage-included), equal to 2,000 and 3,000 minutes.

| Case | Estimate |
|---|---:|
| One commit | about $3 |
| A month as busy as the last one | about $300, less the included amount |
| Included minutes last for | about 4 commits on Free, 6 on Pro |
| Existing 120 GB of artifacts, **if** GitHub counts them | about $30 per month until they expire |

These are low estimates: 2 CPUs are slower than 4, so jobs would take more minutes. GitHub's pages do not say whether artifacts made while public count later. Check your plan and the first bill under Settings, Billing.

## Choices for CI after the change

| Choice | For | Against |
|---|---|---|
| **A. Self-hosted runner on its own Proxmox machine** (recommended) | No minute charge, 4 or more CPUs, can also run the VM test | Needs nested virtualization, maintenance and a reviewed workflow change. The runner has root-like power, so keep it away from production. Never attach it while the repository is public |
| B. Move to an organization on GitHub Team | Larger hosted runners, no machine to maintain | Monthly fee and a higher price per minute; repository transfer |
| C. Standard private runners | No setup | Required gates will probably fail; not acceptable alone |
| D. Stay public | Free and working today | Source, history and logs stay visible |

Choice A is a separate machine from the performance host. That one is temporary and must run nothing else.

## What changes when it becomes private

| Item | Effect |
|---|---|
| Source, history, issues, logs and artifacts | Only people you invite can see them |
| Copies already made | Stay out there. Private does not undo an earlier exposure |
| Forks, stars, watchers | None exist, so nothing is lost |
| Branch protection for `main` | [Needs GitHub Pro](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) or higher on a private repository |
| Secret scanning and push protection | On today. GitHub lists them for public repositories and for organizations with a paid license, so expect to lose them. CI keeps its own checks |
| Pull requests, branches and commit numbers | Unchanged |
| Installation on VM106 | The archive holds the full source, so the installer does not need to read the repository. Download the artifact while signed in |
| Qualification machine | Needs a read-only deploy key; see the [procedure](QUALIFICATION-HOST.md#3-get-the-exact-source-and-build-the-images) |
| Development sessions | The Claude GitHub App must keep access to this repository |

## Steps, when you decide

- [ ] All 26 jobs passed, and the candidate and wanted evidence are downloaded
- [ ] Budget set under Settings, Billing
- [ ] Repository Settings, General, Danger Zone, **Change visibility**, **Make private**
- [ ] Check in a signed-out browser that the page is gone
- [ ] Treat the exposed addresses as known, and confirm that the billing server accepts only approved sources ([R1](SECURITY-AUDIT.md#findings-to-act-on))
- [ ] Review the first day of Actions usage

## Artifacts that CI still needs

**Resolved.** Two CI jobs compare new results with seven small artifacts from old runs. GitHub starts deleting the originals on 2027-02-21. All seven were downloaded on 2026-12-28 and matched their recorded size and SHA-256. The copies are now in [`docs/release/retained-artifacts/`](../retained-artifacts/README.md). CI reads those copies and refuses any that is missing or changed. The 13 required jobs no longer download anything from old runs.

| Artifact numbers | Job |
|---|---|
| 14796573071, 14796364310, 14796347060, 14795878462, 14795434717, 15220008578 | `dependency-security` |
| 15450265206 | `Ubuntu 24.04 approved host package` |

The copies contain scan reports, benchmark figures and logs of disposable test machines. They were searched for credentials and private addresses; only `10.0.2.2`, the fixed internal address of the test virtual machines, was found.

Do not delete any old artifact to save storage before its evidence has been checked and kept.

**Limits of this assessment:** GitHub's documentation site was not directly reachable. Rules and prices come from search results limited to GitHub's own pages. The account's plan could not be read.
