"""Catalogue of finding codes: meaning, confidence limit and next safe manual check.

Codes are a public interface. Wording may improve in any release. A code's meaning may not.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Explanation:
    summary: str
    basis: str
    limit: str
    next_check: str


_AS_OF = "Listing is known only as of the cited observation."
_NO_BUILD_CLAIM = "This says nothing about whether the file was built or uploaded."

CATALOGUE: dict[str, Explanation] = {
    "BUILD_GAP": Explanation(
        "Promised items are missing from the local build.",
        "The build inventory enumerated completely and no built file satisfies these items.",
        "The inventory covers one directory at one time.",
        "Open the build job for each missing item and confirm that it ran and saved its file.",
    ),
    "BUILD_MISSING": Explanation(
        "No build inventory was supplied.",
        "Publisher mode needs evidence of what was built.",
        "Nothing is known about the build.",
        "Run wheeltrace inventory on the directory you upload, then pass it with --build.",
    ),
    "BUILD_INCOMPLETE": Explanation(
        "The build inventory did not finish.",
        "Enumeration was partial or failed, so absence from it proves nothing.",
        "Files may exist that were not recorded.",
        "Wait until the build stops writing to the directory, then take the inventory again.",
    ),
    "LISTED_NOT_BUILT": Explanation(
        "The registry lists promised items that this build does not contain.",
        "The build inventory and the registry observation contradict each other.",
        "The records do not say which one is out of scope.",
        "Check that the inventory came from the same release run that uploaded these files.",
    ),
    "PENDING": Explanation(
        "Promised items are not listed yet, and the deadline has not passed.",
        "The latest usable observation precedes the deadline.",
        _AS_OF,
        "Observe again at or after the deadline, for example with wheeltrace watch. If the "
        "release began before the snapshot, state when with --release-started.",
    ),
    "UNSEEN_AT_DEADLINE": Explanation(
        "Promised items were built but not listed at the deadline.",
        "A usable observation at or after the deadline did not list them.",
        "They may appear later. This does not establish a permanent failure.",
        "Read the upload job log for the first missing file and look for a rejection or an "
        "early exit. Compare with the release page before uploading anything again.",
    ),
    "DEADLINE_UNOBSERVED": Explanation(
        "No usable observation exists at or after the deadline.",
        "Later lookups failed, or the response was cached before the deadline.",
        "The items may or may not have been listed at the deadline.",
        "Capture the release again and check with --release-started set to the upload start.",
    ),
    "ABSENT": Explanation(
        "Requested items were not listed in the latest usable observation.",
        "The registry answered and the items were not in its list.",
        f"{_AS_OF} {_NO_BUILD_CLAIM}",
        "Check the exact filename and version on the release page. If the release is recent, "
        "capture again later because an upload may still be running.",
    ),
    "RELEASE_UNOBSERVED": Explanation(
        "The registry returned not found for this release.",
        "A 404 differs from an existing release with an empty file list.",
        "A misspelled project or version gives the same answer.",
        "Confirm the project name and version, then check whether the first upload succeeded.",
    ),
    "REGISTRY_MISSING": Explanation(
        "No registry snapshot was supplied.",
        "Listing cannot be assessed without an observation.",
        "Nothing is known about the registry.",
        "Run wheeltrace capture with --online and pass the result with --registry.",
    ),
    "REGISTRY_UNUSABLE": Explanation(
        "Every registry observation failed or had doubtful freshness.",
        "A failed lookup is never treated as proof that files are missing.",
        "Nothing is known about the registry at these times.",
        "Read the recorded reason codes, fix access or wait, then capture again.",
    ),
    "OBSERVATION_FAILED": Explanation(
        "Some registry lookups failed.",
        "They are kept in the timeline and do not affect earlier observations.",
        "The registry state at those moments is unknown.",
        "No action is needed unless the verdict is inconclusive.",
    ),
    "OBSERVATION_DISCOUNTED": Explanation(
        "Some responses looked older than one already seen, so they were not used.",
        "The registry serial went backwards, or files vanished without a newer serial.",
        "A cache may have served an old copy.",
        "Capture again later if the verdict is inconclusive.",
    ),
    "YANKED": Explanation(
        "Requested items are listed but yanked.",
        "Every listed file that satisfies them carries the yanked flag.",
        f"{_AS_OF} Exact pins can still select a yanked file.",
        "Read the yank reason on the release page and choose a replacement release, or set "
        'policy.yanked = "allow" if the yank is intended.',
    ),
    "YANKED_ALLOWED": Explanation(
        "Requested items are yanked, and policy allows it.",
        "policy.yanked is set to allow.",
        "Installers normally skip yanked files unless a requirement pins the exact version.",
        "Confirm that consumers of this release pin it exactly.",
    ),
    "UNEXPECTED_LISTED": Explanation(
        "The registry lists files that were not promised.",
        "Equal counts do not make equal file sets, so extra files are named.",
        "Extra files are not a failure by themselves.",
        "Compare the extra names with the missing ones for a wrong tag or build number.",
    ),
    "NAME_VARIANT": Explanation(
        "A missing filename has a listed near match that differs only in case or separators.",
        "Identity is the exact filename, so the near match does not count.",
        "The two names may or may not refer to the same build.",
        "Copy the exact filename from the build output into the manifest.",
    ),
    "UNPROMISED_BUILT": Explanation(
        "The build contains files that the manifest does not promise.",
        "The manifest is the promise. The directory contents are not.",
        "Extra files are not a failure by themselves.",
        "Add the files to expected, or stop building them.",
    ),
    "FIRST_SEEN_AFTER_DEADLINE": Explanation(
        "Items were listed only after the deadline.",
        "An observation at or after the deadline lacked them and a later one has them.",
        "The exact upload moment lies between the two observations.",
        "Consider a longer deadline if this repeats.",
    ),
    "FILE_DISAPPEARED": Explanation(
        "Files listed earlier were absent from a later observation.",
        "The registry serial advanced between the two observations.",
        "The records do not say who removed the files or why.",
        "Check the project's release history for a deletion.",
    ),
    "FILE_CHANGED": Explanation(
        "Recorded metadata changed between observations.",
        "The yanked flag, digest, size or Requires-Python differs for the same filename.",
        "Only the recorded fields are compared.",
        "Inspect the timeline and compare the two observations.",
    ),
    "CONTENT_MISMATCH": Explanation(
        "The same filename has different content in two places.",
        "Recorded SHA-256 digests or sizes differ.",
        "No artifact was downloaded. The comparison uses recorded values.",
        "Do not reuse either copy. Compare the build that was uploaded with this inventory.",
    ),
    "CONTENT_UNVERIFIED": Explanation(
        "Content could not be verified.",
        "A digest is missing, or no build or lock record covers the listed file.",
        "A missing digest is unknown, not a match.",
        "Take the inventory again with hashing enabled.",
    ),
    "CONTENT_CONFLICT": Explanation(
        "Digests agree but recorded sizes differ.",
        "Identical content cannot have two sizes, so one record is wrong.",
        "The records do not say which one.",
        "Collect both records again before drawing a conclusion.",
    ),
    "TARGET_UNCOVERED": Explanation(
        "No listed wheel matches these targets.",
        "No wheel has both a matching tag and a Requires-Python that admits the target.",
        "This is a prediction from tags. No installation was attempted.",
        "Compare the target's tags with the listed wheels. Check the libc and macOS versions.",
    ),
    "TARGET_SOURCE_ONLY": Explanation(
        "These targets have only a source distribution.",
        "No listed wheel matches, and a source distribution is listed.",
        "Building from source may or may not succeed on the target.",
        "Check whether a wheel for this target was meant to be built.",
    ),
    "TARGET_UNDECIDED": Explanation(
        "Compatibility depends on a detail that was not recorded.",
        "Requires-Python separates micro releases of the target, or it could not be parsed.",
        "The target may or may not be admitted.",
        'State the full target version in the manifest, for example python = "3.13.2".',
    ),
    "TARGET_PROFILE_INCOMPLETE": Explanation(
        "These targets have no usable tag set.",
        "The platform is unsupported or missing. Local tags are never substituted.",
        "Nothing is known about compatibility for these targets.",
        "Record the target interpreter's tags and reference them with tags_file.",
    ),
    "LOCK_GAP": Explanation(
        "The lock omits listed items that nothing in its recorded scope explains.",
        "The lock pins this release, and its Python range admits the omitted files.",
        "The lock does not record when it was resolved or every resolver setting.",
        "Compare the lock's date with the upload times. If the lock predates the last upload, "
        "and no filter is intended, a targeted relock of this one package may help.",
    ),
    "LOCK_EXCLUDED": Explanation(
        "The lock omits items on purpose.",
        "The lock's requires-python range rules out these wheels.",
        "Only the Python range was evaluated.",
        "Confirm the supported Python range. Relocking would not add these files.",
    ),
    "LOCK_FILTER_UNDECIDED": Explanation(
        "The lock omits items and has a filter that could explain it.",
        "The reason names a filter that this adapter records but does not evaluate.",
        "The omission may be deliberate.",
        "Read the named setting in the lock and decide whether it should exclude these files.",
    ),
    "LOCK_UNSUPPORTED": Explanation(
        "The lock could not be interpreted safely.",
        "The reason code names what the adapter declined.",
        "Nothing is known about lock coverage.",
        "See the lock compatibility table, or inspect the package entry by hand.",
    ),
    "LOCK_NOT_LISTED": Explanation(
        "The lock records files that the registry observation does not list.",
        "The lock and the registry observation contradict each other.",
        "The snapshot may be older than the lock, or files may have been removed.",
        "Capture the registry again, then compare the exact filenames.",
    ),
    "LOCK_DIGEST_CONFLICT": Explanation(
        "The lock and the registry record different digests for the same filename.",
        "Both digests are SHA-256 values for an identical filename.",
        "No artifact was downloaded.",
        "Do not install from this lock until the difference is explained.",
    ),
}
