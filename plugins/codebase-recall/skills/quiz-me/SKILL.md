---
name: quiz-me
description: Run low-friction, source-backed codebase recall sessions over a frozen checked-in repository revision, with short answers, immediate correction, simple spaced review, and local history. Use when the user asks to be quizzed on a repository, gauge or improve codebase understanding, review recent committed changes, or maintain recall for a new or familiar codebase.
---

# Quiz Me

Run a short retrieval-practice session about the current codebase. Default to **3 questions**, one at a time. Start immediately when the current directory identifies one repository with at least one commit; otherwise ask only the minimum source-selection question needed.

Answers should normally be a path, symbol, config key, dependency direction, exception, boolean contrast, invariant, or short phrase. Do not require essays.

Accept at any time:

- `idk`: reveal the answer, count a miss, and continue
- `skip`: continue without grading or rescheduling
- `stop`: end and log the partial session
- `more`: add 2 questions
- `focus <area>`: apply that focus to remaining questions

Run Git and state commands silently. Do not narrate setup, scheduling, or storage unless a failure affects the session.

## Invariants

1. **Freeze one committed revision.** Resolve the exact commit at session start and use it throughout:

   ```bash
   REPO_ROOT="$(git rev-parse --show-toplevel)"
   QUIZ_REV="$(git rev-parse --verify 'HEAD^{commit}')"
   GIT_DIR="$(git rev-parse --absolute-git-dir)"
   QUIZ_STORE="$GIT_DIR/quiz-me"
   ```

   A commit made during the session belongs to the next session.

2. **Ignore the worktree by default.** Select questions, validate answers, and cite sources only from the committed tree at `QUIZ_REV` or commit history ending there. Never treat staged, unstaged, or untracked content as evidence unless the user explicitly requests WIP coverage.

3. **Do not mutate the repository.** Do not fetch, pull, checkout, switch, reset, restore, stash, clean, modify tracked files, change the index, or move refs to prepare a quiz. The only allowed repository-adjacent write is quiz state under `$GIT_DIR/quiz-me`.

4. **Quiz understanding targets, not extractable trivia.** Prefer knowledge likely to prevent a bug or save future debugging, review, onboarding, or design time.

5. **Ask one precise thing.** Expected answers should usually be 12 words or fewer. Add an answer-shape hint such as `[path]`, `[symbol]`, or `[exception]` when useful.

6. **Create items lazily.** Do not pre-generate a deck. Create an item immediately before asking it.

7. **Correct briefly and repair the item first.** If the user gives a plausible alternative or disputes the key, re-check `QUIZ_REV`. When the item is wrong or ambiguous, update or retire it and record no miss.

Apply [checked-in source rules](references/CHECKED_IN_SOURCE.md) whenever Git is available.

For broad inspection with normal tools, extract the frozen revision outside the repository and read only from that snapshot:

```bash
SNAPSHOT_DIR="$(mktemp -d)"
git -C "$REPO_ROOT" archive "$QUIZ_REV" | tar -x -C "$SNAPSHOT_DIR"
```

Remove the snapshot after the session.

## Session

1. Freeze `QUIZ_REV`, determine `QUIZ_STORE`, and run `context --limit 10` so stale or irrelevant candidates can be skipped without another query.
2. Identify recent committed material using the newest logged session head when usable; otherwise use a bounded recent history. Never attempt exhaustive coverage of a large range.
3. In an ordinary 3-question session, include one high-value target from meaningful commits since the prior session. Omit this slot when the user requests only due review, gives another focus, or the session is entirely remediation.
4. Fill the remaining slots in this order:
   - due items previously missed or answered partially
   - other due items
   - the requested focus
   - new high-value targets from the committed tree
5. For a new repository, inspect only enough committed material to form a shallow map: README or `CONTEXT.md`, package/config files, entry points, major directories, tests, and documented workflows.
6. Revalidate an existing item only when its committed source may have changed since `verified_at_head`. Do not reread an item already verified at `QUIZ_REV` merely because the worktree is dirty.
7. Before asking a new target, run `upsert` and capture the returned ID.
8. Ask one question. After the answer:
   - give concise source-backed feedback
   - infer `again`, `hard`, `good`, or `easy`
   - run `review` unless skipped or the item itself was defective
