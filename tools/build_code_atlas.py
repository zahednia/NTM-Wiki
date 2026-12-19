#!/usr/bin/env python3
"""Read JVM Code and LineNumberTable directly from the matching class files. No Java reconstruction."""
import argparse, json, zipfile, struct, hashlib, collections
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
# Standard JVM opcodes, in numeric order (0x00–0xca).
OPS='nop aconst_null iconst_m1 iconst_0 iconst_1 iconst_2 iconst_3 iconst_4 iconst_5 lconst_0 lconst_1 fconst_0 fconst_1 fconst_2 dconst_0 dconst_1 bipush sipush ldc ldc_w ldc2_w iload lload fload dload aload iload_0 iload_1 iload_2 iload_3 lload_0 lload_1 lload_2 lload_3 fload_0 fload_1 fload_2 fload_3 dload_0 dload_1 dload_2 dload_3 aload_0 aload_1 aload_2 aload_3 iaload laload faload daload aaload baload caload saload istore lstore fstore dstore astore istore_0 istore_1 istore_2 istore_3 lstore_0 lstore_1 lstore_2 lstore_3 fstore_0 fstore_1 fstore_2 fstore_3 dstore_0 dstore_1 dstore_2 dstore_3 astore_0 astore_1 astore_2 astore_3 iastore lastore fastore dastore aastore bastore castore sastore pop pop2 dup dup_x1 dup_x2 dup2 dup2_x1 dup2_x2 swap iadd ladd fadd dadd isub lsub fsub dsub imul lmul fmul dmul idiv ldiv fdiv ddiv irem lrem frem drem ineg lneg fneg dneg ishl lshl ishr lshr iushr lushr iand land ior lor ixor lxor iinc i2l i2f i2d l2i l2f l2d f2i f2l f2d d2i d2l d2f i2b i2c i2s lcmp fcmpl fcmpg dcmpl dcmpg ifeq ifne iflt ifge ifgt ifle if_icmpeq if_icmpne if_icmplt if_icmpge if_icmpgt if_icmple if_acmpeq if_acmpne goto jsr ret tableswitch lookupswitch ireturn lreturn freturn dreturn areturn return getstatic putstatic getfield putfield invokevirtual invokespecial invokestatic invokeinterface invokedynamic new newarray anewarray arraylength athrow checkcast instanceof monitorenter monitorexit wide multianewarray ifnull ifnonnull goto_w jsr_w breakpoint'.split()
assert len(OPS)==203 and OPS[0xb6]=='invokevirtual' and OPS[0xaa]=='tableswitch'
class R:
    def __init__(self,b):self.b=b;self.p=0
    def take(self,n):b=self.b[self.p:self.p+n];self.p+=n;return b
    def u1(self):return self.take(1)[0]
    def u2(self):return int.from_bytes(self.take(2),'big')
    def u4(self):return int.from_bytes(self.take(4),'big')
    def attrs(self):
        for _ in range(self.u2()):yield self.u2(),self.take(self.u4())
