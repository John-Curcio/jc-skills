# Codex Skills

Reusable Codex skills packaged as installable plugins.

## Plugins

### Codebase Recall

`codebase-recall` contains `quiz-me`, a source-backed retrieval-practice skill for keeping up with a codebase. It quizzes the frozen checked-in revision by default, ignores work-in-progress files unless explicitly requested, and keeps quiz state local.

## Install Locally

From this checkout:

```bash
codex plugin marketplace add .
```

Then open `/plugins`, choose the `Codex Skills` marketplace, and install `Codebase Recall`.

## Install From GitHub

After this repository is published:

```bash
codex plugin marketplace add OWNER/codex-skills
```

Use `OWNER/codex-skills --ref v0.1.0` if you want to pin a tagged release.

## Development

Validate the plugin:

```bash
CODEX_HOME="${CODEX_HOME:-$HOME/.codex}"
python "$CODEX_HOME/skills/.system/plugin-creator/scripts/validate_plugin.py" plugins/codebase-recall
python "$CODEX_HOME/skills/.system/skill-creator/scripts/quick_validate.py" plugins/codebase-recall/skills/quiz-me
python plugins/codebase-recall/skills/quiz-me/scripts/quiz_state.py context --store /tmp/quiz-me-smoke --limit 1
```

Run tests when `pytest` is installed:

```bash
python -m pytest plugins/codebase-recall/skills/quiz-me/tests/test_quiz_state.py
```

## Privacy

The `quiz-me` skill reads local repository source and Git metadata. By default it stores quiz state under the target repository's Git directory at `$GIT_DIR/quiz-me`; it does not send repository contents anywhere by itself.
