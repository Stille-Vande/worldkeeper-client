"""Small bounds-checked readers for module preflight; no content execution."""
import struct
from pathlib import Path
from .common import require


def erf_entries(path):
    p = Path(path); size = p.stat().st_size
    with p.open('rb') as f:
        h = f.read(160)
        require(len(h) == 160 and h[:8] in (b'MOD V1.0', b'HAK V1.0', b'ERF V1.0'), 'Invalid resource archive header.')
        count, loc, keys, resources = struct.unpack_from('<4I', h, 16)
        require(count <= 250000 and keys + count * 24 <= size and resources + count * 8 <= size,
                'Invalid resource archive directory.')
        f.seek(keys); keydata = f.read(count * 24)
        f.seek(resources); offsets = f.read(count * 8)
        result = {}
        for i in range(count):
            name, resource_id, kind, unused = struct.unpack_from('<16sIHH', keydata, i * 24)
            require(resource_id < count, 'Invalid resource ID.')
            off, length = struct.unpack_from('<II', offsets, resource_id * 8)
            require(off + length <= size, 'Resource extends beyond the archive.')
            name = name.split(b'\0')[0].decode('ascii', 'strict').lower()
            # EE keeps the first key, including case-only duplicates. Older
            # CEP/CTP releases contain these; validate every entry's bounds but
            # return the same effective resource the game loads.
            result.setdefault((name, kind), (off, length))
        return result


def module_dependencies(path):
    entries = erf_entries(path)
    require(('module', 2014) in entries, 'Module has no module.ifo.')
    off, size = entries['module', 2014]
    require(size < 16 * 1024 * 1024, 'Module information is unexpectedly large.')
    with open(path, 'rb') as f:
        f.seek(off); b = f.read(size)
    require(len(b) >= 56 and b[:8] == b'IFO V3.2', 'Invalid module information.')
    so, sn, fo, fn, lo, ln, do, dn, io, inn, lio, lin = struct.unpack_from('<12I', b, 8)
    for offset,count,width in ((so,sn,12),(fo,fn,12),(lo,ln,16),(do,dn,1),(io,inn,1),(lio,lin,1)):
        require(offset >= 56 and offset + count * width <= len(b), 'Invalid GFF table bounds.')
    def u32(pos):
        require(0 <= pos <= len(b) - 4, 'Invalid GFF offset.')
        return struct.unpack_from('<I', b, pos)[0]
    def fields(index):
        require(index < sn and so + 12 * (index + 1) <= len(b), 'Invalid GFF structure.')
        typ, data, n = struct.unpack_from('<III', b, so + index * 12)
        require(n <= fn, 'Invalid GFF field count.')
        indices = [] if n == 0 else [data] if n == 1 else [u32(io + data + 4 * i) for i in range(n)]
        result = {}
        for j in indices:
            require(j < fn and fo + 12 * (j + 1) <= len(b), 'Invalid GFF field.')
            t, label, val = struct.unpack_from('<III', b, fo + 12 * j)
            require(label < ln, 'Invalid GFF label.')
            name = b[lo + 16 * label:lo + 16 * (label + 1)].split(b'\0')[0].decode('ascii')
            result[name] = (t, val)
        return result
    def string(tv):
        typ, val = tv; pos = do + val
        if typ == 10:
            n = u32(pos); pos += 4
        elif typ == 11:
            require(pos < len(b), 'Invalid resource reference.'); n = b[pos]; pos += 1
        else:
            return ''
        require(n <= 4096 and pos + n <= len(b), 'Invalid string length.')
        return b[pos:pos + n].decode('cp1252')
    root = fields(0)
    haks = []
    if 'Mod_HakList' in root:
        t, val = root['Mod_HakList']; require(t == 15, 'Invalid HAK list.')
        n = u32(lio + val); require(n < 256, 'Too many HAK dependencies.')
        for i in range(n):
            child = fields(u32(lio + val + 4 + 4 * i))
            if 'Mod_Hak' in child: haks.append(string(child['Mod_Hak']))
    elif 'Mod_Hak' in root:
        value = string(root['Mod_Hak'])
        if value: haks.append(value)
    tlk = string(root.get('Mod_CustomTlk', (10, 0))) if 'Mod_CustomTlk' in root else ''
    return {'haks': haks, 'tlk': tlk, 'resources': len(entries)}

