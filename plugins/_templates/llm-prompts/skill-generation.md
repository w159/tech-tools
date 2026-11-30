# Skill Generation Prompt

You are creating a Claude skill for MSP tool integration.

## Approved PRD

[Paste the approved PRD]

## API Documentation

[Paste relevant API docs]

## Requirements

1. Follow SKILL.md format with proper frontmatter
2. Include practical examples from MSP workflows
3. Document API patterns with real endpoint examples
4. Cover error handling and edge cases
5. Use MSP-appropriate terminology
6. Give each rule its reason in the same sentence, in normal case, because current Claude models
   read a bare `NEVER` or `MUST` as absolute and apply it too widely
7. Keep the body under about 5,000 tokens; put long reference material in `references/` files
8. Check the result with `python3 scripts/check_prompt_lessons.py <path>/SKILL.md`

## Your Task

Generate a complete SKILL.md file that:
- Teaches Claude about this product/feature
- Includes working API examples
- Covers common MSP scenarios
- Handles errors gracefully

## SKILL.md Template

```markdown
---
name: vendor-topic
description: >
  [What the skill does, in one sentence.] Use when [trigger conditions].
triggers:
  - keyword 1
  - keyword 2
---

# [Skill Title]

## Overview
Brief description...

## Key Concepts
### Concept 1
...

## API Patterns
### Operation 1
```json
POST /v1.0/endpoint
{...}
```

## Common Workflows
### Workflow 1
1. Step one
2. Step two

## Error Handling
### Error 1
**Cause:** ...
**Solution:** ...

## Best Practices
- Practice 1
- Practice 2
```
