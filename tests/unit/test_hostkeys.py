import asyncssh
import pytest

from qchem_workbench.remote.hostkeys import HostKeys, UnsafeKnownHosts
from qchem_workbench.storage.private import check_private_file

KEY = asyncssh.generate_private_key("ssh-ed25519").convert_to_public()
OTHER = asyncssh.generate_private_key("ssh-ed25519").convert_to_public()


def test_an_unknown_host_becomes_trusted_after_trust_and_the_file_uses_openssh_format(tmp_path):
    keys = HostKeys(tmp_path / "known_hosts")
    assert keys.check("hpc.example.org", 22, KEY) == "unknown"
    keys.trust("hpc.example.org", 22, KEY)
    assert keys.check("hpc.example.org", 22, KEY) == "trusted"
    line = (tmp_path / "known_hosts").read_text(encoding="utf-8").strip()
    assert line == "hpc.example.org " + " ".join(
        KEY.export_public_key().decode().split()[:2])


def test_a_non_standard_port_is_written_in_brackets(tmp_path):
    keys = HostKeys(tmp_path / "known_hosts")
    keys.trust("127.0.0.1", 2222, KEY)
    assert (tmp_path / "known_hosts").read_text(encoding="utf-8").startswith("[127.0.0.1]:2222 ")


def test_a_different_key_for_a_known_host_is_reported_as_changed(tmp_path):
    keys = HostKeys(tmp_path / "known_hosts")
    keys.trust("hpc.example.org", 22, KEY)
    assert keys.check("hpc.example.org", 22, OTHER) == "changed"


def test_the_researchers_own_known_hosts_file_is_read_but_never_written(tmp_path):
    own = tmp_path / "ssh_known_hosts"
    own.write_text("hpc.example.org " + KEY.export_public_key().decode(), encoding="utf-8")
    before = own.read_bytes()
    keys = HostKeys(tmp_path / "known_hosts", user_known_hosts=own)
    assert keys.check("hpc.example.org", 22, KEY) == "trusted"
    keys.forget("hpc.example.org", 22)
    assert own.read_bytes() == before


def test_forgetting_a_host_removes_only_its_lines(tmp_path):
    keys = HostKeys(tmp_path / "known_hosts")
    keys.trust("hpc.example.org", 22, KEY)
    keys.trust("ws.example.org", 22, OTHER)
    assert keys.forget("hpc.example.org", 22) is True
    assert keys.check("hpc.example.org", 22, KEY) == "unknown"
    assert keys.check("ws.example.org", 22, OTHER) == "trusted"


def test_the_workbench_known_hosts_file_is_readable_and_writable_by_the_researcher_only(tmp_path):
    keys = HostKeys(tmp_path / "known_hosts")
    keys.trust("hpc.example.org", 22, KEY)
    keys.trust("ws.example.org", 22, OTHER)
    keys.forget("ws.example.org", 22)
    check_private_file(tmp_path / "known_hosts")  # raises UnsafePrivateFile otherwise


def test_a_workbench_known_hosts_file_that_others_can_change_is_refused(tmp_path):
    # A file made with the default permissions: group- and world-readable on POSIX, and with the
    # inherited access list (SYSTEM, Administrators) on Windows.
    (tmp_path / "known_hosts").write_text(
        "hpc.example.org " + KEY.export_public_key().decode(), encoding="utf-8")
    keys = HostKeys(tmp_path / "known_hosts")
    with pytest.raises(UnsafeKnownHosts, match="trusts no host key from it"):
        keys.check("hpc.example.org", 22, KEY)
    with pytest.raises(UnsafeKnownHosts):
        keys.trust("hpc.example.org", 22, OTHER)


def test_a_key_marked_revoked_in_the_researchers_file_is_reported_as_changed(tmp_path):
    own = tmp_path / "ssh_known_hosts"
    own.write_text("@revoked hpc.example.org " + KEY.export_public_key().decode(),
                   encoding="utf-8")
    keys = HostKeys(tmp_path / "known_hosts", user_known_hosts=own)
    assert keys.check("hpc.example.org", 22, KEY) == "changed"


def test_the_algorithms_of_the_trusted_keys_are_listed_for_the_next_login(tmp_path):
    keys = HostKeys(tmp_path / "known_hosts")
    assert keys.host_key_algorithms("hpc.example.org", 22) == []
    keys.trust("hpc.example.org", 22, KEY)
    assert keys.host_key_algorithms("hpc.example.org", 22) == ["ssh-ed25519"]
    assert keys.fingerprints("hpc.example.org", 22) == [KEY.get_fingerprint("sha256")]


def test_a_bad_line_in_the_researchers_known_hosts_is_skipped_and_the_rest_still_counts(
        tmp_path, caplog):
    own = tmp_path / "ssh_known_hosts"
    own.write_text("brokenline\nhpc.example.org " + KEY.export_public_key().decode(),
                   encoding="utf-8")
    keys = HostKeys(tmp_path / "known_hosts", user_known_hosts=own)
    assert keys.check("hpc.example.org", 22, KEY) == "trusted"
    assert f"skipping line 1 of {own}, which is not a known_hosts entry" in caplog.text


def test_a_bad_line_in_the_workbench_known_hosts_refuses_the_check_and_names_the_line(tmp_path):
    path = tmp_path / "known_hosts"
    keys = HostKeys(path)
    keys.trust("hpc.example.org", 22, KEY)
    path.write_text(path.read_text(encoding="utf-8") + "brokenline\n", encoding="utf-8")
    with pytest.raises(UnsafeKnownHosts, match=r"^Line 2 of .* is not a known_hosts entry"):
        keys.check("hpc.example.org", 22, KEY)
