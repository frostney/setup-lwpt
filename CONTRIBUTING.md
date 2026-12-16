# Contributing

Open a pull request with the consumer behavior you changed. Run the offline
fixtures and lint the installer and workflow before publishing.

```sh
python3 -m unittest discover -s tests
shellcheck scripts/install.sh
actionlint
git diff --check
```

The CI matrix exercises the composite action with real release assets. The
Windows probes compile a small program with the selected target's JSON units
and check its pointer width. Keep installation and the probe in separate
steps so the probe sees exactly what consumers get. Let all jobs pass
before merging.
