"""Call scanners for ELF shared libraries in the engine image."""
from pathlib import Path


def x86_64_calls_to(path: Path, symbol: str) -> int:
    """How many call or jmp rel32 instructions in .text target `symbol` (ELF64, x86-64)."""
    import struct

    import numpy as np

    data = path.read_bytes()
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
    code = np.frombuffer(data, dtype=np.uint8, count=text[5], offset=text[4])
    hits = 0
    for opcode in (0xE8, 0xE9):
        at = np.nonzero(code[:-4] == opcode)[0]
        rel = (code[at + 1].astype(np.int64) | code[at + 2].astype(np.int64) << 8
               | code[at + 3].astype(np.int64) << 16 | code[at + 4].astype(np.int64) << 24)
        rel = np.where(rel >= 2**31, rel - 2**32, rel)
        hits += int(np.count_nonzero(text[3] + at + 5 + rel == target))
    return hits
