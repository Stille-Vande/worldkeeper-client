# Worldkeeper

**Host a Neverwinter Nights adventure with friends, or give your persistent world a home.**

Worldkeeper brings your NWN: Enhanced Edition servers into one web console. Browse adventures and persistent worlds, bring your own module, and look after your games from your browser. It runs on your Linux machine, with Docker handling the containers underneath.

NWN's community has spent decades making worlds worth playing. Worldkeeper helps with the work of getting those worlds running and keeping them around for the next session.

[Get started](#get-started) · [Browse adventures](https://adventures.dungeon-master.ai/) · [Browse persistent worlds](https://worlds.dungeon-master.ai/) · [Ask a question](https://github.com/Stille-Vande/worldkeeper-client/discussions)

## What you can do

- **Find your next game.** Browse the adventure and persistent-world libraries, save favorites, and download a module with the files its template needs. Player downloads have their own link, so your group can get ready too.
- **Bring your own world.** Upload a module, folder or ZIP. The guided setup helps you check HAKs and TLKs, choose server options, and save a template you can use again.
- **Run things from your browser.** Start and stop servers, adjust world settings, read logs, and manage players where the module supports it. NWNX plugins have checkboxes and links to their documentation.
- **Keep a collection ready to play.** Install several worlds and run one at a time. Archive a world between campaigns, keep its progress, and bring it back when your group returns.
- **Take your games with you.** Back up progress and export or import worlds, including supported local databases. The removal tool offers to save your worlds before uninstalling.
- **Share the administration.** Create local accounts and choose who can manage which servers. Your group doesn't need an external account service to sign in.
- **Make it your own.** Pick from six themes, use optional NWSync for player resources, and install client updates from the console when you're ready.

Hosting your own PW? You can switch off both public directories and use Worldkeeper just for your own modules. Local server management keeps working, and update checks happen when you request them. Your private modules, accounts and saves stay on your host.

## Get started

You'll need **Linux x86-64**, **Git**, **Python 3.9 or newer**, **Docker Engine** and the **Docker Compose plugin**. Players connect using Neverwinter Nights: Enhanced Edition.

```sh
git clone https://github.com/Stille-Vande/worldkeeper-client.git
cd worldkeeper-client
python3 install.py
```

The installer downloads and verifies the published GitHub release, then asks for administrator access to set up Worldkeeper.

1. Open **https://127.0.0.1:5121** on the host. Setup creates a local HTTPS certificate; follow the [certificate guidance](client/README.md#nwsync-and-encryption) to trust it or use your own.
2. Enter the one-time setup key from `/opt/worldkeeper/access.txt`, then create your local administrator account.
3. Choose an adventure, a persistent world, or **My modules → Add your module**. Review the setup, provision the server, and press **Start** when you're ready.

Using a headless server or connecting from another computer? The [administration guide](client/README.md) covers LAN access, networking and setup. The stack uses **TCP 5121** for administration and optional NWSync, and **UDP 5121** for the active game. The installer leaves Docker installation and firewall rules to you.

Once you're set up, **Client & updates** handles updates. To uninstall, run `sudo python3 uninstall.py` from your checkout; it offers backups first. See the [update and recovery guide](docs/RECOVERY.md) for older installations and recovery options.

## About the modules

The library brings together work by NWN community authors. Original editions preserve their files; any compatibility changes belong in a separate, documented edition. A deployment template helps get a module onto a server, but doesn't mean every quest or multiplayer session has been tested. Check each listing's validation details when choosing a game.

## Help, ideas and contributions

Have a question, a world you're trying to host, or an idea for making the client better? Come by [Discussions](https://github.com/Stille-Vande/worldkeeper-client/discussions). If something isn't working, [open an issue](https://github.com/Stille-Vande/worldkeeper-client/issues) and tell us what happened.

Code, documentation fixes and feedback are all welcome. [Contributing](CONTRIBUTING.md) explains how to get started and run the tests.

## Under the hood

Worldkeeper is open source, including its installers, Docker definitions, update tools and application code. Releases are built on GitHub and checked against their published build provenance during installation and updates.

The management worker controls Docker, which gives it host-administrator authority. Give console access to people you trust and keep your host updated. Catalog downloads, installation and requested updates use the internet; turning off the directories isn't a network firewall. The guides below explain the details.

| Guide | What's inside |
| --- | --- |
| [Administration](client/README.md) | Setup, settings, accounts, your own modules and everyday use |
| [NWNX plugins](docs/NWNX.md) | Included plugins, configuration and module requirements |
| [Backups and recovery](docs/RECOVERY.md) | Updates, backups and getting running again |
| [Architecture](docs/ARCHITECTURE.md) | What each container does and how they fit together |
| [Network connections](docs/NETWORK.md) | Where the client connects and why |
| [Releases and verification](docs/RELEASES.md) | How releases are built, installed and verified |
| [Security](SECURITY.md) | Reporting a concern and the scope of our checks |
| [Changelog](CHANGELOG.md) | What's new in each version |

## License

Worldkeeper is free, open-source software under [GPLv3](LICENSE) (`GPL-3.0-only`). Community modules and other bundled components keep their own licenses; see [third-party notices](THIRD_PARTY_NOTICES.md). Neverwinter Nights belongs to its respective owners; Worldkeeper is a community project and isn't affiliated with them.

Copyright (C) 2026 Stille-Vande and Worldkeeper contributors.
