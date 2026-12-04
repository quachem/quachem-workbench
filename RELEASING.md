# Releasing Quachem Workbench

This checklist applies to every release. Replace X.Y.Z with the new version. The website repository is quachem/quachem-website, and its `APP_REF` constant (in `scripts/app-ref.mjs`) names the app release its docs describe.

1. Start from a clean `main` with the host tests green on all three operating systems, and run `python -m uv run --extra app pytest -q` locally.
2. Set the version to X.Y.Z in every place it is declared. The engine image has its own version, `ENGINE_VERSION`, so the default image `qcw-engine:<ENGINE_VERSION>` does not change with X.Y.Z (see "The engine version" below). README prose, help texts, the docs and the website name no current version, and the README badge reads the latest GitHub release, so none of them needs an edit. `tests/unit/test_package.py` fails if any place below differs from `__version__`.
   - `src/qchem_workbench/__init__.py`, the `__version__` string, which the API and the CLI read.
   - `web/app/package.json` (its `version` and its `@qcw/editor` dependency) and `web/editor/package.json`, and their entries in `web/package-lock.json` (run `npm install --package-lock-only` in `web`).
   - The `VERSION` constant in `web/app/src/api/mock/mockApi.ts`.
3. Regenerate the published files that embed the version or the interface. The tests fail when a file is out of date, and each failure names the command.
   - `python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json` for the OpenAPI document, whose `info.version` and engine image default change.
   - `python -m uv run --extra app qcw schemas --write docs/schemas` for the JSON schemas, one of which holds the engine image default.
   - `python -m uv run --extra app python scripts/cli_reference.py docs/cli-reference.json` for the list of commands and options that the website's docs check reads.
   - `npm run gen:api --workspace @qcw/app` and `npm run gen:api --workspace @qcw/editor` in `web`, after the OpenAPI document, for the web API types in `src/api/schema.d.ts`, which hold the engine image default.
4. Add the X.Y.Z entry at the top of `CHANGELOG.md`, and write the GitHub release notes in the same words. State a capability only when a test or benchmark shows it, and name which one. Say whether the release needs `qcw engine build`: it does only when `ENGINE_VERSION` changed since the last release.
5. Retake the screenshots when a screen changed since the last release: run `npm run screens` in `web/app` for the app's screens, and retake the website's images in `src/assets/screens` of the website repository from the demo service (`qcw start --demo`) with the `stub` target.
6. Update the website docs for everything new or changed in the release, under `src/content/docs/docs/` and in the landing and roadmap pages. Describe the current release without its number, and link to the latest release where a page needs one. Move the items of the roadmap's "Done since the latest release" list (`src/pages/roadmap.astro`) into the release notes, and empty that list, keeping its empty-state text.
7. Run `python -m uv run --extra app pytest -q` and `python -m uv run --extra app ruff check` in the app repository, commit the release changes on a branch with a message that names the version, push it, and merge it into `main` through a pull request, because `main` is protected.
8. Tag the merge commit on `main` `vX.Y.Z`, push the tag, and publish the GitHub release with the notes from step 4: `git tag vX.Y.Z`, `git push origin vX.Y.Z`, then `gh release create vX.Y.Z --repo quachem/quachem-workbench --title "Quachem Workbench X.Y.Z" --notes-file <notes file>`. Add `--prerelease` while the version is below 1.0.0.
9. In the website repository, set `APP_REF` in `scripts/app-ref.mjs` to `vX.Y.Z`, run `npm run chemistry-review` to regenerate the chemistry review page from the tagged packet, then run `npm run build`, `npm run check-links` and `npm run check-docs`. The docs check reports each `qcw` command, option or version in the pages that the tagged app does not match, so fix those pages first. Commit the constant, the page and the doc fixes together on a branch, and merge it into `main` through a pull request.
10. Check that continuous integration is green in both repositories for the pushed commits: `gh run list --repo quachem/quachem-workbench --limit 3` and `gh run list --repo quachem/quachem-website --limit 3`.
11. Keep the GitHub release notes and the `CHANGELOG.md` entry current after the release. When a later finding changes what they state, edit both with `gh release edit vX.Y.Z --repo quachem/quachem-workbench --notes-file <notes file>` and a pull request for the changelog.

## The engine version

`ENGINE_VERSION` in `src/qchem_workbench/__init__.py` versions the engine image separately from the workbench, and the default image is `qcw-engine:<ENGINE_VERSION>`. `qcw engine build` tags that image, and remote targets name their copies by image ID, so an image built for an earlier release stays valid on every target.

- The engine's build inputs are everything under `container/engine/` and the Python modules that the job runner imports, with the data files beside them. `ENGINE_INPUTS_SHA256` records their hash, and `tests/invariants/test_engine_version.py` says how it is computed.
- When those inputs change, the test `test_the_engine_version_changes_whenever_the_engine_build_inputs_change` fails and prints the new hash. Bump `ENGINE_VERSION` if the current one has shipped in a release; if no release has shipped it yet, keep it and update only the hash. Either way, set `ENGINE_INPUTS_SHA256` to the printed hash. When the version changes, set the `ENGINE_VERSION` constant in `web/app/src/api/mock/mockApi.ts` to match. Regenerate the published files by step 3, because the engine image default changes in them.
- A release whose engine inputs are unchanged keeps `ENGINE_VERSION`, and researchers need no `qcw engine build` for it, which saves about half an hour.
