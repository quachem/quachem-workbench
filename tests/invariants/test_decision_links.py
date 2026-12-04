"""The links in docs/decisions.md that give a licence's source name a commit, so a later change
to the branch cannot alter what the entry quotes."""

import re
from pathlib import Path

DECISIONS = Path(__file__).parents[2] / "docs" / "decisions.md"
BRANCH_LINK = re.compile(r"https://github\.com/[^/\s]+/[^/\s]+/(?:blob|tree)/"
                         r"(?:master|main|develop|HEAD)/[^\s)`>|\"]+")
# Links to code and tests that the text read, which are not licence sources.
NOT_LICENCE_SOURCES = {
    "https://github.com/psi4/psi4/tree/master/tests",
    "https://github.com/pyscf/gpu4pyscf/blob/master/benchmarks/df/df_pyscf_psi4.md",
    "https://github.com/openbabel/openbabel/blob/master/src/mol.cpp",
}


def test_every_licence_source_link_in_the_decisions_names_a_commit_and_not_a_branch():
    text = DECISIONS.read_text(encoding="utf-8")
    on_a_branch = set(BRANCH_LINK.findall(text)) - NOT_LICENCE_SOURCES
    assert on_a_branch == set()


def test_the_pinned_licence_links_in_the_decisions_use_forty_character_commit_ids():
    text = DECISIONS.read_text(encoding="utf-8")
    pinned = re.findall(r"https://github\.com/[^/\s]+/[^/\s]+/blob/([0-9a-f]{40})/", text)
    assert len(pinned) == 38
