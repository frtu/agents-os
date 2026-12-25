## README index convention

Every non-empty folder under `wiki/product/{area}/` and `wiki/projects/{project}/` has a `README.md`: a short intro saying what the folder covers, then an index of its pages (wikilink + one-line summary) and subfolders. The workspace `README.md` lists every one of them in two sections, `## {{PRODUCT_HEADING}}` and `## {{PROJECTS_HEADING}}` (folder · README link · what it covers).

- Creating the first page of a new area or project folder → refresh the READMEs (`/second-brain` → *Refresh READMEs*) so the folder gets its README and the workspace index picks it up.
- A README starting with the `second-brain:readme generated` marker is regenerated on refresh; only its title and intro are kept, so edit those. A README without the marker is hand-written and is never overwritten.
- READMEs are folder indexes, not wiki pages: no frontmatter, no `sources/` provenance.
