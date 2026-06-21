# Checked-In Source Rules

Use these rules for every Git-backed quiz session.

## Freeze the source

Resolve once at session start:

```bash
REPO_ROOT="$(git rev-parse --show-toplevel)"
QUIZ_REV="$(git rev-parse --verify 'HEAD^{commit}')"
GIT_DIR="$(git rev-parse --absolute-git-dir)"
QUIZ_STORE="$GIT_DIR/quiz-me"
```

Use the exact `QUIZ_REV` for all source reads and validation. Do not follow a moving symbolic `HEAD` during the session.

## Safe reads

Use explicit Git-object commands:

```bash
git -C "$REPO_ROOT" ls-tree -r --name-only "$QUIZ_REV"
git -C "$REPO_ROOT" show "$QUIZ_REV:<path>"
git -C "$REPO_ROOT" grep -n -I -e '<pattern>' "$QUIZ_REV" --
git -C "$REPO_ROOT" log --oneline --first-parent "$QUIZ_REV"
git -C "$REPO_ROOT" diff "$BASE_REV" "$QUIZ_REV" -- <paths...>
```

A two-commit diff is committed material. Bare `git diff`, `git diff HEAD`, and `git diff --cached` observe the worktree or index and are not allowed in checked-in mode.

Do not use ordinary filesystem reads or searches as source evidence because they observe local files. If broad inspection is much easier with normal tools, extract a snapshot outside the repository:

```bash
SNAPSHOT_DIR="$(mktemp -d)"
git -C "$REPO_ROOT" archive "$QUIZ_REV" | tar -x -C "$SNAPSHOT_DIR"
```

Use that snapshot only for reading and remove it after the session. `git archive` does not include submodule contents; treat a submodule as a separate repository at the commit pinned by the superproject when it matters.

## Recent committed material

Read recent sessions from `context`. Let `LAST_HEAD` be the newest logged `git_head` that names a local commit.

- When `LAST_HEAD` is an ancestor of `QUIZ_REV`, inspect `LAST_HEAD` versus `QUIZ_REV` with explicit commit endpoints.
- When it equals `QUIZ_REV`, there is no new committed range; use a bounded recent history only if a new target is still needed.
- When it is missing or unrelated, inspect a bounded first-parent window such as the latest 10 commits ending at `QUIZ_REV`.
- When the range is large, choose the single highest-value understanding target. Do not claim comprehensive coverage.

Commit messages are navigation hints, not sufficient evidence. Validate the resulting fact in the committed source or tests at `QUIZ_REV`.

## Revalidate stored items

For an item with primary source path `P` and stored revision `V`:

1. If `V == QUIZ_REV`, ask it without rereading.
2. If `V` is available and the blob for `P` is identical at both revisions, update only `verified_at_head`; do not rewrite or requeue.
3. If the blob changed, inspect `QUIZ_REV:P` and then:
   - refresh `verified_at_head` when the target and answer remain true
   - update and requeue when the answer or prompt materially changed
   - split the item when it contains more than one retrievable fact
   - retire it when the target is obsolete or no longer useful
4. If the path disappeared, check committed rename/history evidence before retiring.
5. If revisions are unrelated or the old object is unavailable, validate from the current committed tree. Do not retire solely because branches differ.

If the user disputes an answer, re-open the source at `QUIZ_REV` before grading. A bad item produces no miss.

## Execution and mutation

Do not fetch or mutate refs, index, or worktree. Do not run tests or programs from the working tree as evidence for committed behavior. Static source is normally enough. When execution is essential, use an isolated snapshot at `QUIZ_REV` and avoid commands that can alter the repository or external systems.

## WIP mode

Enter WIP mode only at the user's request. State the mode once. Local files may then be used, but do not persist new WIP-derived items by default because they may describe transient behavior.
