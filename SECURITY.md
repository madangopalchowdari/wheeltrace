# Security policy

> **Release blocker:** no private reporting route is configured yet. The owner must choose one and
> replace this note before a public release.

## Reporting

For the owner, to configure it:

1. Under *Settings, Security*, turn on *Private vulnerability reporting*.
2. Replace the note above with the link to the *Report a vulnerability* page.
3. State a response time only if someone will meet it.

Until then, do not describe a vulnerability in a public issue. Ask in an issue for a private contact
and give no details.

## What counts

- WheelTrace reports a pass although required evidence is missing or contradicts itself
- private data reaches a redacted export, a log or an error message
- a manifest, lock, response or bundle makes WheelTrace run code, write to another path or contact
  another host
- text from a file controls a terminal, a rendered report or CI annotations
- a small input uses very much time or memory

A wrong finding without these effects is a normal bug.

## Supported versions

Nothing is released. After the first release, only the latest version receives fixes.

## Design

[Trust boundaries](docs/architecture.md#trust-boundaries), [network
behaviour](docs/operations.md#network-behaviour) and [redaction](docs/reference/redaction.md)
describe the controls and their limits.
