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

### Known limits

- Tested on Linux x86_64, macOS arm64 and Windows x64 only
- Omissions in `pylock.toml` are always inconclusive
- No proxy support and no private indexes
