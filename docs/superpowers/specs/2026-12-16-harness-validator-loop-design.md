# Harness validator and lesson loop

**Date:** 2026-12-16  
**Status:** Approved (owner, 2026-12-16). Slice 1 (model-free validator + lesson keep/retrieve) is in `packages/aethel-harness`.

## Decision

Harness on means the agent gets a checked turn and a memory of what already worked. The current switch stays as the floor: admission, built-in provider checks, MCP filtering, and context shortening. On top of that floor, each real task runs one lifecycle: retrieve verified lessons, let the provider work, validate the result, ask the owner, and keep a lesson only when both the validator and the owner accept it.

The primary product surface is the Aethel desktop app. The old terminal-first design is replaced. New harness behavior, docs, and site copy describe the desktop lifecycle. The `aethel` terminal command stays available as a compatibility path and gains the same lifecycle after the desktop path works. New harness features are designed for that shared lifecycle.

## Success rule

A lesson is kept only when the validator returns pass and the owner marks the result successful. A pass without the owner's mark stays evidence. A success mark without a pass stays evidence. Fail and unmeasured turns are recorded and are not lessons.

## Turn lifecycle

When the harness is off, the turn is unchanged. No lesson is retrieved, validated, or stored.

When the harness is on:

1. **Retrieve.** For a real task, load up to five verified private lessons for this project whose text matches the task. Attach them as reference data. Retrieved text does not authorize commands, network access, external writes, paths outside the workspace, or permission changes. A conversational turn, such as a greeting, gets no lessons.
2. **Work.** The provider runs under the current harness controls and the runtime mode the owner selected.
3. **Validate.** After the turn, the validator returns `pass`, `fail`, or `unmeasured`. The validator does not call a model.
4. **Ask.** The desktop shows the validator result. The owner marks the result successful or not successful.
5. **Keep.** Store a lesson only for pass plus successful. Always store the validator result and the owner's mark as evidence.
6. **Propose later.** Repeated measured failures can recommend a skill, a check, or a harness change. A recommendation does not change the agent. Promotion requires a later comparison with a gain and the owner's approval digest.

## Validator

The validator reads the finished turn and the workspace. It does not write the workspace.

| Result | When |
| --- | --- |
| `fail` | A changed path leaves the workspace, a changed path is one the current edit policy already refuses, the project check exits nonzero, or the check times out. |
| `unmeasured` | The turn changed no files and defined no check, the project has no `tests` directory, the test run collected zero tests, or the check cannot be started. |
| `pass` | Every changed path stays inside the workspace, and the project check ran, collected at least one test, and exited 0. |

The project check is `python3 -B -m unittest discover -s tests`. The existing isolated test helper is used when that helper is available for the workspace. The test deadline is 30 seconds. A missing helper runs the same command on a disposable copy of the workspace, so the check does not write the live workspace. A timeout is still `fail`.

The validator record stores the result, the changed paths, the check command, the exit code, the test count when known, and a SHA-256 of that record. The agent cannot edit this record.

## Lesson record

A kept lesson is a project memory entry:

- `kind`: `procedural`
- `status`: `verified`
- `sensitivity`: `private`
- `source`: `lesson`
- `provenance`: run id, validator digest, and owner mark
- `body`: the task, the accepted outcome, and the check that passed

The body is rejected if it contains a secret. An unverified or restricted entry is never retrieved for a later turn.

Evidence stays in the existing run evidence store as `evaluation` for the validator result and `feedback` for the owner mark.

## Retrieval

Retrieval uses the existing verified project memory search. It keeps the terminal rule already used for verified memory: up to five matches, private and verified only, and a match must share a content token with the task. The desktop supplies those lines at turn start as reference data. The agent does not have to search for a lesson before it can use one.

## Desktop and terminal

The desktop is where the owner turns the harness on, sees the validator result, and marks success. The terminal keeps its current commands for the beta path. Once the shared lifecycle exists, a terminal turn with the harness on uses the same retrieve, validate, ask, and keep steps. The terminal is no longer the design center for new harness work.

Site and docs describe the desktop lifecycle. Until the lifecycle is implemented, they continue to say that the current harness switch does not yet run the validator or the lesson loop.

## Improvement

`/learn` remains the review surface for recommendations. A lesson can be reused on the next matching task. A skill, instruction, or harness change stays a proposal. The owner approves the full digest before that change is applied. A failed comparison leaves the current behavior in place.

## First slice

The first implementation is model-free.

1. Lesson record and the three validator outcomes, with tests.
2. Validator fixtures: pass, fail, unmeasured, workspace escape, and zero tests.
3. Keep a lesson only for pass plus successful. Retrieve it for a later matching task. Do not retrieve it for a greeting, a failed turn, or an unmarked turn.
4. After that slice passes, attach the same lifecycle to a desktop turn and show the result for the owner mark.
5. Terminal compatibility follows the desktop attachment.
6. Proposal and promotion stay after retrieval works.

Live provider turns need a fresh exact-plan digest. The first slice does not start a provider.

## Non-goals

- Automatic promotion of a skill, instruction, or adapter.
- A model-graded validator.
- Treating a passing test as an owner success mark.
- Replacing provider-native runtime modes.
- Deleting the terminal command in this change.
- Live multi-provider acceptance.

## Testing

Model-free tests cover the validator outcomes, the keep rule, retrieval, greeting exclusion, secret rejection, and harness-off behavior. The local suite remains `python -m unittest discover -s tests`. Harness package tests stay in `packages/aethel-harness`. No live model session is part of the first slice.
