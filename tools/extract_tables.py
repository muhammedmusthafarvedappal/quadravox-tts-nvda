import struct, capstone, re, json
d = open('concatenate.exe','rb').read()
IMAGE=0x400000
pe = struct.unpack_from('<I', d, 0x3c)[0]
nsec = struct.unpack_from('<H', d, pe+6)[0]
optsz = struct.unpack_from('<H', d, pe+20)[0]
imgbase = struct.unpack_from('<I', d, pe+24+28)[0]
secs=[]
o=pe+24+optsz
for i in range(nsec):
    name=d[o:o+8].rstrip(b'\0').decode()
    vs,va,rs,rp=struct.unpack_from('<IIII',d,o+8)
    secs.append((name,va,vs,rp,rs)); o+=40
cs=[s for s in secs if s[0]=='.text'][0]
code=d[cs[3]:cs[3]+cs[4]]
base=imgbase+cs[1]
md=capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32); md.skipdata=True
offs={}; lens={}
regs={}
pat_imm=re.compile(r'dword ptr \[(edx|ecx) \+ (0x[0-9a-f]+)\], (0x[0-9a-f]+)')
pat_reg=re.compile(r'dword ptr \[(edx|ecx) \+ (0x[0-9a-f]+)\], (eax|ebx|esi|edi)')
started=False
for i in md.disasm(code, base):
    if i.address == 0x409356:
        started=True
    if not started: continue
    if i.address > 0x410100: break
    if i.mnemonic == 'mov' and re.match(r'^(eax|ebx|ecx|edx|esi|edi), 0x', i.op_str):
        r,v = i.op_str.split(', ')
        regs[r]=int(v,16)
        continue
    if i.mnemonic == 'xor' and i.op_str.split(', ')[0] == i.op_str.split(', ')[1]:
        regs[i.op_str.split(', ')[0]] = 0
        continue
    m = pat_imm.search(i.op_str)
    if m:
        reg=m.group(1); idx=int(m.group(2),16)//4; val=int(m.group(3),16)
        (offs if reg=='edx' else lens)[idx]=val
        continue
    m = pat_reg.search(i.op_str)
    if m:
        reg=m.group(1); idx=int(m.group(2),16)//4; src=m.group(3)
        if src in regs:
            (offs if reg=='edx' else lens)[idx]=regs[src]
print('offsets', len(offs), 'lengths', len(lens))
present = sorted(offs)
print('first', [(k, hex(offs[k]), hex(lens.get(k,-1))) for k in present[:6]])
bad=0
for a,b in zip(present, present[1:]):
    if offs[a]+lens.get(a,0) != offs[b]:
        bad+=1
        if bad<5: print('gap at', a, b, hex(offs[a]), hex(lens.get(a,-1)), hex(offs[b]))
print('violations', bad)
last = present[-1]
print('end =', offs[last]+lens.get(last,0), 'file samples', 3828960//2)
json.dump({'offs':{str(k):v for k,v in offs.items()},'lens':{str(k):v for k,v in lens.items()}}, open('tables2.json','w'))
