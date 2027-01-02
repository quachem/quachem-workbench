"""Runs a validation profile and collects its results into one JSON document."""

import json
from datetime import UTC, datetime
from pathlib import Path

from ..core.methods import UV_VIS_METHODS
from .fetch import ChecksumMismatch, Fetcher, FetchError
from .jobs import JobRunError, QcwRunner
from .mor41 import load_mor41
from .nmr import load_nmr_a0, run_nmr_a0
from .parallel import run_in_waves
from .profiles import Profile
from .shimanouchi import load_fundamentals
from .sources import DATA_DIR, load_cccbdb_lock, load_datasets, load_sources
from .tier_a0 import TOLERANCE_SOURCE as A0_SOURCE
from .tier_a0 import TOLERANCES as A0_TOLERANCES
from .tier_a0 import load_a0, run_device_comparison, run_psi4_comparison
from .tier_c import load_cccbdb, load_published_factors, run_method
from .tier_gmtkn import (
    A1_MAD_TOLERANCE_KCAL,
    A1_REACTION_TOLERANCE_KCAL,
    A1_SCORING,
    load_subsets,
    rescore_a1,
    run_plan,
)
from .tier_gmtkn import TOLERANCE_SOURCE as A1_SOURCE
from .tier_metals import run_metals
from .ts_search import run_ts_search
from .uvvis import (
    B_BASES,
    B_METHODS,
    UV_VIS_A0_TOLERANCES,
    UV_VIS_A1_TOLERANCES,
    a1_section,
    load_a0_entries,
    load_a1_entries,
    load_b_data,
    load_c_entries,
    read_a1_cases,
    read_quest_molecules,
    read_xyz,
    run_uvvis_a0,
    run_uvvis_a1,
    run_uvvis_b,
    run_uvvis_c,
)
from .uvvis import TOLERANCE_SOURCE as UV_VIS_SOURCE

TIERS = ("a0", "gmtkn", "c", "uv-vis", "nmr", "ts-search", "metals")
RESULTS_SCHEMA = "qcw.validation.v1"


class ProfileError(ValueError):
    """A profile names a molecule or case the suite does not have."""


def _failed(error: Exception) -> dict:
    return {"failed": True, "error": f"{type(error).__name__}: {error}"}


def _guarded(step, on_failure):
    """Run ``step``. An error becomes ``on_failure(error)`` so the other tiers still run, except
    FetchError and ChecksumMismatch, which mean the reference data is unavailable or changed,
    and JobRunError, which means the run itself cannot go on (the engine or service is
    unavailable, or a job used another image than the pinned one). Those stop the suite; the
    jobs that finished are kept and a later run reuses them."""
    try:
        return step()
    except (FetchError, ChecksumMismatch, JobRunError):
        raise
    except Exception as error:
        return on_failure(error)


def _select(items, ids, what):
    if ids is None:
        return list(items)
    by_id = {item.id: item for item in items}
    missing = [i for i in ids if i not in by_id]
    if missing:
        raise ProfileError(f"the profile names unknown {what}: {missing}")
    return [by_id[i] for i in ids]


def profile_molecules(profile: Profile):
    return _select(load_fundamentals(DATA_DIR / profile.c_fundamentals), profile.c_molecules,
                   "molecules")


def _uvvis_a0_entries(profile: Profile):
    return _select(load_a0_entries(), profile.uv_vis_a0_molecules, "UV-Vis A0 molecules")


def _uvvis_b_entries(profile: Profile):
    return _select(load_b_data().entries, profile.uv_vis_b, "UV-Vis B molecules")


def _uvvis_c_entries(profile: Profile):
    return _select(load_c_entries(), profile.uv_vis_c, "UV-Vis C molecules")


def _uvvis_b_plan(profile: Profile) -> tuple[list[str], list[str]]:
    """The tier B methods and bases of the profile; an unknown method is a ProfileError."""
    methods = list(B_METHODS if profile.uv_vis_b_methods is None else profile.uv_vis_b_methods)
    bases = list(B_BASES if profile.uv_vis_b_bases is None else profile.uv_vis_b_bases)
    unknown = [m for m in methods if m not in UV_VIS_METHODS]
    if unknown:
        raise ProfileError(f"the profile names unknown UV-Vis methods: {unknown}")
    return methods, bases


