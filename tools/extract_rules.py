import struct, json
d = open('T2A.EXE','rb').read()
DATA_VA, DATA_RAW, DATA_SIZE = 0x40a000, 0xa000, 0x8000
def at(va):
    if not (DATA_VA <= va < DATA_VA+DATA_SIZE):
        return None
    return d[DATA_RAW + (va-DATA_VA):]
def s(va):
    b = at(va)
    if b is None:
        return None
    return b[:24].split(b'\0')[0].decode('latin-1')

va = 0x40a038
groups = []
cur = []
guard = 0
while len(groups) < 27 and guard < 5000:
    guard += 1
    vals = struct.unpack_from('<4I', d, DATA_RAW + (va-DATA_VA))
    if vals[1] == 0:
        groups.append(cur)
        cur = []
        va += 16
        continue
    left, match, right, out = (s(v) for v in vals)
    cur.append([left, match, right, out])
    va += 16
if cur:
    groups.append(cur)
print('groups', len(groups), 'total rules', sum(len(g) for g in groups))
print('per group', [len(g) for g in groups])
print('first rule of group1', groups[1][0])
print('last group first rule', groups[26][0] if len(groups) > 26 else None)
json.dump(groups, open('rules.json','w'), indent=0)
