"""The call scanners of the engine image tests (tests/engine/elf_calls.py), which prove that the
image's Libxc never calls cudaMallocManaged: the AArch64 branch decoder on literal instructions,
and both scanners on a small ELF64 library written by the test with literal code and symbols."""

import importlib.util
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]


def _module():
    path = ROOT / "tests" / "engine" / "elf_calls.py"
    spec = importlib.util.spec_from_file_location("elf_calls", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _library(path: Path, code: bytes, text_address: int, symbols: dict[str, int]) -> Path:
    """An ELF64 little-endian file with .text (`code` at `text_address`), .symtab, .strtab and
    .shstrtab, which is all the scanners read."""
    strtab = b"\0" + b"".join(name.encode() + b"\0" for name in symbols)
    symtab = bytes(24)
    position = 1
    for name, value in symbols.items():
        symtab += struct.pack("<IBBHQQ", position, 0x12, 0, 1, value, 4)
        position += len(name) + 1
    shstrtab = b"\0.text\0.symtab\0.strtab\0.shstrtab\0"
    offsets, body = [], b""
    for blob in (code, symtab, strtab, shstrtab):
        offsets.append(64 + len(body))
        body += blob
    shoff = 64 + len(body)
    sections = [bytes(64)]
    for (name, kind, address), offset, blob in zip(
            [(1, 1, text_address), (7, 2, 0), (15, 3, 0), (23, 3, 0)], offsets,
            (code, symtab, strtab, shstrtab), strict=True):
        sections.append(struct.pack("<IIQQQQIIQQ", name, kind, 0, address, offset, len(blob),
                                    0, 0, 1, 24 if kind == 2 else 0))
    header = bytearray(64)
    header[:4] = b"\x7fELF"
    struct.pack_into("<Q", header, 0x28, shoff)
    struct.pack_into("<HHH", header, 0x3A, 64, len(sections), 4)
    path.write_bytes(bytes(header) + body + b"".join(sections))
    return path


def test_a_bl_and_a_b_are_decoded_to_their_targets():
    code = bytes.fromhex("02000094" "ffffff17")  # bl +8 at 0x1000; b -4 at 0x1004
    assert _module().aarch64_branch_targets(code, base=0x1000) == [0x1008, 0x1000]


def test_instructions_other_than_bl_and_b_have_no_branch_target():
    code = bytes.fromhex("1f2003d5" "c0035fd6" "00000090")  # nop; ret; adrp x0, 0
    assert _module().aarch64_branch_targets(code, base=0x1000) == []


def test_the_aarch64_scanner_counts_the_branches_to_a_function_and_no_others(tmp_path):
    # 0x1000 bl 0x1010; 0x1004 b 0x1010; 0x1008 bl 0x100c; 0x100c nop; 0x1010 ret
    code = bytes.fromhex("04000094" "03000014" "01000094" "1f2003d5" "c0035fd6")
    library = _library(tmp_path / "libxc.so", code, 0x1000,
                       {"cudaMalloc": 0x1010, "cudaMallocManaged": 0x100C})
    module = _module()
    assert module.aarch64_calls_to(library, "cudaMalloc") == 2
    assert module.aarch64_calls_to(library, "cudaMallocManaged") == 1
    assert module.calls_to(library, "cudaMalloc", "aarch64") == 2


def test_the_x86_64_scanner_counts_call_and_jmp_rel32_to_a_function(tmp_path):
    # 0x1000 call 0x100f; 0x1005 jmp 0x100f; 0x100a call 0x1010; 0x100f ret; 0x1010 ret
    code = bytes.fromhex("e80a000000" "e905000000" "e801000000" "c3" "c3")
    library = _library(tmp_path / "libxc.so", code, 0x1000,
                       {"cudaMalloc": 0x100F, "cudaMallocManaged": 0x1010})
    module = _module()
    assert module.calls_to(library, "cudaMalloc", "x86_64") == 2
    assert module.calls_to(library, "cudaMallocManaged", "x86_64") == 1


def test_a_scan_for_a_function_the_library_does_not_define_fails(tmp_path):
    library = _library(tmp_path / "libxc.so", bytes.fromhex("c0035fd6"), 0x1000,
                       {"cudaMalloc": 0x1000})
    with pytest.raises(AssertionError, match="cudaMallocManaged is not defined"):
        _module().aarch64_calls_to(library, "cudaMallocManaged")
