# Contributing to Worldkeeper

Thanks for taking an interest in Worldkeeper. You can help by fixing a bug, improving a guide, trying a release, or telling us where hosting a game feels harder than it should.

Start a [Discussion](https://github.com/Stille-Vande/worldkeeper-client/discussions) for questions, ideas and feedback. For a bug, open an issue with the client version, what you expected and what happened. Small examples make it much easier to help. Please keep credentials, saved games and private module files out of public posts; [security concerns have a private reporting route](SECURITY.md).

Changes contributed to this repository are licensed under GPL-3.0-only. Preserve existing third-party notices. Contributors must have the right to share their contributions; community module authors retain their own rights.

## Pull requests

The default branch, `main`, requires a pull request and passing GitHub Actions
checks: `unit (3.12)`, `unit (3.13)`, `browser` and `security`. The branch must be
up to date before merging. Force pushes and deletion are blocked, with no bypass
actors configured. These repository rules apply to maintainers too; a separate
reviewer's approval is not required for the sole maintainer to merge a change.

Develop on a separate branch, open a pull request and wait for its required
checks before merging. If a required job is renamed, update the repository rule
as part of that change. Release approval in `.github/release.json` follows this
same process; pull requests themselves cannot publish releases.

## Local checks

Use Python 3.12 or 3.13 for development. From your checkout:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r client/requirements.txt
python scripts/run_tests.py
```

The runner selects test classes defined in each fixture module, avoiding repeated inherited fixture suites. Tests mock Docker and HTTP and use temporary data. Do not point tests at a live installation or mount its Docker socket.

Optional browser tests use Playwright and synthetic API responses:

```sh
python -m pip install -r tests/requirements-browser.txt
python -m playwright install --with-deps chromium firefox
python scripts/run_browser_tests.py
```

Browser installation may require OS package privileges. Browser tests save only synthetic screenshots/results to ignored `test-results/` and exercise Chromium and Firefox. They do not establish engine or gameplay compatibility.

## Structure

- `client/`: installable payload, Dockerfiles, worker, console and game/NWSync support.
- `install.py`: checkout entry point; `client/install.py`: installation implementation.
- `uninstall.py`: standalone export-and-remove tool, also included in the client payload.
- `tests/`: isolated unit and browser fixtures. The GFF helper generates owned test resources.
- `scripts/`: local test and release-packaging tools.

## Release preparation

Use `python scripts/build_release.py` to create a source payload, `release.json` and `SHA256SUMS` under ignored `dist/`. Packaging includes this repository's license and third-party notices. Commit tracked source changes and review consistent versions in `client/install.py`, `client/worldkeeper/agent.py` and `client/worldkeeper/__init__.py` and test the candidate before publishing a new tag; never replace an existing release with different bytes under the same version.

The initial GitHub source release corresponds to deployed client 0.7.2. Its `client/` files are byte-for-byte identical to that original release. Additional repository documentation, licensing and portable test wrappers do not change the running client. Repackaging with license notices produces a distinct archive; it must not overwrite the previously distributed 0.7.2 archive.

CI uses read-only repository permissions, pinned action revisions, synthetic fixtures and no production credentials. Release publication remains an explicit maintainer action.

## Community-content policy

This repository implements provisioning, not automatic rewriting of original modules. Preserve original archives/resources and compiled scripts with SHA-256 provenance. Establish unmodified engine behavior first. Compiler diagnostics, old formats or deprecated declarations alone do not justify a repair. Any proposed repair needs reproducible defect evidence, authoritative API references, exact reversible changes, before/after checks and independently stated validation scopes. Relationships and chapter metadata need original author documentation. Do not submit community content without the author's applicable permission/license.

Maintainers approve a release through `.github/release.json` only after completing
the release checklist. The triggering main-branch commit is the exact source that
is tested, built and attested. Publishing, attestation and unprivileged build jobs
have separate permissions. See [the authoritative process](docs/RELEASES.md).
