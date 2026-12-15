# Storage and future notes integration

`catalog.md` in an administrator-selected private directory is the canonical store.
Its bounded JSON frontmatter has `schemaVersion`, `revision`, `titles`, `lists` and
`operationIds`. The trailing Markdown body is preserved byte-for-byte, never sent
in a catalog response. The HTTP projection excludes the operation ledger.

Title fields: UUID `id`, `title`, `type` (`movie`/`series`), nullable `year`, manual
`platform`, `contexts` (`self`/`together`/`family`), `status`, nullable `rating`,
`comment`, HTTP(S) `sourceUrl`, and `archived`. Status is unknown/planned/watching/
watched/dropped; rating is null/loved/liked/neutral/disliked. Text is plain data,
not HTML or instructions. No automatic third-party URL fetch occurs.

Each context owns an ordered list of title UUIDs. The same title can have different
priorities across contexts without duplicating its metadata. Archive retains list
membership and order but hides the title; restore does not invent a viewing state.

New operation UUIDs and a base revision are validated under the store lock. Duplicate
operations return the current projection. New stale operations return a conflict;
the client must ask the user before discarding or reapplying local edits. Operation
markers are retained rather than evicted. At capacity (20,000 markers / 2,000 titles /
5 MiB document), writes fail closed: explicit reviewed maintenance is required.

The app combines a thread lock and POSIX file lock, writes a private temporary file,
fsyncs and atomically replaces the catalog, and detects observed external changes.
These controls do not make arbitrary non-cooperating editors transactional. Stop the
server for direct edits or restores. Keep the existing Markdown body and schema intact.

## Export/import

```sh
python3 -m app export-json --data-dir ./runtime-data --output /secure/location/catalog-backup.json
python3 -m app import-json --data-dir ./runtime-data /secure/location/catalog-backup.json
```

The CLI backup is the full schema including operation markers, but not the Markdown
body. Browser export is the public catalog projection, not a complete restore backup;
it intentionally omits operation markers. Do not assume the two formats interchangeable.
Import validates input, preserves existing dedup markers and advances the destination
revision. It does not silently overwrite an unrecognized Markdown file.

A future one-time importer for an existing notes collection must be approved against
an explicit file/field allowlist, use a read-only source snapshot, deduplicate identities
and present a preview. This public repository contains no real notes or inferred history.
The initial import and ongoing bidirectional mapping are different milestones.
