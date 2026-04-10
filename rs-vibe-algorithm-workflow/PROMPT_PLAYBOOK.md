# RS Skill-First Prompt Playbook

Use these prompts to run the five-step loop consistently.

## 1) Deep Research Prompt

Goal: force deep understanding before coding.

```text
Read the current project deeply and generate research.md.
Requirements:
- Inspect existing code paths, symbols, interfaces, and data flow.
- Record what exists, what is missing, and exact integration boundaries.
- Include concrete file paths and key functions/classes.
- Include risks, unknowns, and assumptions.
- Do not generate code in this step.
Output only research.md.
```

## 2) Plan Writing Prompt

Goal: convert research into an executable plan.

```text
Based on research.md, write plan.md for implementing <feature/task>.
Requirements:
- List target files and exact modification intent.
- Provide patch order and key pseudocode/code snippets.
- Include tradeoffs, rejected options, and why.
- Include test strategy with pass/fail criteria.
- Include rollback strategy.
Do not write implementation code yet.
Output only plan.md.
```

## 3) Annotation Round Prompt

Goal: apply user comments to plan only.

```text
I inserted review comments into plan.md.
Update plan.md according to those comments.
Rules:
- Modify only plan.md.
- Do not generate code.
- Resolve contradictions and keep scope explicit.
Output only the updated plan.md.
```

## 4) Implementation Prompt

Goal: execute exactly what was approved.

```text
Implement everything in the approved plan.md.
Rules:
- Follow plan.md strictly.
- Keep code concise, typed, and testable.
- Update plan.md progress checklist while implementing.
- Run tests/validation from plan.md.
- If a plan item is blocked, report it and stop expanding scope.
```

## 5) Feedback and Iteration Prompt

Goal: keep correction loops short and clean.

```text
Review the current implementation against plan.md.
If drift exists:
- Propose rollback point.
- Reduce scope.
- Start a new small loop with updated research.md/plan.md.
Keep feedback short and action-oriented.
```

## Recommended Skill Routing Before Step 1

- geospatial-data-pipeline: dataset architecture, tiling/chunking workflow
- mapbox-geospatial-operations: CRS/geometry/raster operation decisions
- python-testing-patterns: test matrix and acceptance thresholds
- python-performance-optimization: profiling and resource strategy

## Artifact Contract Per Loop

- research.md: deep context understanding
- plan.md: editable implementation contract
- validation.md: test evidence and metrics
