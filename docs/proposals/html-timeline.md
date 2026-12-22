# Proposal: offline HTML timeline

**Need.** A release with 60 files and 20 observations is hard to read as text. A page could show
files as rows and observations as columns.

**Sketch.** `wheeltrace render run.json --format html --output timeline.html` writes one file with
no script and no external resource. The table is real HTML with text in each cell, so that it works
with a screen reader and without colour.

**Risks.** HTML is a new way to inject markup. It needs its own escaping, a content security policy
in the page, and the privacy tests. People may share the unredacted page.

**Compatibility.** Output only. No schema change.

**Accept if** two maintainers show a real incident that the text timeline did not explain well.
**Real uses so far:** none known.
