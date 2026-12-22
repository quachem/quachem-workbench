from qchem_workbench.validation.sources import load_datasets


def test_the_uv_vis_reference_datasets_are_cited_with_their_terms():
    datasets = load_datasets()
    for key in ("quest", "sarkar2021", "jacquemin2009"):
        assert datasets[key].citation.strip() and datasets[key].terms.strip()
    assert "CC-BY-SA-4.0" in datasets["quest"].terms
    assert "dc2ce7b5b26f9763c808cd06d7abd3de06974b6f" in datasets["quest"].citation


def test_the_sarkar_citation_gives_the_published_first_page_1117():
    assert "1117" in load_datasets()["sarkar2021"].citation


def test_the_nmr_reference_datasets_are_cited_with_their_terms():
    datasets = load_datasets()
    for key in ("teale2013", "delta50"):
        assert datasets[key].citation.strip() and datasets[key].terms.strip()
    assert "CC BY 4.0" in datasets["delta50"].terms
    assert "10.1063/1.4773016" in datasets["teale2013"].citation
