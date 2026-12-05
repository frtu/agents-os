# Conversation digest → skill design brief

*Use for: the design brief the agent writes after reading one or more past
conversations, before creating the skill. Pairs with the skill-factory rules
(`skills/_references_/skill-factory.md`) — this brief feeds its step 1–3.*

Fill every section from the digest evidence; where the evidence is missing, ask
the user instead of guessing (see the Questions section).

---

## 1. What the user asked for

[Verbatim user prompts from `user_prompts` (the real wording, not a paraphrase),
most recent first. Mark which one is the skill-triggering request.]

## 2. What the agent actually did

[The plan and its final state from `plan_steps` (status-tagged); the work
sequence from `narrative` + `tool_counts` (e.g. "23 reads, 11 writes, 27 bash
runs"); the concrete artifacts from `files_touched`. 5–10 lines.]

## 3. What was deterministic vs judgement

| Step in the conversation | Deterministic (→ script) | Judgement (→ SKILL.md prose) |
| --- | --- | --- |
| [step] | [yes/no + what the script would do] | [what the agent decided] |

## 4. Proposed skill

| Field | Value |
| --- | --- |
| Name | [kebab-case, follows the library naming table] |
| One-line job | [what it takes in, what it produces] |
| Trigger phrases | ["…" (quoted, from the user's own words)] |
| Neighbours | [existing skills it must be distinguished from, and how] |
| Scripts | [entry point + utils, or "none — pure prose skill"] |
| Templates/config | [templates the output needs, config data, or "none"] |
| Evals | [what an eval would feed in and check — see evals/README.md] |

## 5. Open questions

[Only questions whose answer changes the skill's design. Each names the
evidence that was missing. If none: "none — proceed".]

## 6. Source sessions

| Backend | Session id | Title | Prompt count |
| --- | --- | --- | --- |
| [opencode/claude] | [id] | [title] | [n] |
