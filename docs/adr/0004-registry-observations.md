# 4. One PyPI endpoint, and absence needs proof

**Context.** The version endpoint `/pypi/{project}/{version}/json` gives filenames, digests, sizes,
yank state and a serial number for one release. The Index API gives similar data for the whole
project and has no serial per release. Tests on 2026-12-22 showed `cache-control: max-age=900`, an
`ETag`, and no `Age` header.

**Decision.** Use the version endpoint of pypi.org only. Refuse redirects, ignore proxies and limit
time and size. Record every lookup separately. A file counts as absent only if a *usable*
observation lacks it. Failed, stale and ambiguous observations are kept but support no conclusion.
For "not listed at the deadline", the observation must be from the deadline or later, after
subtraction of any stated cache age.

A 404 means that the release was not observed. It is not an empty release. A 404 after a listing is
ambiguous.

**Rejected.** Downloading artifacts to verify them: large, slow and a new risk. Recorded digests
answer the question. Supporting private indexes: they need credentials and have other semantics.

**Cost.** An old first response without an `Age` header cannot be detected. The documentation says
so. People behind a mandatory proxy must capture elsewhere.
