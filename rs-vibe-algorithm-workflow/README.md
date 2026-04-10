# rs-vibe-algorithm-workflow

This folder is a standard skill package with a required SKILL.md and optional supporting resources.

## Standard Compliance

- Required: SKILL.md with YAML frontmatter fields name and description.
- Optional: templates, guides, and examples that the skill can reference.
- This package follows the Anthropic skill pattern: one self-contained folder with instructions plus resources.

## Folder Layout

- SKILL.md: skill metadata and core instructions
- WORKFLOW_ZH_CN.md: Chinese team handbook
- RS_WORKFLOW_TEMPLATE.md: workflow template
- PERSONALIZATION_GUIDE.md: profile and operating preferences
- PROMPT_PLAYBOOK.md: copy-ready prompts for each loop step
- examples/: reusable reference cases and case index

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

sentinel2-ndwi-watermask-henan-v1

## Case Intake Checklist

Before adding a new case, ensure:

- Input/output contract is explicit.
- Formula and band mapping are documented.
- At least one runnable command is provided.
- Validation metrics and threshold are recorded.
- Known limitations are listed.
