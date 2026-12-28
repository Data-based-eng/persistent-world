# Requirements hash pinning waiver

The runtime dependency in `requirements.txt` is pinned by exact
version: `numpy==2.5.5`. The development dependency in
`pyproject.toml` is likewise pinned by exact version.

Hash pinning is waived for `requirements.txt`, for this reason: pip
verifies a hashed requirement only in require-hashes mode, and that
mode requires the hash of every distribution artifact that could be
selected. NumPy publishes separate wheels for many platforms and
Python versions, so a complete and correct hash set for this one
dependency is a long, platform-specific list that must be regenerated
and re-verified on every version change, and an incomplete list makes
the install fail on the platforms it omits. For a single-file
prototype installed into a local virtual environment, that fragility
costs more than the protection it adds.

Exact version pinning is the mechanism used here instead. If this
prototype is ever deployed beyond a local virtual environment, this
waiver should be revisited and a generated, verified hash set (for
example from a lock file tool) should replace it.
