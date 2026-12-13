# Publish releases from tags, with PyPI trusted publishing

Decided 2026-12-13 (issues 0044, 0048).

0.1.0 and 0.1.1 were uploaded by hand, before the commit carrying their version existed, and
nothing tied a release's commit, tag and upload together. Releasing 0.2.0 by hand showed what can
go wrong: a working checkout's `.quality/dist/` held stale files under the release's filenames,
and an sdist built there packed untracked files. PyPI never accepts a filename twice, so either
mistake would have been permanent.

A release is now a version tag on `main`, such as `v0.3.0`. Pushing a tag matching `v[0-9]*` runs
`.github/workflows/publish.yml`, which checks that the tag names `project.version` and points at a
commit on `main`, runs `make quality` on that commit in a clean checkout, and uploads the files
that run built. It authenticates with PyPI trusted publishing: PyPI trusts this repository's
workflow and `pypi` environment, and exchanges the job's OpenID Connect token for an upload token
that lasts minutes. No PyPI token is stored in GitHub or on a developer's machine. Only the upload
job holds `id-token: write`; the build job reads the repository and nothing else.

## Considered options

- **Upload by hand with an API token:** how 0.1.x and 0.2.0 were released. Every release depends
  on building from the right, clean commit, and a long-lived token sits on a laptop.
- **An API token as a GitHub secret:** automates the upload, but a leaked token can publish
  anything, from anywhere, until revoked.
- **Publish when a GitHub release is published:** ties publishing to a step in the web UI; the
  tag is what names the commit.
- **Upload the files `dev`'s CI already built:** saves one build, but the files would come from a
  different run than the tag's, and workflow artifacts expire.

## Consequences

- Publishing needs one-time setup outside the repository: a trusted publisher on PyPI for
  `snek-tui` (`ned2/snek`, workflow `publish.yml`, environment `pypi`) and a GitHub environment
  named `pypi`, which can also require an approval before the upload runs. PyPI's publisher
  must name the environment: left blank, it would also trust a run that skipped it.
- The workflow trigger, the `pypi` environment's deployment rule and the tag ruleset all use
  `v[0-9]*`. It matches release and pre-release tags but not other names starting with `v`,
  and it means the same in all three, whose pattern syntaxes differ. A stricter pattern such as
  `v[0-9]+.[0-9]+.[0-9]+` would work only in the trigger and would exclude pre-releases. The
  exact check against `project.version` is what guards publishing.
- Renaming `publish.yml` or the `pypi` environment breaks publishing until PyPI's trusted
  publisher is changed to match.
- The workflow checks that the tag is on `main`, not that CI passed there. The release procedure
  in README pushes the commit to `dev` and waits for CI first, and a ruleset requiring the
  `quality` checks on `main` (issue 0044) enforces it.
- The GitHub release and its notes stay a manual step, after the publish workflow succeeds.
