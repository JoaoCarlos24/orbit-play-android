"""ELF validation adapted from PS5 AI CLI (GPL-3.0-or-later)."""
import hashlib,json,struct,re,sys
from pathlib import Path

def inspect_elf(data):
    """Screen for SDK payload structure, not proof of runtime compatibility."""
    if len(data) < 64 or data[:7] != b"\x7fELF\x02\x01\x01":
        raise ValueError("Expected a 64-bit little-endian ELF")
    elf_type, machine = struct.unpack_from("<HH", data, 16)
    if elf_type != 3 or machine != 62:
        raise ValueError("Expected an x86-64 position-independent SDK payload")
    entry, phoff = struct.unpack_from("<QQ", data, 24)
    phsize, phcount = struct.unpack_from("<HH", data, 54)
    if phsize != 56 or not 1 <= phcount <= 128 or phoff + phsize * phcount > len(data):
        raise ValueError("Invalid program-header table")
    loads, dynamic = [], []
    for index in range(phcount):
        kind, flags, offset, vaddr, _, filesz, memsz, align = struct.unpack_from(
            "<IIQQQQQQ", data, phoff + index * phsize
        )
        if kind == 3:
            raise ValueError("PT_INTERP: requires an OS dynamic loader; not a PS5 SDK payload")
        if kind == 7:
            raise ValueError("PT_TLS: native ELF TLS is not supported by this port")
        if filesz > memsz or offset + filesz > len(data):
            raise ValueError("Invalid segment extent")
        if kind == 1:
            if align < 0x4000 or align & (align - 1) or (offset - vaddr) % align:
                raise ValueError("LOAD segment does not have PS5 16 KiB alignment")
            loads.append((flags, offset, vaddr, filesz))
        if kind == 2:
            if filesz % 16:
                raise ValueError("Invalid dynamic table size")
            dynamic = [struct.unpack_from("<qQ", data, p)
                       for p in range(offset, offset + filesz, 16)]
    if not any(flags & 1 and va <= entry < va + size for flags, _, va, size in loads):
        raise ValueError("Entrypoint is outside executable file-backed memory")
    if not dynamic or not any(tag == 0 for tag, _ in dynamic):
        raise ValueError("Missing terminated dynamic table")
    tags = {}
    needed_offsets = []
    for tag, value in dynamic:
        if tag == 0:
            break
        if tag == 1:
            needed_offsets.append(value)
        else:
            tags[tag] = value
    if 5 not in tags or 10 not in tags:
        raise ValueError("Missing dynamic string table")
    address, size = tags[5], tags[10]
    string_table = None
    for _, offset, va, filesz in loads:
        if va <= address and address + size <= va + filesz:
            start = offset + address - va
            string_table = data[start:start + size]
            break
    if string_table is None:
        raise ValueError("String table is outside file-backed memory")
    needed = []
    for offset in needed_offsets:
        end = string_table.find(b"\0", offset)
        if offset >= len(string_table) or end < 0:
            raise ValueError("Invalid shared-library name")
        name = string_table[offset:end].decode("ascii")
        if not re.fullmatch(r"lib[A-Za-z0-9_]+\.sprx", name):
            raise ValueError(f"Non-PS5 shared-library dependency: {name!r}")
        needed.append(name)
    if not {"libkernel_web.sprx", "libkernel_sys.sprx"}.intersection(needed):
        raise ValueError("Missing supported SDK libkernel_web.sprx or libkernel_sys.sprx dependency")
    # elfldr reads sections to determine payload size and apply relocations.
    shoff = struct.unpack_from("<Q", data, 40)[0]
    shsize, shcount = struct.unpack_from("<HH", data, 58)
    if shoff < 64 or shsize != 64 or not shcount or shoff + shsize * shcount > len(data):
        raise ValueError("Invalid section-header table required by elfldr")
    for index in range(shcount):
        section = struct.unpack_from("<IIQQQQIIQQ", data, shoff + index * shsize)
        if section[1] != 8 and section[4] + section[5] > len(data):
            raise ValueError("Section extends beyond the payload")
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "entry": hex(entry), "needed": needed, "execution_verified": False}


if __name__ == "__main__":
    print(json.dumps(inspect_elf(Path(sys.argv[1]).read_bytes()),indent=2))
