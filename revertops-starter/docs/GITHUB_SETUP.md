# Repository owner setup

1. Create https://github.com/new with name `revertops`, initially private (publish after reviewing secrets and course requirements), no auto README/gitignore/license if using starter. Invite actual group members in Settings → Collaborators. Never upload the proposal with personal information into public repo unless team approves; keep academic proposal in shared private Drive.
2. Extract starter, open folder in VS Code terminal. If no git repository exists:

```sh
git init -b main
git add .
git commit -m "chore: initialize RevertOps project scaffold"
git remote add origin https://github.com/YOUR-USERNAME/revertops.git
git push -u origin main
git switch -c develop
git push -u origin develop
```

3. Use GitHub Projects → New project (board), add Backlog/Ready/In progress/Review/Done statuses; create issues from docs/BACKLOG.md and assign actual owners. Set default branch to develop if desired; protect main/develop with required PR review and CI checks where plan supports it (private Free repositories may not support branch protection). Otherwise enforce review manually. Configure Jenkins only after repo and dependencies are ready.
4. Teammates: `git clone <actual-repo-url>`; `git switch develop`; `git pull`; `git switch -c feature/RO-02-lab` (use your own issue). Push branch, open PR to develop. Never commit `.env` or device snapshots.
5. Before final submission, confirm all contributors agree to public visibility, remove sensitive history if necessary, then publish the repository and add URL to report and video description. Verify logged-out access. Optional GitHub CLI creation (authenticated): `gh repo create revertops --private --source=. --remote=origin --push` instead of manually creating remote.
