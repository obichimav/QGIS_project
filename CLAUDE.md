# QGIS Project — Feather Task Brief Workspace

This repo contains all Feather QGIS spatial analysis projects. Read these instructions at the start of every session.

## Workflow

Every new project follows this pipeline, managed by the `/feather-brief` skill:

1. **Brainstorm** — Spawn Opus 4.7 agent to propose title, AOI, datasets, methodology. Stop for user approval.
2. **Download data** — Programmatic download, validate inputs.
3. **Headless analysis** — Run with QGIS-bundled Python. Every step must have a QGIS GUI equivalent.
4. **QGIS layout** — Build print layout headlessly, export reference images and PDF.
5. **Task brief** — Write HTML Feather Task Brief following the established format.

## Model Rule

- **Opus 4.7** for brainstorming and idea expansion
- **Sonnet 4.6** for all implementation (download, analysis, layout, brief writing)
- Always tell the user which model is active

## Project Structure

Each project lives in its own subfolder: `/Users/cobi/PycharmProjects/QGIS_project/<project_slug>/`

Ask before creating a new folder if there is any chance the work belongs to an existing project.

## Format Update Rule

If the user provides a task brief or instructions that differ from the saved format rules, pause and ask whether to update `~/.claude/commands/feather-brief.md` before continuing.

## Key Files

- Skill: `~/.claude/commands/feather-brief.md` — full workflow and format rules
- Completed projects list: memory file `project_completed_list.md`
- Reference brief (Lanier): `lanier_drought/outputs/lanier_task_brief.html`
- Reference brief (Kerio): `kerio_recharge/outputs/kerio_task_brief.html`
- Drought-specific rules: `~/.claude/commands/qgis-drought-map.md`
