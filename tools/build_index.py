#!/usr/bin/env python3
"""Build offline wiki index from an NTM JAR; no third-party packages required."""
import argparse,collections,hashlib,json,re,struct,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def parse(data):
    p=0
    def take(n):
        nonlocal p
        b=data[p:p+n];p+=n;return b
    def u1():return int.from_bytes(take(1),'big')
    def u2():return int.from_bytes(take(2),'big')
    def u4():return int.from_bytes(take(4),'big')
    assert u4()==0xcafebabe
    minor,major=u2(),u2(); count=u2(); cp=[None]*count;i=1
    while i<count:
        t=u1()
        if t==1: cp[i]=(t,take(u2()).decode('utf-8','replace'))
        elif t in (3,4): cp[i]=(t,struct.unpack('>i' if t==3 else '>f',take(4))[0])
        elif t in (5,6): cp[i]=(t,struct.unpack('>q' if t==5 else '>d',take(8))[0]);i+=1
        elif t in (7,8,16,19,20):cp[i]=(t,u2())
        elif t in (9,10,11,12,17,18):cp[i]=(t,u2(),u2())
        elif t==15:cp[i]=(t,u1(),u2())
        else:raise ValueError(t)
        i+=1
    def utf(i): return cp[i][1] if i else ''
    def cls(i): return utf(cp[i][1]).replace('/','.') if i else ''
    access=u2(); name=cls(u2()); parent=cls(u2()); interfaces=[cls(u2()) for _ in range(u2())]
    def members():
        out=[]
        for _ in range(u2()):
            flags,n,d=u2(),utf(u2()),utf(u2()); row=[n,d,flags]
            for _ in range(u2()):
                k,size=utf(u2()),u4();b=take(size)
                if k=='ConstantValue' and size==2:
                    v=cp[int.from_bytes(b,'big')]; val=utf(v[1]) if v[0]==8 else v[1]
                    if isinstance(val,(str,int,float)) and str(val) not in ('nan','inf','-inf'):row.append(val)
            out.append(row)
        return out
    fields=members();methods=members();source=''
    for _ in range(u2()):
        k,size=utf(u2()),u4();b=take(size)
        if k=='SourceFile':source=utf(int.from_bytes(b,'big'))
    refs=set(); links=set(); strings=[]; registry=[]
    for x in cp:
        if not x:continue
        t=x[0]
        if t==7:
            v=utf(x[1]);refs.update(a.replace('/','.') for a in re.findall(r'L([^;]+);',v)) if v.startswith('[') else refs.add(v.replace('/','.'))
        elif t==12:refs.update(a.replace('/','.') for a in re.findall(r'L([^;]+);',utf(x[2])))
        elif t in (9,10,11):
            owner=cls(x[1]);nt=cp[x[2]];member=utf(nt[1]);
            if owner.startswith(('com.hbm.','api.hbm.')):links.add((owner,member))
            if owner in ('com.hbm.blocks.ModBlocks','com.hbm.items.ModItems') and t==9:registry.append(member)
        elif t==8:
            v=utf(x[1]);
            if len(v)<180 and (re.search(r'^(container\.|tile\.|item\.|gui\.|desc\.|hbm:|textures/|models/|sounds/)',v) or re.search(r'\.(png|obj|dae|hmf|json|ogg)$',v)):strings.append(v)
    for row in fields+methods:refs.update(a.replace('/','.') for a in re.findall(r'L([^;]+);',row[1]))
    refs.update(interfaces);refs.add(parent);refs.discard(name);refs.discard('')
    return dict(n=name,p=parent,i=interfaces,a=access,f=fields,m=methods,r=sorted(refs),k=sorted(set(strings)),g=sorted(set(registry)),s=source,v=major)

def writejs(name,var,obj):
    (ROOT/name).write_text('window.'+var+'='+json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False)+';\n',encoding='utf8')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('jar',type=Path);args=ap.parse_args();jar=args.jar
    with zipfile.ZipFile(jar) as z:
        entries=z.infolist(); classes=[]; errors=[]
        for f in entries:
            if f.filename.endswith('.class'):
                try:classes.append(parse(z.read(f)))
                except Exception as e:errors.append([f.filename,str(e)])
        classes.sort(key=lambda c:c['n']); ids={c['n']:i for i,c in enumerate(classes)}
        lang={}
        for l in z.read('assets/hbm/lang/en_us.lang').decode('utf8','replace').splitlines():
            if '=' in l and not l.startswith('#'):
                k,v=l.split('=',1);lang[k]=v
        assets=[[f.filename,f.file_size] for f in entries if not f.is_dir() and not f.filename.endswith('.class')]; assets.sort()
        pngdir=ROOT/'previews';pngdir.mkdir(exist_ok=True)
        preview={}
        for path,size in assets:
            if path.startswith('assets/hbm/textures/gui/') and path.endswith('.png') and size<400000 and path.count('/')<=5:
                fname=hashlib.sha1(path.encode()).hexdigest()[:14]+'.png';(pngdir/fname).write_bytes(z.read(path));preview[path]='previews/'+fname
        # All local class references and reverse relationships, not call-graph guarantees.
        for c in classes:
            c['r']=[ids[x] for x in c['r'] if x in ids]
        meta=dict(file=jar.name,sha256=hashlib.sha256(jar.read_bytes()).hexdigest(),entries=len(entries),classes=len(classes),errors=errors,version='3.0.3',mc='1.12.2',repo='https://github.com/Alcatergit/Hbm-s-Nuclear-Tech-GIT',branch='Custom-1.12.2')
        writejs('index-data.js','NTM_DATA',dict(meta=meta,classes=classes,assets=assets,lang=lang,preview=preview));print(meta);print('assets',len(assets),'translations',len(lang),'previews',len(preview))
if __name__=='__main__':main()
