# rs-vibe-algorithm-workflow

This folder is a standard Agent Skill package with a required SKILL.md and optional supporting resources.

## Standard Compliance

- Required: SKILL.md with YAML frontmatter fields name and description.
- Optional: templates, guides, and examples that the skill can reference.
- This package follows the Agent Skills and Anthropic skill pattern: one self-contained folder with instructions plus resources.

## Folder Layout

- SKILL.md: skill metadata and core instructions
- WORKFLOW_ZH_CN.md: Chinese team handbook
- RS_WORKFLOW_TEMPLATE.md: workflow template
- PROMPT_PLAYBOOK.md: copy-ready prompts for each loop step
- METHOD_DISCOVERY_TEMPLATE_ZH_CN.md: single-file method discovery template for stage-A
- RS_ENGINEERING_RULES_ZH_CN.md: universal engineering rules for remote sensing
- MODULE_ROUTING_ZH_CN.md: routing guide for choosing sub-modules
- SATELLITE_PROFILE_MS2612A_ZH_CN.md: starborne deployment constraints
- examples/: reusable reference cases and case index

## What Was Added From Reference Notes

- Added hard engineering constraints: data contract, chunking-first, validation artifacts.
- Added module routing model to avoid scope drift in implementation.
- Added starborne profile for MS2612A so ground-ready code can be adapted to onboard constraints.
- Added purpose-first reverse questioning before method narrowing.
- Added single-file method discovery contract: LLM + Web + GitHub are merged into METHOD_DISCOVERY.md.
- Added generic hard thresholds for method discovery quality: N>=5 primary categories and M>=2 representative methods per category (waiver requires explicit approval and risk record).

## Where To Put Shared Case Code

Put all shareable reference cases under examples/cases.

Recommended structure:

- examples/cases/<case-id>/README.md
- examples/cases/<case-id>/src/
- examples/cases/<case-id>/tests/
- examples/cases/<case-id>/data_contract.md
- examples/cases/<case-id>/validation.md

Naming recommendation for case-id:

<sensor>-<task>-<region>-v<version>

Example:

sentinel2-landcover-classification-henan-v1

## Case Intake Checklist

Before adding a new case, ensure:

- Input/output contract is explicit.
- Formula and band mapping are documented.
- At least one runnable command is provided.
- Validation metrics and threshold are recorded.
- Known limitations are listed.
