# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/). Versions follow PEP 440.

Each entry says whether the verdict of saved evidence can change.

## Unreleased: 0.1.0rc1

Not published. First version.

### Added

- Decision engine with the checks publisher, availability, content, compatibility and consumer
- Commands `demo`, `init`, `validate`, `doctor`, `inventory`, `capture`, `check`, `watch`, `replay`,
  `explain`, `diff` and `export`
- Reports as text, JSON and Markdown
- Evidence, inventory, registry, report and manifest schemas in version 1, and the permanent compact
  format
- Public PyPI through the version JSON endpoint
- `uv.lock` version 1 with revision none, 2, 3 and 5, and `pylock.toml` 1.0
- Targets for CPython on glibc and musl Linux, macOS and Windows
- Redacted export that verifies its own verdict
- CI example with required and advisory mode

### Fixed after the first public commit

These can change the verdict of saved evidence. All concern declared targets. Exact files are not
affected.

- A lock whose only matching wheel excludes the target's Python was reported as `covered`
- A target whose only usable wheel is yanked passed
- A listed wheel for another Python ended the wait for the right one, which gave an early gap
- An incomplete target beside a deferred one gave exit 1 instead of 2
- Content was `verified` although one of several wheels for a target had not been compared
- A lock that offers only a yanked wheel passed while policy forbids yanks

These do not change a verdict:

- `--output` and `--save` refuse to replace an input or each other, even with `--force`
- `check` refuses an existing `--output` before it saves anything
- `explain --code` follows `--format`
- Numeric options with more than 12 digits could pass their limit

### Known limits

- Tested on Linux x86_64, macOS arm64 and Windows x64 only
- Omissions in `pylock.toml` are always inconclusive
- No proxy support and no private indexes
