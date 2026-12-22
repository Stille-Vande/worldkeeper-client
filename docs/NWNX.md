# NWNX plugins

Open **My servers → Manage → NWNX plugins**. Each row has a checkbox and a link
to the official documentation for the bundled version. Search by name or purpose.
Stop the world before saving. Changes take effect on its next start.

All **47 selectable plugins** from NWNX Unified commit
[`1ae87d0234183ab678b5ce6661456c8eca86e498`](https://github.com/nwnxee/unified/tree/1ae87d0234183ab678b5ce6661456c8eca86e498)
are included, alongside NWNX Core and the SWIG .NET support library (49 libraries
in total). This release is paired with NWN:EE 8193.37.17. It is a pinned bundle,
not an automatic download of whatever upstream publishes next.

Bundling does not enable every plugin. Existing module requirements and runtime
profiles retain their selections. ServerLogRedirector remains enabled by default.
A per-world override changes which libraries load without modifying the module,
HAKs, TLKs or compiled scripts. **Restore template plugins** removes those
overrides, restores the template's NWNX enable setting and clears the .NET path.
Private export/import preserves plugin selections and the .NET path.

The page displays the configured selection, not a claim that every selected
plugin initialized successfully. Check the server log after starting. A plugin
may require module scripts, resources or configuration before it does useful
work. Disabling a module's required plugin can break that module. Compiler is
intended for build jobs and exits the server after compiling; Experimental is
upstream experimental functionality. These are shipped but not enabled by default.

## Access and boundaries

Reading selections requires access to the world. Saving requires its
`world.settings` permission and a stopped server. The worker checks permissions
and the saved revision independently of the browser. Unknown plugin names,
non-boolean selections and arbitrary environment variables are rejected.
Existing unknown template names are retained and shown separately.

SQL cannot be disabled for a MariaDB world, nor can NWNX be switched off for that
world. For other worlds the global NWNX checkbox also disables live player tools.
No plugin selection adds host mounts, a Docker socket or published ports. Plugins
run inside the existing unprivileged game container with that world's files and
resource limits. They execute native code with the game's authority: a checkbox
is not an isolation boundary between a plugin and the game's data.

HTTPClient, Redis, Metrics_InfluxDB and WebHook can contact services chosen by
module code/configuration. Worldkeeper does not create those services or provide
an arbitrary environment-variable editor. Their upstream documentation describes
additional configuration; the checkbox alone does not configure external services.

## Ruby and .NET

Ruby uses Debian 13's maintained Ruby 3.3 packages. Its native NWNX library is
rebuilt from the exact upstream source archive, checked by SHA-256. Build tools
and source are kept out of the final runtime image.

An unmodified rebuild reproduced `NoMethodError: undefined method now for class
Time` while RubyGems initialized. The small, visible
[`ruby-init.patch`](../client/runtime/ruby-init.patch) initializes Ruby's built-in
prelude via `ruby_options`, checks the compiled empty node, and runs it with
`ruby_exec_node`, which returns instead of exiting nwserver. It also initializes
the argument array passed to `ruby_sysinit`. This follows Ruby's documented
[embedding API](https://docs.ruby-lang.org/capi/en/master/de/d43/group__embed.html)
and its [prelude initialization discussion](https://bugs.ruby-lang.org/issues/7424).
It changes interpreter startup only; no community content is repaired or rewritten.
The source archive remains pinned and the patch is independently inspectable.

The .NET runtime is copied from a digest-pinned official Microsoft .NET 10 image.
The SDK, compilers and older .NET runtimes are not included. An administrator can
place their precompiled assembly and `.runtimeconfig.json` beneath the world's
home directory, then set its relative assembly path, without `.dll`, in the NWNX
tab (for example `dotnet/NWN`). The worker rejects paths outside that world and
symlinks. Custom assembly uploads or host command execution are not exposed.
The entrypoint uses upstream's `NWN.Internal.Bootstrap` convention. The modern
`static void Bootstrap()` callback is selected by default; the .NET section also
provides the upstream legacy bootstrap switch for older assemblies. Applications
targeting older .NET releases need their own compatibility review; Worldkeeper
does not force major-version runtime roll-forward.

## Reproducing the runtime check

```sh
docker build -t worldkeeper-nwnx-test client/runtime
python3 tests/nwnx_runtime_smoke.py --image worldkeeper-nwnx-test
```

This optional developer test uses only synthetic Ruby and C# fixtures and owned,
disposable containers. A pinned SDK image compiles the fixture with networking
disabled. It checks the complete library inventory, dynamic dependencies, Ruby's
standard library and a .NET bootstrap callback in the actual NWN server process.
The test intentionally requests a nonexistent module so the server exits after
initialization. It is **not** module startup, player entry or gameplay validation.
Ordinary unit and browser tests do not need game assets or this SDK.

Runtime package advisory scans are not clean-bill-of-health guarantees. The added
Ruby dependencies have remaining Debian advisories without fixed stable packages;
these are recorded with scope, mitigation and review dates in the private
maintenance assessment. Ruby remains disabled unless selected, and its code runs
with the game container's authority. Enabling interpreter or network plugins
extends what a module can do inside that container. No claim of exhaustive plugin
compatibility or vulnerability-free runtime is made.
