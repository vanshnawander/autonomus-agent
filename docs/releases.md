# Versions and releases

The version you are running is at the bottom of the dashboard's sidebar, and in `GET /health`. The menu beside the site title switches this documentation between versions: **latest** is the newest release, **dev** is what is on `master` now.

## What the numbers mean

Versions are `major.minor.patch`.

| Part | Goes up when |
|---|---|
| patch, 0.1.**1** | Something is fixed. |
| minor, 0.**2**.0 | Something is added. Before 1.0 it can also change settings or the HTTP API; the notes say so. |
| major, **1**.0.0 | The settings, the API and the run folders are stable enough to rely on. |

## Publish a version

1. While working, describe each change under `## Unreleased` in `CHANGELOG.md`.
2. Run `python scripts/version.py set 0.2.0`. It updates the number everywhere and dates the notes.
3. Open a pull request and merge it into `master`.

The merge does the rest: it creates the tag `v0.2.0`, a GitHub release with those notes, and the documentation for that version. A merge that doesn't change the number only updates the **dev** documentation.

`python scripts/version.py check` reports files that disagree. The tests and every pull request run it too.

--8<-- "CHANGELOG.md:2"
