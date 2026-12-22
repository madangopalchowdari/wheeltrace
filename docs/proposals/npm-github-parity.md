# Proposal: npm and GitHub release assets

**Need.** Projects that ship a command line tool often publish npm packages per platform and attach
the same binaries to a GitHub release. One of the two can be incomplete.

**Sketch.** Two new registry adapters. The manifest names which npm package corresponds to which
asset.

**Problems.**

- npm has one tarball per package version, and platforms are separate packages. One release is then
  many subjects, while a bundle has exactly one.
- GitHub assets can be replaced under the same name. The history is not public.
- GitHub limits anonymous requests strictly, and private repositories need a token. WheelTrace
  handles no credentials so far.
- Wheel tags and `Requires-Python` do not apply.

**Compatibility.** A bundle with several subjects needs a new major version of the evidence schema.

**Assessment.** This is a different product with a similar idea. It should probably reuse the
decision engine as a library.

**Accept if** two projects with real incidents want it and help to maintain it. **Real uses so
far:** none known.
