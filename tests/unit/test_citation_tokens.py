"""No text a researcher reads holds a raw {cite:key} token: every key names a citation, and every
function that writes methods text expands its tokens."""

import re
from pathlib import Path

from helpers import (
    excited_block,
    excited_state,
    hcn_set,
    nmr_block,
    nmr_result_for,
    scan_result,
    script_result,
    ts_result,
    uv_result_for,
)

from qchem_workbench.chem.smiles import molecule_from_smiles
from qchem_workbench.core.citations import CITATIONS
from qchem_workbench.core.methods_text import (
    methods_paragraph,
    script_methods_paragraph,
    set_methods_paragraph,
)
from qchem_workbench.core.reaction_sets import Choices, barrier_table

SOURCE = Path(__file__).parents[2] / "src" / "qchem_workbench"
# The modules that write tokens. A new one belongs in a test below that reads its text.
WRITERS = {"core/methods.py", "core/methods_text.py", "core/reaction_sets.py",
           "api/nmr.py",  # test_api_nmr_sets.py reads an NMR set's METHODS.md
           # test_qmmm_methods_text.py and test_methods_text_periodic.py read these two's text.
           "core/qmmm_methods.py", "core/periodic_methods.py"}


def test_every_citation_token_in_the_source_names_a_citation_and_a_known_module_writes_it():
    found = {}
    for path in SOURCE.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        keys = set(re.findall(r"\{cite:([A-Za-z0-9_-]+)\}", text))
        if keys:
            found[path.relative_to(SOURCE).as_posix()] = keys
    assert set(found) == WRITERS
    assert {k for keys in found.values() for k in keys} - set(CITATIONS) == set()


def test_no_methods_text_of_any_kind_holds_a_raw_token(water):
    acetone = molecule_from_smiles("CC(C)=O", name="acetone")
    uv = uv_result_for(water, excited_block(water, (excited_state(),)))
    nmr = nmr_result_for(acetone, nmr_block(acetone, [100.0] * 10))
    ts = ts_result()
    texts = [methods_paragraph(r) for r in (uv, nmr, ts, ts_result(irc=False), scan_result())]
    texts += [set_methods_paragraph([("a", uv, None), ("b", uv, None)]),
              script_methods_paragraph(script_result())]
    texts += [barrier_table("s", hcn_set(thermo=thermo),
                            Choices(thermo=kind, wigner=wigner)).methods_sentences
              for thermo in (True, False) for kind in ("rrho", "qrrho")
              for wigner in (True, False)]
    assert all(texts)
    assert [t for t in texts if "cite:" in t] == []


def test_the_barrier_sentences_name_their_sources():
    text = barrier_table("s", hcn_set(thermo=True),
                         Choices(thermo="qrrho", wigner=True)).methods_sentences
    assert "transition-state theory (Eyring, 1935) with the Wigner tunnelling correction " \
           "(Wigner, 1932)." in text
    assert "(Gonzalez and Schlegel, 1990)" in text and "Grimme (Grimme, 2012)" in text
