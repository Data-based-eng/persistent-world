# Build backend hash pinning waiver

The build backend in `pyproject.toml` is pinned by exact version:
`setuptools==80.9.0` and `wheel==0.45.1`.

Hash pinning is waived for the build backend, for this reason: the
`build-system.requires` entries defined by PEP 517 and PEP 518 are
version specifiers only. That mechanism has no field for a package
hash, and build front ends do not verify hashes for build-system
requirements. There is therefore no supported way to pin a hash for
the build backend in `pyproject.toml`.

Exact version pinning is the strongest pinning that mechanism
supports, and it is the mechanism used here. Runtime and development
dependencies are also pinned by exact version in `pyproject.toml`
and `requirements.txt`.