def _uvvis_a1_entries(profile: Profile) -> list[dict] | None:
    """The profile's tier A1 cases from the reference file, or None when the file does not exist
    yet (the profile's case names cannot be checked then, and the section says so)."""
    entries = load_a1_entries()
    if entries is None:
        return None
    ids = profile.uv_vis_a1_cases
    if ids is None:
        return entries
    by_id = {e["id"]: e for e in entries}
    missing = [i for i in ids if i not in by_id]
    if missing:
        raise ProfileError(f"the profile names unknown UV-Vis A1 cases: {missing}")
    return [by_id[i] for i in ids]


def _gmtkn_pages(profile: Profile, name: str) -> set[tuple[str, str]]:
    return {(p.published_page, p.published_column) for p in profile.gmtkn
            if p.published_page and name in p.subsets}


def _gmtkn_names(profile: Profile) -> list[str]:
    return sorted({s for plan in profile.gmtkn for s in plan.subsets})


def _ts_search_names(profile: Profile) -> list[str]:
    return sorted({s for plan in profile.ts_search for s in plan.subsets})


def fetch_profile(profile: Profile, fetcher: Fetcher, tiers: tuple[str, ...],
                  update_cccbdb_lock: bool) -> dict[str, str] | None:
    """Download and verify every file the profile needs. Returns the new CCCBDB checksums when
    ``update_cccbdb_lock`` is set, otherwise None. A subset whose files fail to parse is left
    for ``run_profile`` to report as a failed subset."""
    sources = load_sources()
    if "a0" in tiers:
        _, cases = load_a0()
        for case in _select(cases, profile.psi4_cases, "Psi4 cases"):
            fetcher.file(sources[case.source])
    if "gmtkn" in tiers:
        for name in _gmtkn_names(profile):
            load_subsets(fetcher, sources, [name], _gmtkn_pages(profile, name))
    if "ts-search" in tiers:
        load_subsets(fetcher, sources, _ts_search_names(profile), set())
    if "metals" in tiers and profile.metals:
        load_mor41(fetcher, sources)
    if "uv-vis" in tiers:
        read_xyz(_uvvis_a0_entries(profile), sources, fetcher.file)
        entries = _uvvis_a1_entries(profile)
        if entries:
            read_a1_cases(entries, sources, fetcher.file)
        excluded = load_b_data().excluded
        read_quest_molecules([e for e in _uvvis_b_entries(profile) if e.id not in excluded],
                             sources, fetcher.file)
    if "c" in tiers:
        fetcher.file(sources["shimanouchi/nbsnsrds39.pdf"])
        data = load_cccbdb(fetcher, profile_molecules(profile), load_cccbdb_lock(),
                           update_lock=update_cccbdb_lock)
        return data.checksums if update_cccbdb_lock else None
    return None


def _run_a0(profile, fetcher, runner, sources, molecules, cases) -> dict:
    texts = {c.source: fetcher.file(sources[c.source]).read_text(encoding="utf-8")
             for c in cases}
    urls = {c.source: sources[c.source].url for c in cases}
    section = {"tolerances": A0_TOLERANCES, "tolerance_source": A0_SOURCE,
               "devices": [], "skipped_methods": [], "psi4": []}
    try:
        section["devices"], section["skipped_methods"] = run_device_comparison(
            runner.run, molecules, profile.a0_methods)
    except (FetchError, ChecksumMismatch, JobRunError):
        raise
    except Exception as error:
        section["devices_error"] = _failed(error)["error"]
    try:
        section["psi4"] = run_psi4_comparison(runner.run, cases, texts, urls)
    except (FetchError, ChecksumMismatch, JobRunError):
        raise
    except Exception as error:
        section["psi4_error"] = _failed(error)["error"]
    return section


