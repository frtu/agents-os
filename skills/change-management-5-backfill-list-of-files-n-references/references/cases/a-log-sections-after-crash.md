# Case A — log sections after a crashed session (backfill by section)

**Shape.** A vault session ingested 14 YouTube transcripts and ran a refactor (feature moves +
new product pages) and died before committing. `git log`'s last commit predated both; the
`wiki/log.md` sections existed with change-context blocks; everything sat uncommitted.

## What was done

1. `log_sections.py --status uncommitted` listed the two uncommitted sections (indexes 27, 28)
   with per-section committed/uncommitted counts.
2. Section 27 (ingest): seeds from its change-context (`Created` list = 15 concept pages +
   1 source page; `Input` = the raw transcript folder). `resolve_files.py` confirmed the 14
   transcripts under `raw/yt-transcripts/` and found no unrelated untracked raw. One commit:
   `feat: ingest yt-elasticsearch-opensearch-course into concepts (modelling + query DSL)`.
3. Section 28 (refactor): seeds = moved files (old paths deleted, new paths created — both
   resolved via `git status` deleted/untracked pairs) + 2 new product pages. One commit:
   `refactor: …`.
4. Final commit staged everything left under `wiki/` (portal.md, log.md, tbd.md, category
   READMEs, docs extensions, AGENTS.md) plus raw files referenced by the moved/created pages'
   `Source links` that were still untracked.

## Lessons

- **The section's change-context block is the file list.** `Created:`/`Updated:`/`Moved:`/
  `Input:` covered ~95% of what belonged in each commit; the rest was portal/log/tbd (final
  commit) and the raw folder behind `Input: raw/… (14)` (expand directory annotations by
  listing the directory).
- **Moved pages appear as both `D` old-path and `??` new-path.** Stage the pair together so
  git records the rename.
- **Check `already committed` before writing the message.** One of the "uncommitted" sections
  had partially landed in a manual `chore` commit; `seeds_committed` told us what remained.
- **Unreferenced raw stays out.** Two new voice memos existed in `raw/transcripts/` that no
  source page cited yet — left uncommitted, reported.
- Commit messages came straight from each section's title/trigger; the temp-file
  (`git commit -F`) avoided quoting the apostrophes in titles.