def parse(data):
    r=R(data); assert r.u4()==0xcafebabe;r.take(4);cp=[None]*r.u2();i=1
    while i<len(cp):
        t=r.u1()
        if t==1:cp[i]=(t,r.take(r.u2()).decode('utf8','replace'))
        elif t in (3,4):cp[i]=(t,struct.unpack('>i' if t==3 else '>f',r.take(4))[0])
        elif t in (5,6):cp[i]=(t,struct.unpack('>q' if t==5 else '>d',r.take(8))[0]);i+=1
        elif t in (7,8,16,19,20):cp[i]=(t,r.u2())
        elif t in (9,10,11,12,17,18):cp[i]=(t,r.u2(),r.u2())
        elif t==15:cp[i]=(t,r.u1(),r.u2())
        else:raise ValueError(t)
        i+=1
    def utf(i):return cp[i][1]
    def val(i):
        v=cp[i];t=v[0]
        if t==7:return utf(v[1]).replace('/','.')
        if t in (9,10,11):return val(v[1])+'.'+utf(cp[v[2]][1])+':'+utf(cp[v[2]][2])
        if t in (17,18):return 'bootstrap#'+str(v[1])+' '+utf(cp[v[2]][1])+':'+utf(cp[v[2]][2])
        if t==8:return repr(utf(v[1]))
        if t==15:return 'handle '+str(v[1])+' '+val(v[2])
        if t==16:return utf(v[1])
        return str(v[1])
    r.u2();name=val(r.u2());r.u2();r.take(r.u2()*2)
    for _ in range(r.u2()):
        r.take(6);list(r.attrs())
    result={}
    for _ in range(r.u2()):
        flags,n,d=r.u2(),utf(r.u2()),utf(r.u2());rows=[];exceptions=[]
        for key,b in r.attrs():
            if utf(key)!='Code':continue
            c=R(b);c.take(4);code=c.take(c.u4());
            for i in range(c.u2()):
                start,end,handler,typ=c.u2(),c.u2(),c.u2(),c.u2();exceptions.append([start,end,handler,val(typ) if typ else '*'])
            line_map=[]
            for k,raw in c.attrs():
                if utf(k)=='LineNumberTable':
                    lr=R(raw);line_map=[(lr.u2(),lr.u2()) for _ in range(lr.u2())]
            line_map.sort();j=-1;pc=0
            while pc<len(code):
                start=pc;o=code[pc];pc+=1;op=OPS[o];operand=''
                def get(n,signed=False):
                    nonlocal pc
                    v=int.from_bytes(code[pc:pc+n],'big',signed=signed);pc+=n;return v
                if o in (0x10,0x11):operand=str(get(1 if o==0x10 else 2,True))
                elif o in (0x12,0x13,0x14,0xb2,0xb3,0xb4,0xb5,0xb6,0xb7,0xb8,0xb9,0xba,0xbb,0xbd,0xc0,0xc1,0xc5):
                    operand=val(get(1 if o==0x12 else 2))
                    if o in (0xb9,0xba):pc+=2
                    if o==0xc5:operand+=' dimensions='+str(get(1))
                elif 0x15<=o<=0x19 or 0x36<=o<=0x3a or o in (0xa9,0xbc):operand=str(get(1))
                elif o==0x84:operand=str(get(1))+' '+str(get(1,True))
                elif 0x99<=o<=0xa8 or o in (0xc6,0xc7,0xc8,0xc9):operand=str(start+get(4 if o in (0xc8,0xc9) else 2,True))
                elif o in (0xaa,0xab):
                    pc+=(4-pc%4)%4;default=start+get(4,True)
                    if o==0xaa:
                        low,high=get(4,True),get(4,True);pairs=[(i,start+get(4,True)) for i in range(low,high+1)]
                    else:pairs=[(get(4,True),start+get(4,True)) for _ in range(get(4))]
                    operand='default:'+str(default)+' '+','.join(f'{k}:{v}' for k,v in pairs)
                elif o==0xc4:
                    w=get(1);operand=OPS[w]+' '+str(get(2));
                    if w==0x84:operand+=' '+str(get(2,True))
                while j+1<len(line_map) and line_map[j+1][0]<=start:j+=1
                ln=line_map[j][1] if j>=0 else 0
                if not rows or rows[-1][0]!=ln:rows.append([ln,[]])
                rows[-1][1].append(str(start)+': '+op+(' '+operand if operand else ''))
            assert pc==len(code)
        result[(n,d)]=[[[ln,'\n'.join(ops)] for ln,ops in rows],exceptions]
    return name,result

def main():
    ap=argparse.ArgumentParser();ap.add_argument('jar',type=Path);args=ap.parse_args();d=json.loads((ROOT/'index-data.js').read_text().split('=',1)[1].strip().rstrip(';'));classes=d['classes'];assert hashlib.sha256(args.jar.read_bytes()).hexdigest()==d['meta']['sha256']
    allc={};errors=[]
    with zipfile.ZipFile(args.jar) as z:
        for f in z.namelist():
            if f.endswith('.class'):
                try:n,m=parse(z.read(f));allc[n]=m
                except Exception as e:errors.append([f,str(e)])
    byid=[];miss=[];unmatched=[];mapped=rows=ins=methods=withcode=0
    for c in classes:
        a=allc.get(c['n']);out=[]
        if a is None:miss.append(c['n']);a={}
        for n,desc,*_ in c['m']:
            code=a.get((n,desc));methods+=1
            if code is None:unmatched.append([c['n'],n,desc]);code=[[],[]]
            if code[0]:withcode+=1
            mapped+=sum(1 for l,_ in code[0] if l>0);rows+=len(code[0]);ins+=sum(x.count('\n')+1 for _,x in code[0]);out.append(code)
        byid.append(out)
    meta={'classes':len(classes),'classesRead':len(allc),'methods':methods,'methodsWithCode':withcode,'lineGroups':rows,'mappedLineGroups':mapped,'instructions':ins,'missingClasses':miss,'unmatchedMethods':unmatched,'errors':errors,'sha256':d['meta']['sha256']}
    outdir=ROOT/'code-data';outdir.mkdir(exist_ok=True)
    for start in range(0,len(byid),40):
        chunk=byid[start:start+40];(outdir/f'{start//40}.js').write_text('window.NTM_CODE_CHUNKS=window.NTM_CODE_CHUNKS||{};window.NTM_CODE_CHUNKS['+str(start//40)+']='+json.dumps(chunk,ensure_ascii=True,separators=(',',':'))+';\n',encoding='utf8')
    (ROOT/'code-manifest.js').write_text('window.NTM_CODE_META='+json.dumps(meta,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf8')
    print(json.dumps({k:v if not isinstance(v,list) else len(v) for k,v in meta.items()}));print(errors[:10],unmatched[:5])
if __name__=='__main__':main()
