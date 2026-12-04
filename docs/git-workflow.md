# Git workflow and command reference

You run all Git yourself. Look here first, then `git help <command>` or `tldr git-<command>`.
Ask Claude only when you paste an actual error.

## The mental model (read once)

Git keeps your work in four places. Most commands just move changes between them:

```
working directory  --git add-->  staging area  --git commit-->  local repo  --git push-->  GitHub
   (your files)                  (next commit)                  (history)                (remote)
                                                                          <--git pull--
```

- A **commit** is a saved snapshot with a message. Each one has an ID (hash) like `a1b2c3d`.
- A **branch** is a movable name pointing at a commit. `main` is one branch; `m1-facility-world` is another.
- `HEAD` means "where I am now", normally the tip of your current branch.
- `origin` is the default name for your GitHub copy.

## One-time setup

| Command | What it does |
|---|---|
| `git config --global user.name "Tahnoon Almazrouei"` | Name stamped on every commit |
| `git config --global user.email "you@example.com"` | Email on every commit; use the one on your GitHub account |
| `git config --global init.defaultBranch main` | New repos start on `main` |
| `git config --global pull.rebase true` | `git pull` replays your commits on top of the remote instead of creating merge commits |
| `ssh-keygen -t ed25519 -C "you@example.com"` | Creates an SSH key so GitHub trusts this laptop without a password |
| `cat ~/.ssh/id_ed25519.pub` | Prints the public key; paste it into GitHub → Settings → SSH and GPG keys |
| `ssh -T git@github.com` | Tests the key; should greet you by username |
| `sudo apt install gh && gh auth login` | GitHub CLI, used to open pull requests from the terminal |

## Starting the repo (once)

| Command | What it does |
|---|---|
| `git init` | Turns the current folder into a Git repo (creates the hidden `.git/` folder) |
| `git add .` | Stages every changed file in this folder and below (respects `.gitignore`) |
| `git commit -m "chore: initial M0 skeleton"` | Saves the staged snapshot with a message |
| `git remote add origin git@github.com:<user>/comm-aware-inspection.git` | Tells Git where your GitHub copy lives |
| `git push -u origin main` | Uploads `main`; `-u` remembers the link so later you just type `git push` |

## The loop you repeat for every milestone or task

```bash
git switch main && git pull                 # 1. start from the latest main
git switch -c m1-facility-world             # 2. new branch for this task
# ... edit, build, test ...
git status                                  # 3. what changed?
git diff                                    # 4. read your own changes line by line
git add src/cai_bringup/                    # 5. stage only what belongs in this commit
git commit -m "feat(bringup): seeded debris placement"   # 6. save it
git push -u origin m1-facility-world        # 7. upload the branch (first push of a branch)
gh pr create --fill                         # 8. open a pull request
gh pr checks                                # 9. wait for CI to pass
gh pr merge --squash --delete-branch        # 10. merge into main, delete the branch
git switch main && git pull                 # 11. bring the merged result down
```

Commit often in steps 3–6 (small, one logical change each). Push whenever you want a backup.

## Looking around

| Command | What it does |
|---|---|
| `git status` | Changed, staged, and untracked files, plus the current branch. Run it constantly |
| `git diff` | Unstaged changes, line by line |
| `git diff --staged` | What will go into the next commit |
| `git log --oneline --graph --all` | Compact history of all branches as a tree |
| `git log -p path/to/file` | Every change ever made to one file |
| `git show <hash>` | One commit's message and changes |
| `git blame path/to/file` | Who last changed each line, and in which commit |
| `git branch -a` | All local and remote branches |

## Branches

| Command | What it does |
|---|---|
| `git switch <branch>` | Move to an existing branch |
| `git switch -c <branch>` | Create a branch here and move to it |
| `git branch -d <branch>` | Delete a merged local branch (`-D` forces; careful) |
| `git merge <branch>` | Bring another branch's commits into the current one |
| `git rebase main` | Replay your branch's commits on top of the latest `main` (cleaner history) |

## Undoing things (from safest to most dangerous)

| Situation | Command | Effect |
|---|---|---|
| Unstage a file, keep the edits | `git restore --staged <file>` | File leaves the staging area |
| Throw away edits to a file | `git restore <file>` | **Edits are lost** |
| Fix the last commit's message or add a forgotten file | `git add <file>` then `git commit --amend` | Rewrites the last commit; only before pushing |
| Undo a pushed commit safely | `git revert <hash>` | Adds a new commit that reverses it; history stays intact |
| Park unfinished work to switch branches | `git stash` / `git stash pop` | Saves edits aside / brings them back |
| Go back N commits, keep the changes as edits | `git reset --soft HEAD~1` | Local only; never on pushed commits |
| Go back, **delete** the changes | `git reset --hard HEAD~1` | **Destructive.** Only if you are sure |
| "I lost a commit" | `git reflog` | Lists everywhere `HEAD` has been; recover with `git switch -c rescue <hash>` |

Rule: never rewrite history (`--amend`, `reset`, `rebase`) on commits already pushed to `main`.

## Syncing

| Command | What it does |
|---|---|
| `git fetch` | Downloads remote changes but does not touch your files |
| `git pull` | `fetch` plus integrate into your current branch |
| `git push` | Uploads your commits |

## Merge conflicts

When Git cannot combine two changes to the same lines, the file contains:

```
<<<<<<< HEAD
your version
=======
their version
>>>>>>> other-branch
```

Edit the file to the correct final text, delete the three marker lines, then `git add <file>` and
`git commit` (or `git rebase --continue` during a rebase). `git merge --abort` or
`git rebase --abort` returns to before you started.

## Commit messages (Conventional Commits)

`type(scope): what changed`. Types: `feat` new behaviour, `fix` bug fix, `test`, `docs`, `refactor`
(no behaviour change), `chore` (tooling, setup), `ci`. Scopes here: `relay`, `interfaces`, `bringup`,
`decision`, `eval`, `agent`, `adr`.

Examples: `feat(relay): drop messages sent during blackout` · `test(relay): cover duplicate rate` ·
`docs(adr): accept 0004 message identity`.

## Milestone tags

| Command | What it does |
|---|---|
| `git tag -a m0 -m "M0: environment and skeleton"` | Marks the current commit as milestone M0 |
| `git push origin --tags` | Uploads tags; GitHub shows them under Releases/Tags |
| `git switch --detach m0` | Look at the project exactly as it was at M0 |

## Practice without risk

- **learngitbranching.js.org**: visual, interactive; do "Main" levels 1–8 and "Remote" 1–6 (about 2 hours).
- **Pro Git** (git-scm.com/book, free): chapters 2 and 3 cover everything above.
- Make a throwaway repo in `/tmp` and try every "Undoing" row on purpose.
