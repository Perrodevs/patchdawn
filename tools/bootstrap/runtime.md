# Should PatchDawn carry Python?

A separate runtime would help people who have only an older system interpreter. Keep the source installer available. Decide on a bundled edition after testing a signed prototype on a clean machine for each supported architecture.

## Local size experiment

Run `python3 -I -B tools/bootstrap/size_probe.py` under a trusted Python. The probe assembles a ZIP in memory and discards it without executing or installing its contents. It measures the interpreter, framework or shared library when available, Python modules and native extension modules. It omits third-party packages, tests, caches, ensurepip, external libraries, data files, signing material and PatchDawn itself.

| Local macOS arm64 runtime | Entries | Raw bytes | Deflated ZIP bytes |
| --- | ---: | ---: | ---: |
| CPython 3.14.10 | 795 | 25,538,868 | 7,121,463 |
| CPython 3.15.2 | 835 | 26,926,407 | 7,516,484 |

Budget at least another 7 MiB or so in downloads for these builds. These samples do not establish the final size or prove the runtime is relocatable. The current updater caps a ZIP at 16 MiB. Measure the complete artifact before choosing a transport.

## Release cost and risk

- macOS would need a relocatable framework and all linked dependencies. Test the module search path and TLS trust store after relocation. Sign nested native files and the final package, notarize it, and test its first launch from a quarantined download on each architecture.
- Linux needs separate compatibility tests for each CPU and libc target. Check dependency licenses, include notices and publish a signed manifest of exact input builds and hashes. Keep the current source archive as the portable option.
- Track security updates for Python, OpenSSL, SQLite and each additional library. Version the launcher and runtime as a pair and use a verified atomic switch. Keep the prior pair for rollback. A runtime-only security fix must be publishable even if PatchDawn itself is unchanged.
- Windows remains an investigation. The current launcher relies on POSIX shell execution, flock, file descriptors and Unix permission checks. A Windows port would need signed executables, native lock and replacement semantics, ACL checks, safe handling of reparse points, and a reviewed process isolation strategy. No Windows support was tested or added.
