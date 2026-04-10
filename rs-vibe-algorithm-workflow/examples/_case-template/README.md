# Case Template

Copy this template folder into examples/cases/<case-id> and fill all required sections.

## Required Files

- README.md: case overview and quickstart
- data_contract.md: input/output, CRS, nodata, scale
- validation.md: metrics, threshold, and result summary
- src/: implementation files
- tests/: unit and integration tests

## README.md Suggested Sections

- Mission Goal
- Sensor and Band Mapping
- Formula and Assumptions
- Runtime and Memory Constraints
- Run Commands
- Known Limitations

## Validation Requirements

- Synthetic edge-case tests
- At least one real-scene validation
- Baseline comparison when available
