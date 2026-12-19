#!/usr/bin/env python3
"""Import actual Java files into offline wiki; does not execute or edit Java. Python 3 standard library only."""
import argparse, collections, hashlib, json, os, re, shutil, tempfile, urllib.request, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COMMIT='a9afe4900bdae1a522b55f6168b38320329ed7c7'
URL='https://codeload.github.com/Alcatergit/Hbm-s-Nuclear-Tech-GIT/zip/'+COMMIT

def writejs(path,text):path.write_text(text.replace('</script','<\\/script'),encoding='utf-8')
def path_for(p):
    p=p.replace('\\','/');mark='src/main/java/'
    if mark in p:p=p[p.index(mark):]
    else:
        m=re.search(r'(?:^|/)(com|api|glmath|net)/',p)
        if not m:return None
        p=mark+p[m.start()+int(p[m.start()]=='/'):]
    return p if p.endswith('.java') and '..' not in p.split('/') else None

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('source',nargs='?',type=Path);ap.add_argument('--github',action='store_true');args=ap.parse_args()
    if bool(args.source)==bool(args.github):ap.error('Specify a source folder / ZIP, or --github')
    with tempfile.TemporaryDirectory() as td:
        src=args.source
        if args.github:
            src=Path(td)/'source.zip';print('Downloading fixed commit:',COMMIT,flush=True)
            with urllib.request.urlopen(urllib.request.Request(URL,headers={'User-Agent':'NTM-SourceAtlas/1.0'}),timeout=120) as r,src.open('wb') as f:shutil.copyfileobj(r,f)
        records={};errors=[];licenses={};skipped=[]
        def add(p,b):
            target=path_for(p)
            if target:
                try:records[target]=b.decode('utf-8')
                except UnicodeDecodeError:errors.append(p)
            elif re.search(r'(?:^|/)(LICENSE(?:\.LESSER|\.txt|\.md)?|COPYING(?:\.LESSER)?|NOTICE(?:\.txt)?)$',p,re.I):
                # Preserve upstream notices when distributed with the imported source.
                if len(b)<1000000:licenses[p.split('/')[-1]]=b
        if src.is_dir():
            for f in src.rglob('*'):
                if f.is_file() and not any(x in ('.git','.gradle','.idea','build','run') for x in f.relative_to(src).parts) and (f.suffix=='.java' or f.name.startswith(('LICENSE','COPYING','NOTICE'))):
                    add(f.relative_to(src).as_posix(),f.read_bytes())
        else:
            with zipfile.ZipFile(src) as z:
                for i in z.infolist():
                    if i.is_dir():continue
                    if '/src/main/java/' in '/'+i.filename or i.filename.startswith(('src/main/java/','com/','api/','glmath/','net/')) or re.search(r'/(?:LICENSE|COPYING|NOTICE)[^/]*$',i.filename):
                        if i.filename.endswith('.java') or re.search(r'/(?:LICENSE|COPYING|NOTICE)[^/]*$',i.filename):add(i.filename,z.read(i))
        if not records:raise SystemExit('No Java files found; source must contain src/main/java or Java package roots.')
        folder=ROOT/'java-data';tmp=Path(td)/'java-data';tmp.mkdir();keys=sorted(records);idx={}
        for start in range(0,len(keys),20):
            k=start//20;subset={p:records[p] for p in keys[start:start+20]};idx.update({p:k for p in subset});writejs(tmp/f'{k}.js','window.NTM_JAVA_FILES=window.NTM_JAVA_FILES||{};Object.assign(window.NTM_JAVA_FILES,'+json.dumps(subset,ensure_ascii=True,separators=(',',':'))+');\n')
        if folder.exists():shutil.rmtree(folder)
        shutil.copytree(tmp,folder)
        meta={'files':len(keys),'lines':sum(len(v.split('\n')) for v in records.values()),'origin':('GitHub '+COMMIT if args.github else str(src.name)),'decodeErrors':errors}
        writejs(ROOT/'java-index.js','window.NTM_JAVA_INDEX='+json.dumps(idx,separators=(',',':'))+';window.NTM_JAVA_FILES={};window.NTM_JAVA_IMPORT_META='+json.dumps(meta,ensure_ascii=True)+';\n')
        lic=ROOT/'upstream-notices';lic.mkdir(exist_ok=True)
        for n,b in licenses.items():(lic/n).write_bytes(b)
        print(json.dumps(meta,ensure_ascii=False));print('Open index.html; all imported Java is available offline. No Java files were edited.')
if __name__=='__main__':main()
