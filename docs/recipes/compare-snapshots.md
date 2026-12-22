# Compare two snapshots

`diff` takes two bundles, two inventories or two registry snapshots of the same release.

```console
$ wheeltrace diff registry-partial.json registry-complete.json
demo 1.0

Build
  unassessed (no_usable_evidence_before_and_after)

Registry
  newly observed: demo-1.0-cp313-cp313-manylinux_2_17_x86_64.whl
  newly observed: demo-1.0-cp313-cp313-win_amd64.whl
  newly observed: demo-1.0.tar.gz

Lock
  unassessed (no_usable_evidence_before_and_after)
$ echo $?
1
```

"Newly observed" means that the later record lists the file and the earlier one did not. The upload
happened somewhere between them. For a build or a lock, the same change is called "added".

Exit code 0 means no difference, 1 a difference, and 2 that the two cannot be compared, for example
because they describe different releases, because one is synthetic, or because one is redacted.
Numbering in redacted bundles is separate for each bundle.
