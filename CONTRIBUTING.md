# Contributing

Open an issue for a reproducible client bug or a focused improvement. Use the [private reporting process](SECURITY.md) for vulnerabilities. Keep credentials, saved games and third-party module content out of issues and pull requests.

Changes contributed to this repository are licensed under GPL-3.0-only. Preserve existing third-party notices. Contributors must have the right to share their contributions; community module authors retain their own rights.

## Local checks

Use Python 3.12 or 3.13 for development. Create a virtual environment, install `client/requirements.txt`, then run:

```sh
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

Use `python scripts/build_release.py` to create a source payload, `release.json` and `SHA256SUMS` under ignored `dist/`. Packaging includes this repository's license and third-party notices. Review version changes in `client/install.py` and test the candidate before publishing a new tag; never replace an existing release with different bytes under the same version.

The initial GitHub source release corresponds to deployed client 0.7.2. Its `client/` files are byte-for-byte identical to that original release. Additional repository documentation, licensing and portable test wrappers do not change the running client. Repackaging with license notices produces a distinct archive; it must not overwrite the previously distributed 0.7.2 archive.

CI uses read-only repository permissions, pinned action revisions, synthetic fixtures and no production credentials. Release publication remains an explicit maintainer action.

## Community-content policy

This repository implements provisioning, not automatic rewriting of original modules. Preserve original archives/resources and compiled scripts with SHA-256 provenance. Establish unmodified engine behavior first. Compiler diagnostics, old formats or deprecated declarations alone do not justify a repair. Any proposed repair needs reproducible defect evidence, authoritative API references, exact reversible changes, before/after checks and independently stated validation scopes. Relationships and chapter metadata need original author documentation. Do not submit community content without the author's applicable permission/license.

Maintainers publish through `.github/release.json`: record the exact source commit,
version and pre-release flag on main. The release workflow requires successful
main-branch Client checks for that commit, builds its deterministic package, and
never replaces existing release bytes. Promote the same candidate by changing
only the pre-release flag after installation verification. Only this publication
job has contents-write permission; pull-request checks remain read-only.
