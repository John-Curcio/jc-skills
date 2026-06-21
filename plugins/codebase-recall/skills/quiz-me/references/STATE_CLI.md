# State CLI Reference

The helper stores and schedules items but does not inspect source or judge answers.

## Load context

Request more candidates than the session needs:

```bash
python "$SKILL_DIR/scripts/quiz_state.py" context \
  --store "$QUIZ_STORE" --limit 10
```

The result includes due items, recent sessions, and recent misses. Deduplicate by item ID when a miss also appears in the due list.

## Create or refresh a target

`--target` is the stable semantic identity. Do not include mutable answer text in it.

```bash
python "$SKILL_DIR/scripts/quiz_state.py" upsert \
  --store "$QUIZ_STORE" \
  --target "auth: OAuth token refresh ownership" \
  --prompt "Which module owns OAuth token refresh? [path]" \
  --answer "auth/token_refresh.py" \
  --source "auth/token_refresh.py:refresh_access_token" \
  --tags "auth,ownership" \
  --verified-at "$QUIZ_REV"
```

Run `upsert` immediately before displaying a new question and capture the returned ID.

## Record an answer

```bash
python "$SKILL_DIR/scripts/quiz_state.py" review \
  --store "$QUIZ_STORE" \
  --id q_abc123 --result good \
  --user-answer "auth/token_refresh.py" \
  --correction "Correct. Token refresh is separate from callback handling."
```

Do not run `review` for `skip` or for a defective item.

## Revalidate or rewrite

Refresh only the revision when the source blob changed but the fact did not:

```bash
python "$SKILL_DIR/scripts/quiz_state.py" update \
  --store "$QUIZ_STORE" --id q_abc123 \
  --verified-at "$QUIZ_REV"
```

Rewrite and requeue when the expected retrieval materially changed:

```bash
python "$SKILL_DIR/scripts/quiz_state.py" update \
  --store "$QUIZ_STORE" --id q_abc123 \
  --prompt "Which component refreshes an expired OAuth token? [symbol]" \
  --answer "refresh_access_token" \
  --source "auth/token_refresh.py:refresh_access_token" \
  --verified-at "$QUIZ_REV" --requeue
```

## Retire

```bash
python "$SKILL_DIR/scripts/quiz_state.py" retire \
  --store "$QUIZ_STORE" --id q_abc123 \
  --reason "Behavior was removed."
```

## Log the session

Counts must sum to `asked`:

```bash
python "$SKILL_DIR/scripts/quiz_state.py" log-session \
  --store "$QUIZ_STORE" --focus "auth" \
  --asked 3 --correct 2 --partial 0 --missed 1 --skipped 0 \
  --git-head "$QUIZ_REV" \
  --notes "Token refresh ownership was corrected."
```
