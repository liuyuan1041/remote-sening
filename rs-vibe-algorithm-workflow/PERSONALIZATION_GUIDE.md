# Personalization Guide for RS Vibe Workflow

Use this guide to tune the workflow for your own engineering habits and mission constraints.

## 0. Operating Rule: Skill-First, Then Code

Before coding, call relevant external skills and produce `research.md` and `plan.md`.
Coding starts only after annotation rounds on `plan.md` are finished.

Recommended pre-coding skill stack:

- geospatial-data-pipeline
- mapbox-geospatial-operations
- python-testing-patterns
- python-performance-optimization

## A. Constraint Profile

Set these first and keep them explicit in every task.

- Platform: Jetson Orin NX 16GB or local workstation
- Memory ceiling rule: process memory should stay under 50 percent of available memory
- Default chunk size: start at 512 x 512 and tune by scene size
- Default output dtype: float32
- Nodata policy: use nan and keep propagation explicit

## B. Coding Convention Profile

Align implementation details with team standards.

- Python naming: snake_case for variables and functions
- Module constants: UPPER_SNAKE_CASE
- File header block required
- Function docstring required with args and return
- Avoid hardcoded local paths

## C. Validation Profile

Choose minimum evidence required before merge.

- Unit tests on synthetic arrays: required
- One real-scene integration run: required
- Numeric comparison against baseline: required when baseline exists
- Basic static checks and run command proof: required

Plan gate before implementation:

- `research.md` completed and reviewed
- `plan.md` includes file-level change list and tests
- At least one annotation round completed

## D. Performance Profile

Tune only after correctness is stable.

- Add numba for simple pixelwise loops
- Keep non-numba fallback for complex numpy logic
- Expose block_size and workers as function or CLI parameters
- Record timing and memory before and after optimization

## E. Git and Delivery Profile

Use small, reviewable slices.

- One branch for one issue or one clear feature
- One focused commit topic at a time
- No force push
- Merge request must include summary, impact, self-test, rollback plan

## F. Suggested Iteration Cadence

Run this short cycle repeatedly:

1. Deep research into existing code, output `research.md`
2. Write implementation plan, output `plan.md`
3. Run annotation rounds, update only `plan.md`
4. Implement strictly from approved plan
5. Validate and summarize in `validation.md`
6. If drift happens, rollback and restart with smaller scope

## G. Optional Overrides You Can Add

- Preferred sensors and default band mappings
- Preferred metric thresholds by task type
- Preferred CLI style and output naming pattern
- Mandatory artifact checklist for each merge request
