# Recovering offline CI checks

Public. This guide covers GitHub Actions failures that prevent checks from
starting. Keep live model testing off and preserve branch protection throughout.
The five required checks are `python (ubuntu-latest)`,
`python (windows-latest)`, `tex`, `ocr`, and `office`. The additional
`offline-image` job validates the portable environment.

## Establish the current state

Run these read-only commands from an authenticated GitHub CLI session. Replace
`NUMBER` with the PR number. Record the head and base commits before any merge.

```text
gh pr view NUMBER --repo RadhiantAi/paper-orchestra --json state,headRefOid,baseRefOid,mergeStateStatus,statusCheckRollup
gh pr checks NUMBER --repo RadhiantAi/paper-orchestra --required
gh api repos/RadhiantAi/paper-orchestra/actions/permissions
gh api repos/RadhiantAi/paper-orchestra/actions/workflows/offline-tests.yml
gh api repos/RadhiantAi/paper-orchestra/branches/main/protection/required_status_checks
```

An enabled repository setting and an active workflow do not prove that runs can
start. Inspect the repository's **Actions** page when dispatch returns HTTP 422
or no runs appear after a push or PR event.

## Fork workflows disabled by GitHub

On 4 December 2026, this fork showed **Workflows on this fork have been disabled**
while the API still reported `enabled: true` and workflow state `active`.
GitHub's page explained that the suspension reduced unnecessary fork compute.

With repository-owner authority:

1. Open the repository's **Actions** page.
2. Inspect the workflow directory and confirm the expected offline workflows.
3. If the fork suspension notice offers **I understand my workflows, go ahead
   and re-enable them**, use it and verify **Actions Enabled**.
4. Dispatch **Offline validation** against the intended PR branch:

   ```text
   gh workflow run offline-tests.yml --repo RadhiantAi/paper-orchestra --ref BRANCH
   ```

Do not substitute broader token permissions or weaker branch protection. If the
page reports an account restriction, offers no recovery control, or requests
support review, follow that route. A different account or repository is not a
workaround for such a restriction.

## Successful run, but PR checks still absent

Confirm that the run's head SHA equals the PR head SHA. A successful manual run
can exist on that commit while the PR still reports no required checks.

If the PR was opened while workflows were suspended, an authorised maintainer
can close and immediately reopen the same PR to trigger its normal
`pull_request` workflow. This changes PR state and can notify subscribers; do it
only as part of an authorised recovery. Preserve its branch and commits. Check
that reopening succeeded, then wait for the newly associated checks. Do not use
an administrative merge override or manufacture successful status records.

## Stop conditions and merge verification

- A failed job requires its error to be resolved and the affected checks rerun.
- Pending, cancelled, skipped or absent required jobs are not passes.
- A changed head or base invalidates the previous merge decision. Recheck both.
- Wait until all required checks pass and GitHub reports the PR ready to merge.
- Merge only with user authority and an expected-head guard, for example
  `gh pr merge NUMBER --repo RadhiantAi/paper-orchestra --merge --match-head-commit HEAD_SHA`.
- Verify the merged commit and the automatic `main` run. Keep the run links with
  the PR validation notes. Local test evidence remains useful but does not replace
  required GitHub checks.

If Actions remains unavailable, use the [offline runner](offline-validation.md)
to continue local validation and leave the PR open. Do not call that a CI pass.

## References

Accessed 4 December 2026:

- [GitHub Actions repository settings](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository)
- [Enabling and disabling workflows](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows)
- Verified recovery and checks: [PR #10](https://github.com/RadhiantAi/paper-orchestra/pull/10),
  [PR run](https://github.com/RadhiantAi/paper-orchestra/actions/runs/47391449207),
  [merged main run](https://github.com/RadhiantAi/paper-orchestra/actions/runs/47392136980).
