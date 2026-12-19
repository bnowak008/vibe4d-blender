<!-- open-agent:generated -->
# Conventions

- Runtime: **Bun** (`bun`, `bun test`, `bun run <script>`) unless the project clearly uses something else.
- Package LLM docs (on-demand): `.agent/.data/docs/packages/` — `read_file` INDEX.md; for an API, `grep_search` TOC.md or `read_file` LINKS.json, then `web_fetch` that page. Open only when the task uses that package.
