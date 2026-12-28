# Requirements hash pinning waiver

Scope: this waiver covers every exact-version pin in this
repository, namely

- `requirements.txt`: `numpy==2.5.5` (runtime);
- `pyproject.toml` project dependencies: `numpy==2.5.5` (runtime);
- `pyproject.toml` optional `dev` and `test` dependencies:
  `pytest==9.2.0`;
- `pyproject.toml` build-system requirements: `setuptools==80.9.0`
  and `wheel==0.45.1` (also covered by
  `docs/BUILD_BACKEND_WAIVER.md`, which records that the build-system
  mechanism has no hash field at all).

For the `pyproject.toml` pins there is a further reason, stated
plainly: project dependencies and optional dependencies in
`pyproject.toml` are declared in the PEP 621 `[project]` table as
PEP 508 requirement strings, which express a name and a version
specifier and have no field for a hash, and the same is true of the
PEP 518 build-system requires list. Hash pinning is therefore not
expressible in `pyproject.toml` at all, for any dependency.

Hash pinning is waived for these pins, for this reason. In pip's
require-hashes mode, pip compares the artifact it downloads against
the `--hash` values listed for that requirement and refuses the
install if none of them matches. A hashed requirements entry must
therefore list a hash for every artifact an install might select:
for NumPy that is one wheel per supported platform and Python
version, plus the source distribution. That is a long list, it
changes with every version, and any artifact whose hash is missing
from the list cannot be installed at all. For a single-file
prototype installed into a local virtual environment, that fragility
costs more than the protection it adds.

Exact version pinning is the mechanism used here instead. If this
prototype is ever deployed beyond a local virtual environment, this
waiver should be revisited and a generated, verified hash set (for
example from a lock file tool) should replace it.
