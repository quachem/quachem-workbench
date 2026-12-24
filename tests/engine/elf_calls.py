"""Call scanners for ELF shared libraries in the engine image.

Each scanner counts the direct calls and jumps in .text whose target is the address of a function
defined in the library's symbol table: call and jmp rel32 on x86-64, BL and B on AArch64. The
engine's Libxc links NVIDIA's CUDA runtime statically, so its calls to cudaMalloc and
cudaMallocManaged are such direct branches."""
import struct
from pathlib import Path


def _text_and_target(data: bytes, symbol: str) -> tuple[int, int, int, int]:
    """(file offset of .text, its address, its size, the address of `symbol`) of an ELF64
    little-endian library."""
    shoff, = struct.unpack_from("<Q", data, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 0x3A)
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * shentsize)
                for i in range(shnum)]
    names = sections[shstrndx]

    def name(sec):
        start = names[4] + sec[0]
        return data[start:data.index(b"\0", start)].decode()

    by_name = {name(s): s for s in sections}
    symtab, strtab, text = by_name[".symtab"], by_name[".strtab"], by_name[".text"]
    target = None
    for off in range(symtab[4], symtab[4] + symtab[5], 24):
        st_name, _, _, _, st_value, _ = struct.unpack_from("<IBBHQQ", data, off)
        start = strtab[4] + st_name
        if data[start:data.index(b"\0", start)] == symbol.encode():
            target = st_value
            break
    assert target, f"{symbol} is not defined in the symbol table"
    assert text[3] <= target < text[3] + text[5], f"{symbol} is not in .text"
    return text[4], text[3], text[5], target


def x86_64_calls_to(path: Path, symbol: str) -> int:
    """How many call or jmp rel32 instructions in .text target `symbol` (ELF64, x86-64)."""
    import numpy as np

    data = path.read_bytes()
    offset, address, size, target = _text_and_target(data, symbol)
    code = np.frombuffer(data, dtype=np.uint8, count=size, offset=offset)
    hits = 0
    for opcode in (0xE8, 0xE9):
        at = np.nonzero(code[:-4] == opcode)[0]
        rel = (code[at + 1].astype(np.int64) | code[at + 2].astype(np.int64) << 8
               | code[at + 3].astype(np.int64) << 16 | code[at + 4].astype(np.int64) << 24)
        rel = np.where(rel >= 2**31, rel - 2**32, rel)
        hits += int(np.count_nonzero(address + at + 5 + rel == target))
    return hits


def aarch64_branch_targets(code: bytes, base: int) -> list[int]:
    """The target address of each BL and B instruction in `code`, AArch64 machine code whose first
    instruction is at address `base`. Both encode the opcode in bits 31 to 26 (BL 0b100101,
    B 0b000101) and a signed word offset in bits 25 to 0."""
    import numpy as np

    words = np.frombuffer(code, dtype="<u4", count=len(code) // 4).astype(np.int64)
    opcode = words >> 26
    at = np.nonzero((opcode == 0b100101) | (opcode == 0b000101))[0]
    offset = words[at] & 0x3FFFFFF
    offset = np.where(offset >= 2**25, offset - 2**26, offset)
    return [int(x) for x in base + at * 4 + offset * 4]


def aarch64_calls_to(path: Path, symbol: str) -> int:
    """How many BL or B instructions in .text target `symbol` (ELF64, AArch64)."""
    data = path.read_bytes()
    offset, address, size, target = _text_and_target(data, symbol)
    targets = aarch64_branch_targets(data[offset:offset + size - size % 4], address)
    return sum(1 for found in targets if found == target)


def calls_to(path: Path, symbol: str, machine: str) -> int:
    """The scanner of this machine (platform.machine()): x86_64 or aarch64."""
    scanners = {"x86_64": x86_64_calls_to, "aarch64": aarch64_calls_to}
    return scanners[machine](path, symbol)
