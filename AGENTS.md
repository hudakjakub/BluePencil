# Blue Pencil development

## GitHub Actions budget

- Develop on private `origin` (BluePencil-Development). Push to `public` (BluePencil) only when publishing reviewed release source or an explicitly requested public change. Check the outgoing history before publishing.
- Run `.venv\Scripts\python.exe -m unittest discover -v` locally before pushing to private `main`. Keep automatic Windows tests on pull requests and public code pushes. Skip redundant builds for documentation changes.
- Build portable EXEs only on manual dispatch or a matching `vMAJOR.MINOR.PATCH` release tag. Build Store MSIX packages on manual dispatch. Use local builds for routine checks.
- Set `retention-days: 1` on every temporary package upload. Download needed artifacts promptly. Keep public release assets and corresponding source tags available.
- When investigating quota usage, check artifacts, caches and runner time separately. Obtain approval before permanently deleting existing artifacts and verify release assets afterward.

## Versioning

Increment `VERSION` in `bluepencil/app_info.py`, update `docs/CHANGELOG.md` and commit each change. Keep release tags aligned with the version. See [development and release instructions](docs/development.md).
