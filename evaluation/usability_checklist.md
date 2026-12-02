# CodeMentor AI Student Usability Checklist

This document defines an optional, authorized participant procedure. It does not report invented participants or results.

## Automated verification distinction

Automated tests verify implementation behavior with in-memory databases and mocked Gemini failures. They do not establish that real students understand or learn from the interface.

## Participant procedure

1. Give the participant a synthetic Python task only; do not use private code or personal data.
2. Ask the participant to submit code with an undefined variable.
3. Ask the participant to submit code with a syntax error.
4. Ask the participant to submit code containing two independent mistakes.
5. Ask the participant to request each hint level and stop before resubmission.
6. Ask the participant to resubmit without correcting a repeated mistake.
7. Ask the participant to correct one of two mistakes and resubmit.
8. Ask the participant to submit a clean program.
9. Observe whether resolved mistakes leave the hint workflow and whether repeated mistakes preserve identity.
10. Record only direct observations and participant-provided answers.

## Example tasks

- Print a variable named `score` without assigning it.
- Submit `if True` without a colon.
- Submit `print(first_name); print(last_name)`.
- Correct only `first_name` while leaving `last_name` unresolved.
- Submit `score = 95` and print it.

## Expected workflow behavior

- Static analysis should identify supported mistakes without executing submitted code.
- Feedback should explain each tracked mistake and provide three hint levels.
- Repeated mistakes should retain issue identity and hint progression.
- Corrected mistakes should become resolved.
- Clean code should skip issue feedback and Gemini requests.
- Unauthorized or resolved hint requests should be rejected.
- Gemini failure should produce built-in fallback feedback.

## Usability questionnaire

1. Were the detected mistakes easy to understand?
2. Did the explanation identify the actual issue?
3. Did each hint become more specific?
4. Did hint 3 remain educational instead of hiding the complete solution?
5. Was it clear which mistake was repeated or resolved?
6. Did the interface make resubmission clear?
7. What information was missing or confusing?
8. What should be changed first?

## Actual observations

| Participant | Task | Observation | Participant response | Severity |
|---|---|---|---|---|
| Not conducted |  |  |  |  |