def _run_gmtkn(profile, fetcher, runner, sources) -> dict:
    subsets = load_subsets(fetcher, sources, _gmtkn_names(profile),
                           {pair for name in _gmtkn_names(profile)
                            for pair in _gmtkn_pages(profile, name)})
    plans = []
    for plan in profile.gmtkn:
        plans.append(_guarded(
            lambda plan=plan: run_plan(runner.run, plan, subsets),
            lambda error, plan=plan: {"method": plan.method, "basis": plan.basis,
                                      "subsets": [], "run_failed": True,
                                      "error": _failed(error)["error"]}))
    return {"a1_reaction_tolerance_kcal": A1_REACTION_TOLERANCE_KCAL,
            "a1_mad_tolerance_kcal": A1_MAD_TOLERANCE_KCAL, "tolerance_source": A1_SOURCE,
            "a1_scoring": A1_SCORING, "plans": plans}


def rescore_results(results: dict, fetcher: Fetcher) -> dict:
    """Return ``results`` with tier A1 scored again by the current rule (tier_gmtkn.A1_SCORING)
    from its own reaction energies and the reference files the fetcher provides. Results
    without a GMTKN55 section, or whose section failed, are returned unchanged."""
    section = results.get("tiers", {}).get("gmtkn")
    if not section or section.get("failed"):
        return results
    pages: dict[str, set[tuple[str, str]]] = {}
    for plan in section.get("plans", []):
        if plan.get("published_page") and not plan.get("run_failed"):
            for subset in plan["subsets"]:
                pages.setdefault(subset["name"], set()).add(
                    (plan["published_page"], plan["published_column"]))
    sources = load_sources()
    subsets = {}
    for name, pairs in sorted(pages.items()):
        subsets.update(load_subsets(fetcher, sources, [name], pairs))
    return {**results, "tiers": {**results["tiers"], "gmtkn": rescore_a1(section, subsets)}}


def _run_c(profile, fetcher, runner, molecules) -> dict:
    cccbdb = load_cccbdb(fetcher, molecules, load_cccbdb_lock(), update_lock=False)
    published = load_published_factors()
    methods = [_guarded(lambda m=m: run_method(runner.run, m, molecules, cccbdb, published),
                        lambda error, m=m: {"method": m, "run_failed": True,
                                            "error": _failed(error)["error"]})
               for m in profile.c_methods]
    return {"methods": methods,
            "cccbdb_release": sorted({g.release for g in cccbdb.geometries.values()})}


def _run_uvvis(profile, fetcher, runner, sources, a0_entries, a1_entries, b_entries,
               c_entries, device: str | None = None) -> dict:
    """The UV-Vis tier: A0 (CPU against GPU), A1 (Sarkar et al. 2021), B (QUESTDB) and C
    (measured band maxima, Jacquemin et al. 2009). A section that fails to load or run keeps its
    error and the other sections still run. ``device`` (run --uv-vis-device) runs tiers A1, B
    and C on that device; tier A0 always runs on both. Tier C runs when the profile names its
    molecules (None or a list), and says so when the data file has none yet."""
    section: dict = {}
    pinned = {} if device is None else {"device": device}
    methods = (list(UV_VIS_METHODS) if profile.uv_vis_a0_methods is None
               else list(profile.uv_vis_a0_methods))
    try:
        unknown = [m for m in methods if m not in UV_VIS_METHODS]
        if unknown:
            raise ProfileError(f"the profile names unknown UV-Vis methods: {unknown}")
        section["a0"] = run_uvvis_a0(runner.run, read_xyz(a0_entries, sources, fetcher.file),
                                     methods)
    except (FetchError, ChecksumMismatch, JobRunError):
        raise
    except Exception as error:
        section["a0"] = {"tolerances": UV_VIS_A0_TOLERANCES,
                         "tolerance_source": UV_VIS_SOURCE, "rows": [], "skipped": [],
                         "error": _failed(error)["error"]}
    try:
        if a1_entries is None:
            section["a1"] = run_uvvis_a1(runner.run, None, **pinned)
            section["a1"]["skipped_cases"] = list(profile.uv_vis_a1_cases or [])
        else:
            section["a1"] = run_uvvis_a1(runner.run,
                                         read_a1_cases(a1_entries, sources, fetcher.file),
                                         **pinned)
    except (FetchError, ChecksumMismatch, JobRunError):
        raise
    except Exception as error:
        section["a1"] = {**a1_section([]), "tolerances": UV_VIS_A1_TOLERANCES,
                         "error": _failed(error)["error"]}
    try:
        if b_entries:
            data = load_b_data()
            methods, bases = _uvvis_b_plan(profile)
            # The files of a left-out molecule are not downloaded; the section lists the
            # molecule with the reason.
            included = [e for e in b_entries if e.id not in data.excluded]
            section["b"] = run_uvvis_b(
                runner.run, read_quest_molecules(included, sources, fetcher.file), methods,
                bases, data, left_out=[e for e in b_entries if e.id in data.excluded],
                **pinned)
    except (FetchError, ChecksumMismatch, JobRunError):
        raise
    except Exception as error:
        section["b"] = {"plans": [], "error": _failed(error)["error"]}
    try:
        if profile.uv_vis_c != ():
            section["c"] = run_uvvis_c(runner.run, c_entries, device=device)
    except (FetchError, ChecksumMismatch, JobRunError):
        raise
    except Exception as error:
        section["c"] = {"rows": [], "error": _failed(error)["error"]}
    return section