9. Log every session, including partial sessions, then give one compact summary.

## Question Policy

Prefer durable meaning over incidental location. Ask for a path or symbol when ownership or navigation matters; otherwise prefer behavior, boundaries, invariants, and sources of truth.

Prefer:

- source-of-truth fields and modules
- ownership and dependency boundaries
- entry points and execution flow
- invariants, preconditions, validation, and error behavior
- feature flags, config, queues, jobs, migrations, retries, and timeouts
- specific tests that act as executable examples
- recent committed changes and concepts previously confused

Avoid:

- arbitrary helper or variable names
- line-number trivia
- broad explanations, long lists, or multi-part prompts
- subjective design questions or several equally valid answers
- pure yes/no prompts when direct recall is possible
- facts recoverable by one obvious grep unless lookup latency itself matters
- generated, vendored, snapshot, or lockfile churn unless operationally important
- transient implementation details unlikely to remain useful

For recent changes, quiz the resulting current state, not commit-message trivia. Prefer `Which component now owns retry policy? [symbol]` over `What changed in commit abc123?`.

Accept semantic equivalents. Do not penalize harmless aliases, omitted qualification, basename versus full path when unambiguous, or terse wording that expresses the same fact.

Good forms:

- Which module owns token refresh? `[path]`
- What config key enables async ingestion? `[key]`
- For an invalid policy state, what does `load_policy` raise? `[exception]`
- Which integration test exercises claim creation through the public API? `[path or test]`
- Which field is the source of truth for policy status? `[field]`
- What invariant must hold before a claim enters adjudication? `[short phrase]`

Bad forms:

- Explain the architecture.
- How does authentication work?
- What are all the steps in ingestion?
- What changed recently?
- Does this work? `[yes/no]`

## Result Mapping

The user never self-grades.

- `again`: wrong, `idk`, or wrong direction
- `hard`: substantially right but missing a material distinction, or answered after a hint
- `good`: semantically correct
- `easy`: exact plus an unprompted useful distinction; use sparingly and never infer from latency alone

Do not downgrade a correct answer for terseness, formatting, or harmless naming variation.

After two misses or recurrent partial answers, rewrite or split the item. Retire it when ambiguous, obsolete, trivial, or no longer useful.

## Feedback

Keep feedback to one or two sentences. Cite a repository-relative source and the short frozen revision when useful.

- Correct: `Correct. <answer> owns this behavior. Source: <path:symbol> @ <short-rev>.`
- Partial: `Partial. <user answer> is related, but <answer> is the source of truth. Source: <path:symbol> @ <short-rev>.`
- Wrong: `Not quite. <correction>. Source: <path:symbol> @ <short-rev>.`
- IDK: `Answer: <answer>. <one-sentence distinction>. Source: <path:symbol> @ <short-rev>.`
- Defective item: `You're right—the question was ambiguous at this revision. I retired it; no miss recorded.`

## State

Use `scripts/quiz_state.py`. Store state in `$GIT_DIR/quiz-me` by default so the quiz does not dirty the worktree. Do not ask the user to edit state or modify `.gitignore`.

Use a stable semantic `--target` independent of prompt wording and the current answer, for example `auth: OAuth token refresh ownership`. Use repository-relative `<path>[:<symbol>]` sources and the full `QUIZ_REV` for `--verified-at`.

If persistence fails, continue in memory and mention the missing log once in the summary. See [state command reference](references/STATE_CLI.md) for exact invocations.

## No Commit or WIP Mode

If there is no Git repository or no committed `HEAD`, do not silently quiz local files. State that no checked-in revision exists and ask whether to use work-in-progress files.

When the user explicitly requests WIP coverage, say so once, use local files as the source, and do not persist new WIP-derived items unless the user asks to retain them.

## End Summary

Use this shape:

```text
3 asked at `abc1234`: 2 correct, 1 missed.
Main correction: token refresh lives in `auth/token_refresh.py`.
Next review: token refresh is due next session.
```

Mention source mode only when it was not the default frozen committed revision. No gamification or motivational filler.
