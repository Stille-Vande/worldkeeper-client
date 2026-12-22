# Third-party notices

The GPL-3.0-only license applies to Worldkeeper's original code. It does not relicense third-party software, game binaries, modules, HAKs, TLKs, artwork or other community resources.

Dockerfiles reference upstream images and install dependencies separately. Their licenses and distribution requirements remain applicable:

| Component | Upstream information |
| --- | --- |
| NWN:EE server and NWNX image | [NWNX unified](https://github.com/nwnxee/unified) and the included upstream engine notices |
| NWSync tools (neverwinter.nim) | [Upstream project](https://github.com/niv/neverwinter.nim); [retained MIT notice](client/nwsync/LICENSE-neverwinter.txt) |
| MariaDB | [MariaDB licensing](https://mariadb.com/kb/en/licensing-faq/) |
| Python | [Python license](https://docs.python.org/3/license.html) |
| Flask | [Upstream project](https://github.com/pallets/flask) |
| Waitress | [Upstream project](https://github.com/Pylons/waitress) |
| Requests | [Upstream project](https://github.com/psf/requests) |
| tomlkit | [Upstream project](https://github.com/python-poetry/tomlkit) |
| PyMySQL | [Upstream project](https://github.com/PyMySQL/PyMySQL) |
| Playwright (tests only) | [Upstream project](https://github.com/microsoft/playwright-python) |

Alpine/Debian container packages carry their individual notices and licenses in their images and upstream distributions. Image references and build instructions do not grant additional rights to the NWN engine or community content. Consult upstream notices before redistributing images or assets.

`client/runtime/nwscript/nh_bridge.nss` and its compiled companion are Worldkeeper's own bridge; the corresponding source is included. No community module archive is included in this repository.

Release verification downloads a digest-pinned [GitHub CLI](https://github.com/cli/cli) into private temporary storage. Its upstream license applies. The binary is not bundled in Worldkeeper's archive. Development/CI uses [Gitleaks](https://github.com/gitleaks/gitleaks), [pip-audit](https://github.com/pypa/pip-audit) and [Bandit](https://github.com/PyCQA/bandit); these are not runtime services.

The optional NWNX Ruby plugin is rebuilt from the pinned official source using
Debian Ruby, with the small initialization patch in `client/runtime/ruby-init.patch`.
See [NWNX runtime notes](docs/NWNX.md). Ruby retains its upstream
[Ruby/BSD licenses](https://www.ruby-lang.org/en/about/license.txt).
The included Microsoft .NET runtime retains its [MIT license and third-party notices](https://github.com/dotnet/runtime/tree/main); those notices are included in `/usr/share/dotnet`.