def _run_nmr(profile, runner, molecules) -> dict:
    section = {"a0": run_nmr_a0(runner.run, molecules, profile.nmr_a0_methods)}
    if profile.nmr_c_compounds != ():
        from .delta50 import NmrCLevel, load_delta50, run_nmr_c

        compounds = _select(load_delta50(), profile.nmr_c_compounds, "DELTA50 compounds")
        levels = tuple(NmrCLevel(m, b) for m, b in profile.nmr_c_levels)
        section["c"] = _guarded(lambda: run_nmr_c(runner.run, compounds, levels), _failed)
    return section


def _compute(job_times: dict, job_names: dict | None = None) -> dict | None:
    """The window and total time of the jobs this run used, from the jobs' own provenance, so a
    run that reuses finished jobs reports when they computed and not when it was resumed.
    ``wall_seconds`` is the length of the window; with jobs run at once it is shorter than
    ``job_seconds``. ``per_job`` lists each job's own time, longest first."""
    if not job_times:
        return None
    spans = list(job_times.values())
    first, last = min(s for s, _ in spans), max(f for _, f in spans)
    names = job_names or {}
    per_job = sorted(({"job": names.get(key, key), "key": key, "started_at": s.isoformat(),
                       "seconds": round((f - s).total_seconds(), 3)}
                      for key, (s, f) in job_times.items()),
                     key=lambda j: (-j["seconds"], j["job"]))
    return {"started_at": first.isoformat(), "finished_at": last.isoformat(),
            "job_seconds": sum((f - s).total_seconds() for s, f in spans),
            "wall_seconds": (last - first).total_seconds(), "jobs": len(spans),
            "per_job": per_job}


