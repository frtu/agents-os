# Skill design templates — skeletons to copy

Files to **copy and fill in**, never to follow as instructions. The rules that say when and how to use each one live in the instruction files in [`../`](../README.md); a template only carries `{placeholders}` and a one-line pointer back to its rules.

| Template | Copy it to | Rules (owner) |
| --- | --- | --- |
| [`skill-factory-two-pass-plan.md`](./skill-factory-two-pass-plan.md) | A temp file **outside** the skills folder (pass 1 of two-pass mode) | [`../skill-factory-two-pass.md`](../skill-factory-two-pass.md) |
| [`script.py`](./script.py) | `{skill}/scripts/{script}.py` | [`../skill-factory-scripts/python.md`](../skill-factory-scripts/python.md) |
| [`entry-point.sh`](./entry-point.sh) | `{skill}/scripts/{skill}.sh` (`chmod +x`) | [`../skill-factory-scripts/bash.md`](../skill-factory-scripts/bash.md), [`../secret-configuration.md`](../secret-configuration.md) for the `.env` block |

## Rules for this folder

- **Templates only.** A file here holds a skeleton plus `{placeholders}`. No process steps, no rationale: those stay in the instruction file that owns them, which links here.
- **One owner each way.** The instruction file explains the rules; the template shows the shape. Don't paste a template back into an instruction file; link to it.
- **Not a skill's output templates.** A skill's own output formats live in that skill's `references/templates/` ([`../output-template.md`](../output-template.md)). This folder only holds skeletons for building skills.
- **Generic.** Same leak rules as any skill file ([`../../AGENTS.md`](../../AGENTS.md) → *No identifying information*).
- Adding a template: put the file here, add a row above, and link it from the instruction file that owns its rules.
