from qchem_workbench.core.molecule import Molecule
from qchem_workbench.jobs.approval import ApprovalLimits, approval_reasons

H2 = Molecule.from_xyz("H 0 0 0\nH 0 0 0.74", name="h2")
LIMITS = ApprovalLimits(max_jobs_per_submission=2, max_atoms=1,
                        targets_requiring_approval=("cluster",))


def test_a_command_line_submission_within_the_limits_needs_no_approval():
    assert approval_reasons("cli", [H2], "local", ApprovalLimits()) == ()


def test_a_command_line_submission_above_each_limit_lists_every_reason():
    assert approval_reasons("cli", [H2, H2, H2], "cluster", LIMITS) == (
        "3 jobs in one submission is above the limit of 2",
        "a molecule with 2 atoms is above the limit of 1 atom",
        "jobs on target cluster always need approval",
    )


def test_a_submission_from_the_interface_never_needs_approval():
    assert approval_reasons("interface", [H2, H2, H2], "cluster", LIMITS) == ()


def test_an_unknown_route_raises_instead_of_skipping_approval():
    import pytest

    for route in ("CLI", "cli ", ""):
        with pytest.raises(ValueError, match="unknown route"):
            approval_reasons(route, [H2], "local", ApprovalLimits())


def test_a_service_submission_above_a_limit_needs_approval():
    assert approval_reasons("service", [H2, H2, H2], "local", LIMITS) == (
        "3 jobs in one submission is above the limit of 2",
        "a molecule with 2 atoms is above the limit of 1 atom",
    )


def test_exactly_20_jobs_and_exactly_50_atoms_need_no_approval_by_default():
    fifty = Molecule.from_xyz("\n".join(f"H 0 0 {i * 10}" for i in range(50)), name="h50")
    assert approval_reasons("cli", [H2] * 20, "local", ApprovalLimits()) == ()
    assert approval_reasons("cli", [fifty], "local", ApprovalLimits()) == ()


def test_21_jobs_and_51_atoms_each_give_their_reason_by_default():
    fifty_one = Molecule.from_xyz("\n".join(f"H 0 0 {i * 10}" for i in range(51)), charge=1,
                                   name="h51")
    assert approval_reasons("cli", [H2] * 21, "local", ApprovalLimits()) == (
        "21 jobs in one submission is above the limit of 20",
    )
    assert approval_reasons("cli", [fifty_one], "local", ApprovalLimits()) == (
        "a molecule with 51 atoms is above the limit of 50 atoms",
    )