def run_profile(profile: Profile, fetcher: Fetcher, runner: QcwRunner,
                tiers: tuple[str, ...], parallel: int = 1,
                log=print, uv_vis_device: str | None = None) -> dict:
    """Run the tiers in order. A profile that names unknown molecules or cases is rejected
    before any job runs. A tier that fails to load or run becomes a section with ``failed``
    and its reason; the other tiers still run. With ``parallel`` above 1 the jobs run that many
    at a time, in waves (validation/parallel.py), and the results are the same.
    ``uv_vis_device`` runs UV-Vis tiers A1, B and C on that device instead of their default."""
    sources = load_sources()
    datasets = load_datasets()
    a0_molecules = a0_cases = c_molecules = uv_a0 = uv_a1 = uv_b = uv_c = None
    if "a0" in tiers:
        molecules, cases = load_a0()
        a0_cases = _select(cases, profile.psi4_cases, "Psi4 cases")
        a0_molecules = _select(molecules, profile.a0_molecules, "A0 molecules")
    if "c" in tiers:
        c_molecules = profile_molecules(profile)
    if "uv-vis" in tiers:
        uv_a0 = _uvvis_a0_entries(profile)
        uv_a1 = _uvvis_a1_entries(profile)
        uv_b = _uvvis_b_entries(profile)
        _uvvis_b_plan(profile)
        uv_c = _uvvis_c_entries(profile)
    nmr_molecules = (_select(load_nmr_a0(), profile.nmr_a0_molecules, "NMR A0 molecules")
                     if "nmr" in tiers else None)
    started = datetime.now(UTC)
    results: dict = {"schema": RESULTS_SCHEMA, "profile": profile.name,
                     "image_digest": runner.image_digest, "started_at": started.isoformat(),
                     "datasets": {k: vars(v) for k, v in datasets.items()}, "tiers": {}}
    if profile.pilot:
        # A pilot times tier B on a few molecules; the report marks it so (report.py, _pilot).
        results["pilot"] = {"uv_vis_b": [e.id for e in uv_b or []]}

    def compute(runner) -> dict:
        sections: dict = {}
        if "a0" in tiers:
            sections["a0"] = _guarded(
                lambda: _run_a0(profile, fetcher, runner, sources, a0_molecules, a0_cases),
                _failed)
        if "gmtkn" in tiers:
            sections["gmtkn"] = _guarded(
                lambda: _run_gmtkn(profile, fetcher, runner, sources), _failed)
        if "c" in tiers:
            sections["c"] = _guarded(
                lambda: _run_c(profile, fetcher, runner, c_molecules), _failed)
        if "uv-vis" in tiers:
            sections["uv-vis"] = _guarded(
                lambda: _run_uvvis(profile, fetcher, runner, sources, uv_a0, uv_a1, uv_b,
                                   uv_c, uv_vis_device), _failed)
        if "nmr" in tiers:
            sections["nmr"] = _guarded(
                lambda: _run_nmr(profile, runner, nmr_molecules), _failed)
        if "ts-search" in tiers and profile.ts_search:
            sections["ts-search"] = _guarded(
                lambda: run_ts_search(runner.run, profile.ts_search, load_subsets(
                    fetcher, sources, _ts_search_names(profile), set())), _failed)
        if "metals" in tiers and profile.metals:
            sections["metals"] = _guarded(
                lambda: run_metals(runner.run, profile.metals,
                                   *load_mor41(fetcher, sources)), _failed)
        return sections

    results["tiers"] = run_in_waves(compute, runner, parallel, log=log)
    finished = datetime.now(UTC)
    results["finished_at"] = finished.isoformat()
    results["compute"] = _compute(getattr(runner, "job_times", {}),
                                  getattr(runner, "job_names", {}))
    results["sessions"] = [{"started_at": started.isoformat(),
                            "finished_at": finished.isoformat(),
                            "wall_seconds": (finished - started).total_seconds(),
                            "parallel": parallel,
                            "target": getattr(runner, "target", "local"),
                            "devices": sorted(getattr(runner, "devices", None) or []) or None,
                            "jobs_run": getattr(runner, "jobs_run", 0),
                            "jobs_reused": getattr(runner, "jobs_reused", 0)}]
    not_run = sorted(getattr(runner, "not_run", ()))
    if not_run:
        # Jobs a run with --devices left for another run: the results are partial until a run
        # that includes their device has run them.
        results["not_run"] = not_run
    results["environment"] = runner.environment
    return results


def write_results(results: dict, runs_dir: Path) -> Path:
    """Write results-<profile>.json. The sessions of an earlier file for the same profile are
    kept ahead of this run's, and ``started_at`` is the first session's start; ``results`` is
    updated to match what is written."""
    path = Path(runs_dir) / f"results-{results['profile']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if "sessions" in results and path.is_file():
        try:
            earlier = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            earlier = {}
        if earlier.get("schema") == RESULTS_SCHEMA and earlier.get("sessions"):
            results["sessions"] = earlier["sessions"] + results["sessions"]
            results["started_at"] = results["sessions"][0]["started_at"]
    path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    return path
