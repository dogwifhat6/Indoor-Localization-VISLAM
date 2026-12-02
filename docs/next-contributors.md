# Remaining team handoff

Repository — [dogwifhat6/Scooty-Diva-trajectory](https://github.com/dogwifhat6/Scooty-Diva-trajectory)

Shivam Thanki (@ThankiShivam) is Person 1 and owns the first capture/data PR. A minimal scaffold establishes main. Person 2 starts after the capture/data PR merges. Person 3 starts after Person 2's PR merges. Each person creates four issues, applies one patch, provides verification evidence and asks the next person to review.

| Owner | Patch | Branch | Reviewer |
| --- | --- | --- | --- |
| Person 2 | 02-estimation.patch | feature/estimation | Person 3 |
| Person 3 | 03-dashboard.patch | feature/dashboard | Shivam Thanki |

The attached patches are tailored to this repository and include the appropriate README update at each stage. Keep them outside your clone. Repository collaborators must accept their invitation before pushing. Use your own Git identity, inspect it with git config user.name and git config user.email, and record your actual work in the PR.

## Four issues per teammate

On GitHub select Issues, New issue. For Person 2 use docs/issues/P2-1.md through P2-4.md. For Person 3 use P3-1.md through P3-4.md. Copy each heading as its title and the remaining text as its body. Assign yourself and record the four actual issue numbers. These issue drafts are also included in this handoff ZIP. The numbers need not be consecutive.

In your PR use the supplied P2.md or P3.md template and replace all four ISSUE placeholders. Use one closing line per issue, such as Closes #12. Target main. Attach your test results and relevant metrics or screenshots. A teammate reviews the changes and reproduces the checks, then approves. A collaborator selects Squash and merge after review. Confirm all four linked issues close and tell the next teammate to update main.

Run the commands one at a time and resolve failures before proceeding. The instructions use macOS/Linux shells. On Windows Git Bash, use py -3.11 in place of python3.11 and source .venv/Scripts/activate to activate Python.

## Apply, verify, and submit each patch

Every teammate clones the same repository once. Keep the supplied `patches/` directory outside the clone. Start each turn only after the previous PR is merged.

```sh
git clone https://github.com/dogwifhat6/Scooty-Diva-trajectory.git
cd Scooty-Diva-trajectory
git switch main
git pull --ff-only origin main
```

```sh
git switch main
git pull --ff-only origin main
git switch -c feature/estimation
git apply --check /absolute/path/to/patches/02-estimation.patch
git apply /absolute/path/to/patches/02-estimation.patch
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
python -m unittest discover -s tests -v
vislam generate runs/stage2-recording
vislam process runs/stage2-recording runs/stage2-result
python scripts/check_result.py runs/stage2-result/results.json
git diff --check
git add .
git commit -m "Integrate estimators, mapping and quantitative evaluation"
git push -u origin feature/estimation
```

For the remaining two estimator acceptance checks, run the following commands before opening the PR.

```sh
vislam generate runs/stage2-revisit --variant revisit
vislam process runs/stage2-revisit runs/stage2-relocalized --estimators E1 M --mode saved --saved-map runs/stage2-result/map.json
vislam process runs/stage2-recording runs/stage2-openvins --estimators E0 E1 --odometry examples/openvins-synthetic.tum
```

Open the PR into `main` with `docs/pull-requests/P2.md`, actual issue references, command output and Person 3 as reviewer. Merge it. Person 3 updates their own clone and starts patch 3. Use fresh output directory names if repeating checks.

```sh
git switch main
git pull --ff-only origin main
git switch -c feature/dashboard
git apply --check /absolute/path/to/patches/03-dashboard.patch
git apply /absolute/path/to/patches/03-dashboard.patch
docker compose up --build --wait dashboard
docker compose run --rm --entrypoint python dashboard -m unittest discover -s tests -v
docker compose run --rm dashboard demo /data/pr3-check
docker compose run --rm --entrypoint python dashboard scripts/check_result.py /data/pr3-check/result/results.json
git diff --check
git add .
git commit -m "Add replay dashboard, recoverable jobs and local deployment"
git push -u origin feature/dashboard
```

Open the dashboard at `http://127.0.0.1:8080/`. Run the demo, reload while it processes, inspect the map and evaluation, test the replay controls, and download metrics. Open the generated HTML directly in a browser. Include desktop and phone-width screenshots in the PR, copy `docs/pull-requests/P3.md`, replace issue references, and request Person 1's review. Merge after the checks pass.

GitHub closes linked issues on merging into its default branch when the PR description contains a closing keyword for each issue, for example `Closes #12`. Keep `main` as the default branch. [GitHub issue linking](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue)

## If a patch fails

Check `git status` and confirm that you started from the latest merged `main` and chose the next patch. An application failure usually means the starter differs, an earlier patch is missing, or the patch was already applied. Keep existing work, inspect the conflict with the reviewer, and use `git apply --check` again after resolving it. The completed `project/` is a reference for comparison. After the three PRs merge, make future changes directly on feature branches from `main`.

## Publish the progress checkpoint

After PR 3 merges, tag the verified commit as `v0.2.0-synthetic` and create a GitHub pre-release if desired. Attach `release-assets/vislam-demo.html` and `vislam-metrics.csv`. Include the exact commit and verification commands in the release description. Check that the documented metrics match the attached CSV. Raw phone recordings, local environments, credentials, build caches and signing keys belong outside the source history. Real-phone testing remains a separate milestone.
