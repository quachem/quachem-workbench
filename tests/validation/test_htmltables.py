from qchem_workbench.validation.htmltables import read_tables


def test_a_title_applies_only_to_the_table_that_follows_its_div():
    html = (
        '<div title="First box"></div><table><tr><td>1</td></tr></table>'
        "<table><tr><td>2</td></tr></table>"
    )
    assert [t.title for t in read_tables(html)] == ["First box", None]
