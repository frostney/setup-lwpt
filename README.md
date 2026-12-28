# Set up LWPT

Install a specific [LWPT](https://github.com/frostney/lwpt) release in
GitHub Actions. Setup downloads the archive for the runner, compares its
SHA-256 with the matching entry in that release's checksum file, and checks
the extracted executable's version. A later step can run `lwpt` from any
directory, even before checkout.

```yaml
steps:
  - uses: frostney/setup-lwpt@main
    with:
      version: '0.11.0'
  - run: lwpt --version
```

For a reproducible workflow, replace `main` with the full commit SHA of the
action you reviewed. Pin the CLI separately. Your project's `testing`
dependency can stay at a different release. The checksum comes from the
same release as the executable and detects an archive that differs from the
publisher's listed bytes.

| Input | Meaning |
| --- | --- |
| `version` | Required. An exact LWPT release in `MAJOR.MINOR.PATCH` form with published checksums. |
| `windows-target` | Windows only. `i386-win32` or `x86_64-win64`. Defaults to the runner architecture. An x64 runner can exercise both in separate jobs. |
| `windows-fpc-root` | Windows only. Absolute drive path of an existing FPC 3.2.2 installation without semicolons or newlines. Omit to install only LWPT. |

## Windows with Free Pascal

After installing the 32-bit compiler and its Win64 cross compiler, a job can
select Win64 while host tools continue to use the 32-bit compiler.

```yaml
- uses: frostney/setup-lwpt@main
  with:
    version: '0.11.0'
    windows-target: x86_64-win64
    windows-fpc-root: 'C:\fpc322'
- run: lwpt --version
```

The installation needs `bin/i386-win32/fpc.exe`, `instantfpc.exe` and, for
Win64, `ppcrossx64.exe`. Setup adds that directory to PATH and exports
`LWPT_FPC`, `LWPT_INSTANTFPC` and `LWPT_FPC_UNIT_PATHS` to later steps. All
unit paths come from `units/<target>`. Install the RTL, FCL (including
JSON, network and web), paszlib and hash units for that target.

## Runners

Supported release assets cover Linux and macOS on x64 and arm64, plus
Windows x86 and x64. Use a runner with Bash (Git Bash on Windows), curl
7.71 or later, awk, grep, mktemp, sha256sum or shasum, and tar. Windows needs the built-in
`System32/tar.exe` with ZIP support and Git Bash's cygpath. GitHub-hosted runners provide these tools.

The caller installs its compiler, checks out the project and chooses when
to run `lwpt install --frozen`, `lwpt build` or `lwpt test`. Setup leaves
the workspace and package cache alone.

See [Contributing](CONTRIBUTING.md) to run the checks.
