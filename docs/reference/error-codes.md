# Error and reason codes

A command that cannot run prints one line to stderr and exits with 2:

```text
wheeltrace: error: CODE (WHERE): HINT
```

`WHERE` is an option or a field path. The rejected value itself is never printed, because it may be
private or hostile. Codes are stable. Hints may change.

## Using a command

| Code | Meaning | What to do |
| --- | --- | --- |
| `online_required` | The command needs the network. | Add `--online` if a request to pypi.org is acceptable. |
| `redact_required` | `export` only writes redacted copies. | Add `--redact`, or `--preview` to look first. |
| `missing_argument` | Neither a bundle nor `--code` was given to `explain`. | Give one of them. |
| `unknown_code` | `explain --code` got a code that does not exist. | See [finding codes](codes.md). |
| `build_required` | Publisher mode of `watch` needs an inventory. | Add `--build`. |
| `unexpected_build` | Consumer mode got an inventory. | Remove `--build`, or use publisher mode. |
| `release_started_later` | `--release-started` is after the snapshot began. | Check the time and its zone. It must be UTC. |
| `invalid_time` | Not a UTC time such as `2026-01-31T09:30:00Z`. | Correct it. |
| `different_release` | A saved record describes another project or version. | Use records of one release. |
| `unknown_lock_name` | The lock is not called `uv.lock`, `pylock.toml` or `pylock.NAME.toml`. | Use the original name. |
| `wrong_document` | For example, a registry snapshot was given to `--build`. | Swap the files. |
| `not_a_bundle` | An inventory or snapshot was given where a full bundle is needed. | Use the file from `--save`. |

## Files

| Code | Meaning |
| --- | --- |
| `file_not_found`, `is_a_directory`, `permission_denied`, `unreadable_file` | The path cannot be read. |
| `file_too_large` | The file is over the [limit](schemas.md#limits). |
| `output_exists` | The output exists. Choose a new path or add `--force`. |
| `output_is_input` | An output would replace a file that the command reads. `--force` does not allow this. |
| `same_output` | `--save` and `--output` name the same file. |
| `output_directory_missing` | The output's folder does not exist. |
| `write_failed` | Writing failed, for example because the disk is full. Nothing was left behind. |
| `unsafe_path` | `tags_file` points outside the manifest's folder. |

## Documents and manifests

| Code | Meaning |
| --- | --- |
| `not_json`, `not_toml`, `not_utf8` | The file cannot be parsed. |
| `duplicate_key`, `nonfinite_number`, `too_deep`, `too_large`, `too_many_items` | The document breaks a safety rule. |
| `unsupported_schema`, `unsupported_schema_version` | Not a WheelTrace document, or a version that this release cannot read. Upgrade if it is newer. |
| `missing_field`, `unknown_field` | A field is absent or not known. Check the spelling. |
| `not_an_object`, `not_an_array`, `not_a_string`, `not_an_integer`, `not_a_boolean` | A field has the wrong type. |
| `unsupported_value`, `out_of_range`, `invalid_text`, `empty_list` | A field has a value that is not allowed. |
| `duplicate_item`, `duplicate_file` | A list repeats an entry. |
| `out_of_order` | Observations are not in the order of their times. |
| `inconsistent_status` | A status and its data contradict each other. |
| `nothing_promised` | The manifest has neither `expected` nor `targets`. |
| `ambiguous_target` | A target needs exactly one of `platform`, `tags` and `tags_file`. |
| `identity_not_withheld`, `already_redacted` | A redacted bundle contains real names, or it was exported twice. |

## Names

| Code | Meaning |
| --- | --- |
| `bad_project`, `bad_version` | Not a valid project name or version. |
| `unsafe_filename`, `bad_file_url` | A filename or URL contains separators, encodings or characters that are not allowed. |
| `malformed_filename`, `not_a_distribution` | Not a valid wheel or source distribution name. |
| `identity_conflict` | The name belongs to another project or version, or two fields of one record disagree. |

## Export

| Code | Meaning |
| --- | --- |
| `verdict_would_change` | The redacted copy would give another result. Nothing was written. |
| `identifier_remains` | An original name would remain in the copy. Nothing was written. |

Both mean a defect in WheelTrace or an unusual bundle. Please report the code alone.

## Reasons of a failed or partial record

These appear in saved records and in reports, next to a finding.

| Code | Stage | Meaning |
| --- | --- | --- |
| `timeout`, `dns_error`, `connection_failed`, `tls_error` | registry | No answer. |
| `throttled` | registry | HTTP 429. The wait that the server asks for is respected within the time limit. |
| `server_error`, `access_denied`, `unexpected_status`, `redirect_refused` | registry | An unusable HTTP status. |
| `malformed_response`, `truncated_response`, `response_too_large`, `unexpected_encoding` | registry | An unusable body. |
| `ambiguous_freshness`, `not_modified_without_cache` | registry | Caching headers that make no sense. |
| `changed_during_collection` | build | Files changed while they were read. Wait for the build to end. |
| `directory_not_found`, `not_a_directory`, `directory_unreadable`, `file_unreadable` | build | The directory or a file in it could not be read. |
| `too_many_files` | build | The directory holds more than 100000 distribution files. |

Lock reasons are listed under [lock files](locks.md#declined).

## Reasons in a diff

| Code | Meaning |
| --- | --- |
| `different_release` | The documents describe different releases. |
| `different_origin` | One is synthetic and the other was recorded. |
| `redacted` | At least one is redacted, and its tokens are numbered separately. |
| `no_usable_evidence_before`, `no_usable_evidence_after`, `no_usable_evidence_before_and_after` | This stage is missing or unusable in the earlier document, the later one, or both. |
