# RS Skill-First Prompt Playbook

Use these prompts to run the 15-checkpoint loop consistently with progressive outputs.

## 0A) Purpose Reverse-Question Prompt (Mandatory)

Goal: start from the user purpose and force method-space expansion before narrowing down.

```text
For <feature/task>, ask and answer this first:
"To achieve this purpose under current constraints, what technical method families are available?"
Requirements:
- Ensure N (primary categories) >= 5.
- Ensure M (representative methods per category) >= 2.
- List representative methods and constraints per category.
Do not generate implementation code.
Output only METHOD_DISCOVERY.md (purpose + reverse-question section).
```

## 0A-1) Three-Channel Collection Prompt (Mandatory Before Any Proposal)

Goal: collect from LLM, Web, and GitHub, then merge in one file.

```text
Build METHOD_DISCOVERY.md for <feature/task> before any proposal or plan.
Requirements:
- Use three channels in order:
 1) LLM internal method summary
 2) Web evidence collection
 3) GitHub implementation collection
- Merge all channel outputs into one unified comparison table.
- Enforce default thresholds: N >= 5 and M >= 2.
- If thresholds are not met, stop and output gap list; do not proceed to proposal.
Do not generate implementation code or plan.
Output only METHOD_DISCOVERY.md.
```

## 0A-1B) Atlas Threshold Check Prompt (Mandatory)

Goal: verify N/M hard thresholds before proposal stage.

```text
Run threshold check for METHOD_DISCOVERY.md.
Rules:
- N (primary categories) must be >= 5.
- M (representative methods per category) must be >= 2.
- If any category fails M, list missing methods and patch plan.
- If thresholds are waived, require explicit user-approved rationale and risk note.
Do not proceed to proposal when threshold check fails.
Output only threshold-check section updates.
```

## 0C) Deep Question Round Prompt (Checkpoint 3)

Goal: ask many high-value questions to reduce ambiguity.

```text
Based on current objective and research evidence, ask a deep question round for <feature/task>.
Requirements:
- Ask grouped questions for data, metric, constraint, deployment, and output contract.
- Prioritize questions that affect architecture or acceptance criteria.
- Keep questions answerable and decision-oriented.
Do not generate plan or code.
Output only question section in METHOD_DISCOVERY.md.
```

## 0D) Answer Consolidation Prompt (Checkpoint 4)

Goal: convert user answers into explicit constraints and assumptions.

```text
Consolidate my answers into explicit constraints, assumptions, and non-goals.
Requirements:
- Mark which items are confirmed vs pending.
- Show impact on method selection.
- Identify blockers before proposal drafting.
Do not generate code.
Output only updated METHOD_DISCOVERY.md.
```

## 1) Baseline Proposal Prompt (Checkpoint 5)

Goal: produce baseline solution proposal before full plan.

```text
Based on METHOD_DISCOVERY.md, write a baseline solution proposal for <feature/task>.
Requirements:
- Include method path, engineering path, and key risks.
- Keep it concise and decision-oriented.
- Include what is intentionally postponed.
Do not generate full plan or code.
Output only proposal section.
```

## 1A) Confirmation #1 Prompt (Checkpoint 6)

Goal: get explicit user confirmation on baseline proposal.

```text
Please review the baseline proposal.
Reply with one of:
- approve
- modify with comments
- reject and re-scope
Do not proceed to next checkpoint until I confirm.
```

## 1B) Proposal Refinement Prompt (Checkpoint 7)

Goal: improve proposal after first confirmation feedback.

```text
Refine the baseline proposal according to my feedback.
Requirements:
- Call external skills when needed for missing pieces.
- Update tradeoffs and risk handling.
- Keep scope bounded.
Do not generate full plan or code.
Output only refined proposal.
```

## 1C) Confirmation #2 Prompt (Checkpoint 8)

Goal: final confirmation before full plan expansion.

```text
Please confirm the refined proposal.
If confirmed, I will expand to full plan.
If not, provide concrete modifications.
Do not generate code in this step.
```

## 0B) Constraint Mode Prompt (Mandatory)

Goal: explicitly choose constrained or general mode before plan drafting.

```text
Decide task mode: constrained or general.
If constrained:
- cite constraint document/path
- list hard constraints and method impact.
If general:
- ask additional scoping questions before final plan.
Write the mode decision into METHOD_DISCOVERY.md and plan.md.
```

## 2) Full Plan Prompt (Checkpoint 9)

Goal: expand confirmed proposal into executable full plan.

```text
Write plan.md for implementing <feature/task>.
Requirements:
- List target files and exact modification intent.
- Provide patch order and key pseudocode/code snippets.
- Include tradeoffs, rejected options, and why.
- Include test strategy with pass/fail criteria.
- Include rollback strategy.
Do not write implementation code.
Output only plan.md.
```

## 2A) Plan Confirmation Prompt (Checkpoint 10)

Goal: lock plan before any coding.

```text
Please review plan.md.
Reply with:
- approved for implementation
- changes required (with inline comments)
Do not start coding until approval is explicit.
```

## 3) Implementation Prompt (Checkpoint 11)

Goal: execute exactly what was approved.

```text
Implement everything in the approved plan.md.
Rules:
- Follow plan.md strictly.
- Keep code concise, typed, and testable.
- Update plan.md progress checklist.
- If a plan item is blocked, report it and stop expanding scope.
```

## 3A) Execution Gate Prompt (Checkpoint 12)

Goal: decide whether to execute immediately.

```text
Implementation is complete.
Choose execution mode:
- A: run tests/sample execution now
- B: review code first, execute later
I will not execute without your choice.
```

## 4) Feedback Capture Prompt (Checkpoint 13)

Goal: capture execution outcomes and issues.

```text
Capture validation results into validation.md.
Include:
- test pass/fail
- metrics and resource usage
- notable errors and logs
- pass/fail decision
```

## 5) Improvement Prompt (Checkpoint 14)

Goal: improve plan and code based on feedback.

```text
Based on validation feedback, improve plan and code.
Requirements:
- first update plan deltas
- then implement minimal code fixes
- record each fix as issue -> change -> expected impact
Keep changes scoped.
```

## 6) Re-Execution and Closure Prompt (Checkpoint 15)

Goal: verify fixes and close loop.

```text
Re-run validation after improvements.
If all gates pass, summarize closure conditions.
If not, return to improvement step with delta-only updates.
```

## Recommended Skill Routing Before Step 1

- geospatial-data-pipeline: dataset architecture, tiling/chunking workflow
- mapbox-geospatial-operations: CRS/geometry/raster operation decisions
- python-testing-patterns: test matrix and acceptance thresholds
- python-performance-optimization: profiling and resource strategy
- multi-search-engine: wider web coverage for method landscape
- openclaw-tavily-search: alternative web source discovery

## Artifact Contract Per Loop

- METHOD_DISCOVERY.md: purpose, reverse questions, and three-channel method summary
- DECISIONS_TO_CONFIRM.md: explicit gate confirmations
- plan.md: editable implementation contract
- validation.md: execution evidence and re-run closure

## Progressive Delivery Reminder

- Always output stage by stage.
- Do not generate all files in one turn.
- After each gate, wait for user feedback before next stage.
