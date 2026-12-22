# Report an issue without private data

1. Reproduce it with the smallest evidence you can. Often a [compact
   document](../reference/compact.md) with ids such as `A` and `B` is enough, and it contains
   nothing private.
2. Otherwise export the bundle. Look at the preview first:

    ```console
    $ wheeltrace export run.json --redact --preview
    $ wheeltrace export run.json --redact --output share.json
    ```

3. Open `share.json` and read it. [Redaction](../reference/redaction.md) lists what stays visible.
4. Confirm that the copy shows the problem: `wheeltrace replay share.json`.
5. Add the output of `wheeltrace doctor`. It contains versions and no paths.

Do not attach the original bundle, a lock file, a manifest, CI logs or environment dumps. Do not
paste tokens. If you posted a token anywhere, revoke it first and delete the text second.

For a security problem, follow `SECURITY.md` in the repository and do not open a public issue.

If the export refuses, report only the code that it printed.
