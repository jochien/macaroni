# Contributing to Macaroni

## Development workflow (branch → PR → release)

We don't commit features straight to `main`. The cycle:

1. **Branch** off `main`:
   ```bash
   git checkout main && git pull
   git checkout -b feat/<short-name>     # or fix/…, docs/…, chore/…
   ```
2. **Build + test** locally:
   ```bash
   scripts/setup.sh          # Python >=3.10; builds .venv, installs -e ".[dev]"
   .venv/bin/pytest -q
   ```
   (`setup.sh` picks a suitable Python for you; on machines whose default
   `python3` is older than 3.10 it falls back with install hints.)
3. **Commit** with a clear message (Conventional Commits):
   `feat(serve): …`, `fix(listen): …`, `docs: …`, `chore: …`.
4. **Push + open a PR**:
   ```bash
   git push -u origin feat/<short-name>
   gh pr create --fill        # or add --title/--body
   ```
5. **Review the diff**, ensure tests pass, then **merge** (squash):
   ```bash
   gh pr merge --squash --delete-branch
   ```
6. **Update the changelog** under `[Unreleased]` as you go.

## Versioning (SemVer)

We follow [Semantic Versioning](https://semver.org): `MAJOR.MINOR.PATCH`.
- **PATCH** — bug fixes, no API change.
- **MINOR** — new features, backward compatible (e.g. a new `roni` subcommand).
- **MAJOR** — breaking changes.

### Cutting a release
1. Move `[Unreleased]` notes into a new `## [X.Y.Z] - YYYY-MM-DD` section in
   [CHANGELOG.md](CHANGELOG.md).
2. Bump the version in **two** places: `pyproject.toml` and
   `src/macaroni/__init__.py` (`__version__`).
3. Commit (`chore(release): vX.Y.Z`), then tag and push:
   ```bash
   git tag -a vX.Y.Z -m "vX.Y.Z"
   git push origin main --tags
   gh release create vX.Y.Z --notes-from-tag   # optional GitHub Release
   ```

The version notes live in `CHANGELOG.md`; the git **tags** mark the exact commit
of each release so you can always `git checkout vX.Y.Z`.

## Tests
- Add tests under `tests/` for new behavior. Pure logic (no DB/network) is
  preferred so the suite stays fast and runs in CI.
- Run `pytest -q` before opening a PR.
