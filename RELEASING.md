# Releasing Quachem Workbench

This checklist applies to every release. Replace X.Y.Z with the new version. The website repository is quachem/quachem-website, and its `APP_REF` constant (in `scripts/app-ref.mjs`) names the app release its docs describe.

1. Start from a clean `main` with the host tests green on all three operating systems, and run `python -m uv run --extra app pytest -q` locally.
2. Set the version to X.Y.Z in every place it is declared. The engine image tag default (`qcw-engine:X.Y.Z`) follows `__version__` automatically in `cli/main.py`, `service/settings.py` and `validation/__main__.py`, so it needs no edit. README prose, help texts, the docs and the website name no current version, and the README badge reads the latest GitHub release, so none of them needs an edit. `tests/unit/test_package.py` fails if any place below differs from `__version__`.
   - `src/qchem_workbench/__init__.py`, the `__version__` string, which the API, the CLI and the engine image tag read.
   - `web/app/package.json` (its `version` and its `@qcw/editor` dependency) and `web/editor/package.json`, and their entries in `web/package-lock.json` (run `npm install --package-lock-only` in `web`).
   - The `VERSION` constant in `web/app/src/api/mock/mockApi.ts`.
3. Regenerate the published files that embed the version or the interface. The tests fail when a file is out of date, and each failure names the command.
   - `python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json` for the OpenAPI document, whose `info.version` and engine image default change.
   - `python -m uv run --extra app qcw schemas --write docs/schemas` for the JSON schemas, one of which holds the engine image default.
   - `python -m uv run --extra app python scripts/cli_reference.py docs/cli-reference.json` for the list of commands and options that the website's docs check reads.
   - `npm run gen:api --workspace @qcw/app` and `npm run gen:api --workspace @qcw/editor` in `web`, after the OpenAPI document, for the web API types in `src/api/schema.d.ts`, which hold the engine image default.
4. Add the X.Y.Z entry at the top of `CHANGELOG.md`, and write the GitHub release notes in the same words. State a capability only when a test or benchmark shows it, and name which one.
5. Retake the screenshots when a screen changed since the last release: run `npm run screens` in `web/app` for the app's screens, and retake the website's images in `src/assets/screens` of the website repository from the demo service (`qcw start --demo`) with the `stub` target.
6. Update the website docs for everything new or changed in the release, under `src/content/docs/docs/` and in the landing and roadmap pages. Describe the current release without its number, and link to the latest release where a page needs one.
7. Run `python -m uv run --extra app pytest -q` and `python -m uv run --extra app ruff check` in the app repository, commit the release changes on a branch with a message that names the version, push it, and merge it into `main` through a pull request, because `main` is protected.
8. Tag the merge commit on `main` `vX.Y.Z`, push the tag, and publish the GitHub release with the notes from step 4: `git tag vX.Y.Z`, `git push origin vX.Y.Z`, then `gh release create vX.Y.Z --repo quachem/quachem-workbench --title "Quachem Workbench X.Y.Z" --notes-file <notes file>`. Add `--prerelease` while the version is below 1.0.0.
9. In the website repository, set `APP_REF` in `scripts/app-ref.mjs` to `vX.Y.Z`, run `npm run chemistry-review` to regenerate the chemistry review page from the tagged packet, then run `npm run build`, `npm run check-links` and `npm run check-docs`. The docs check reports each `qcw` command, option or version in the pages that the tagged app does not match, so fix those pages first. Commit the constant, the page and the doc fixes together on a branch, and merge it into `main` through a pull request.
10. Check that continuous integration is green in both repositories for the pushed commits: `gh run list --repo quachem/quachem-workbench --limit 3` and `gh run list --repo quachem/quachem-website --limit 3`.
