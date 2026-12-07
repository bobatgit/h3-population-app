# gstack

Use the `/browse` skill from gstack for all web browsing. Never use `mcp__claude-in-chrome__*` tools.

Available gstack skills: /office-hours, /plan-ceo-review, /plan-eng-review, /plan-design-review, /design-consultation, /review, /ship, /land-and-deploy, /canary, /benchmark, /browse, /qa, /qa-only, /design-review, /setup-browser-cookies, /setup-deploy, /retro, /investigate, /document-release, /codex, /careful, /freeze, /guard, /unfreeze, /gstack-upgrade

If gstack skills aren't working, run `cd ~/.claude/skills/gstack && ./setup` to build the binary and register skills.

# Project notes

This is a solo project with no teammates. gstack is installed globally at `~/.claude/skills/gstack` and is private — it is not committed to the repo. GitHub holds only the application code. The `.claude/` directory is gitignored.

## Design System

Always read `DESIGN.md` before making any visual or UI decisions.
All font choices, colors, spacing, border-radius, and aesthetic direction are defined there.
Do not deviate without explicit user approval.

Key rules at a glance:
- Accent color is `#0d9488` (teal) — not `#4CAF50` (old Material green)
- Panel background is `#f7f8fa` — not pure white `#ffffff`
- Data identifiers (H3 indices, region names, stat values) use system monospace: `'Menlo', 'Monaco', 'Cascadia Code', 'Consolas', monospace`
- UI controls (labels, buttons, body text) use system sans: `-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif`
- Tier heat scale (`#f0c080` / `#d06020` / `#8b1a1a`) is correct and must not be changed
- Region colors follow `REGION_COLORS` palette in DESIGN.md
- In QA mode, flag any code that doesn't match DESIGN.md

## Working agreement

Every unit of work starts as a GitHub issue - BUG, DEFECT or FEATURE. Read `AGENTS.md` before starting any task.

Use local installs only: `.venv/Scripts/python.exe`. Never install packages into the system interpreter.

