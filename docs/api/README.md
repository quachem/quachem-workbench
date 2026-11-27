# The HTTP API contract

`openapi.json` is the OpenAPI 3.1 document of the workbench service's local HTTP API. It is generated from the API models in `src/qchem_workbench/api/models.py` and `src/qchem_workbench/api/editor_models.py` and the routes in `src/qchem_workbench/api/app.py` and `src/qchem_workbench/api/editor.py`, so edit those and regenerate the file instead of editing it by hand.

Regenerate it from the repository root with `python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json`. The file is written with sorted keys, a two-space indent and a trailing newline, so the same models always give the same file.

The test `test_the_published_openapi_document_equals_the_one_the_models_give` in `tests/unit/test_api_contract.py` fails when the committed file differs from the document the models give, and its message names the command above.

The browser interface generates its TypeScript types from this file.

A running service also serves the same document at `/api/v1/openapi.json`.
