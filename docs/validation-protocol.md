# Validation protocol

> **Not run yet.** No participant has been contacted, and there are no results. Do not cite this
> page as evidence.

## Question

Does WheelTrace lead people to the right next action faster than manual inspection and existing
tools, without losing accuracy?

**Proposed targets:** no false all-clear in any scenario, and at least three of five participants
who reach the correct next action faster without losing accuracy.

## Part 1: twelve scenarios

Someone who does not take part prepares the scenarios, stores the answers separately and gives each
scenario a random label. Each contains a manifest, an inventory, a registry snapshot, a lock where
needed, and copies of the web page and the log that a person would see.

| # | Situation | Correct next action |
| --- | --- | --- |
| 1 | Complete release | None |
| 2 | Complete release, lock covers it | None |
| 3 | One of five files listed after the deadline | Read the upload log |
| 4 | Upload finished later, record from before | Look again |
| 5 | Five files listed, one with a wrong build number | Fix the name or the build |
| 6 | A build job never ran | Fix the build |
| 7 | Release complete, lock from the time of the upload | Targeted relock |
| 8 | Lock with `exclude-newer` | Review the setting |
| 9 | Lock with a limited Python range | None, it is intended |
| 10 | Registry lookups failed | Look again, no conclusion |
| 11 | Inventory from another run | Find the right inventory |
| 12 | A required wheel was yanked | Read the yank reason |

Record for each method (manual, existing tools, WheelTrace): time to the next action, whether it was
correct, false positive, false all-clear, inconclusive. The existing tools are Twine, wheelgap and
the output of the installer.

An inconclusive answer is correct for scenarios 4, 8, 10 and 11. For others it is a missed answer,
not an error.

## Part 2: five volunteers

- **Who:** people who publish or use binary packages, at least one of them new to packaging, and
  none who worked on WheelTrace.
- **Consent:** written explanation, voluntary, can stop at any time, no recording without agreement.
- **Task:** six scenarios each, three with their usual tools and three with WheelTrace. The order
  and the assignment are balanced across participants.
- **Data:** times, chosen actions and comments under a random number. No names, employers or real
  project data. The notes are deleted after the summary is written.
- **Report:** all results, including unfavourable ones, with the number of participants. Five people
  can reveal problems but cannot prove a general effect.

Contacting volunteers needs the owner's decision.

## After a release

Count voluntary use of two or more releases in a row by independent projects, and outside
contributions of regression cases. Three such projects and one such contribution are early signs of
usefulness. Stars and downloads are not evidence of correctness.

Reconsider the project if maintainers cannot supply the evidence it needs, or if an existing tool
answers the same question as well.
