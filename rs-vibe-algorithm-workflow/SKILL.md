---
name: rs-vibe-algorithm-workflow
description: Universal remote sensing algorithm workflow skill. Use skill-first orchestration to research, plan, annotate, implement, and iterate with reproducible artifacts.
---

# RS Vibe Algorithm Workflow

## Overview
Use this skill as a universal orchestrator for remote sensing algorithm delivery.
Always start with external companion skills, then run a strict five-step loop:
1) Deep Research
2) Plan Writing
3) Annotation Loop
4) Implementation
5) Feedback and Iteration

Keep every step auditable with files, not only chat summaries.

## When to Use
Use when one or more of these are true:
- Starting a new remote sensing algorithm project from zero.
- Adding a new index, retrieval formula, or sensor mapping.
- Refactoring for chunked processing, memory limits, or platform constraints.
- Preparing a merge-ready artifact with validation evidence.
- Need a repeatable "research -> plan -> annotate -> implement -> iterate" process.

Do not use when:
- Task is pure prose editing with no algorithm or engineering decision.
- Task is unrelated to remote sensing or geospatial raster workflows.

## Mandatory Skill-First Rule
Before writing algorithm code, invoke relevant external skills to improve context quality.

Recommended order:
1. `geospatial-data-pipeline` for data and raster architecture.
2. `mapbox-geospatial-operations` for geospatial operation choices and CRS logic.
3. `python-testing-patterns` for test strategy and acceptance criteria.
4. `python-performance-optimization` for profiling and resource strategy.

If task scope is unclear, do not code first. Run research first and output `research.md`.

## Inputs To Collect First
- Target mission objective and output product definition.
- Sensor metadata: bands, units, scale factors, nodata semantics.
- Runtime constraints: memory, CPU/GPU, latency, batch size.
- Acceptance criteria: numeric thresholds and test scenes.

## Five-Step Loop (Mandatory)
This is the default operating loop for each feature or algorithm task.

### 1) Deep Research (Output: `research.md`)
- Read and understand existing code, interfaces, and constraints deeply.
- Document what exists, what is missing, and integration boundaries.
- Include file paths, symbols, data flow, and risks.
- Do not jump to coding in this step.

### 2) Plan Writing (Output: `plan.md`)
- Convert `research.md` into an implementation plan.
- Include target files, patch strategy, test strategy, and rollback notes.
- Include pseudocode or code snippets for key changes.
- Include explicit tradeoffs and rejected options.

### 3) Annotation Loop (User edits `plan.md`, assistant updates only `plan.md`)
- User inserts inline comments in `plan.md` to correct, constrain, or remove work.
- Assistant updates only `plan.md` according to comments.
- No code generation in this step.
- Repeat until plan reaches approval quality.

### 4) Implementation (Plan-locked execution)
- Execute strictly according to approved `plan.md`.
- Keep code simple, typed, and testable.
- Mark progress checkboxes in `plan.md` as implementation proceeds.
- Run tests and validations defined by the plan.

### 5) Feedback and Iteration
- Keep feedback short and focused.
- If implementation drifts, prefer rollback and smaller scoped re-run.
- Avoid patch stacking without restoring a clean baseline.
- Start next loop at step 1 or 2 depending on change size.

## Deliverable Files Per Loop
- `research.md`: deep context and code understanding evidence.
- `plan.md`: implementation contract with editable annotations.
- `validation.md` (recommended): test and metric outcomes after execution.

## Quality Gates
All gates must pass before claiming completion:
- Correctness: expected numeric behavior on core and edge cases.
- Robustness: nodata, nan, and invalid denominator handled explicitly.
- Performance: memory use stays within stated budget under chunk mode.
- Reproducibility: commands and config can reproduce outputs.

Additional workflow gates:
- `research.md` exists and cites actual code structure.
- `plan.md` includes files, snippets, tradeoffs, and test plan.
- Annotation loop completed before implementation.

## Preferred Companion Skills
Invoke these when relevant:
- geospatial-data-pipeline
- mapbox-geospatial-operations
- python-testing-patterns
- python-performance-optimization
- superpowers/skills/test-driven-development
- superpowers/skills/verification-before-completion

## Execution Notes
- Prefer short loop cycles and narrow change scopes.
- Do not collapse research and implementation into one step.
- Keep the plan file as the source of truth for what gets coded.

## Standard Skill Package Layout
This skill package follows the Anthropic-compatible pattern:
- Required root file: `SKILL.md` with YAML frontmatter (`name`, `description`).
- Optional support docs: workflow templates and playbooks.
- Optional reusable resources: `examples/` for reference cases.

Current layout guidance:
- `WORKFLOW_ZH_CN.md`: Chinese team operating handbook.
- `RS_WORKFLOW_TEMPLATE.md`: loop template.
- `PROMPT_PLAYBOOK.md`: copy-ready prompts for each step.
- `examples/cases-index.md`: quick retrieval index for reference cases.
- `examples/cases/<case-id>/`: shared case code and validation artifacts.

## Case Reuse Protocol (Before New Coding)
Before implementing a new algorithm task:
1. Find 1-3 nearest cases in `examples/cases-index.md`.
2. Read their contracts, implementation, and validation notes.
3. Cite reused patterns and deviations in `research.md`.
4. Add or update an index row when a new case is created.

Recommended case folder contents:
- `README.md`
- `data_contract.md`
- `validation.md`
- `src/`
- `tests/`

Use the supporting templates in `RS_WORKFLOW_TEMPLATE.md` and `PROMPT_PLAYBOOK.md`.
