# {{TITLE}}

{{DESCRIPTION}}

## Getting started

```bash
uv sync --extra dev
uv run {{PROJECT_NAME}}
uv run --extra dev pytest
```

## Layout

```text
{{PACKAGE}}/                  # application package
tests/                       # pytest suite
memory/constitution.md       # governing principles (the compliance gate)
specs/                       # spec kit: spec → plan → tasks
AGENTS.md                    # agent guidance (CLAUDE.md imports it)
```
