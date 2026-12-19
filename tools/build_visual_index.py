"""Extract original texture files and build model/registry catalogue from the mod JAR."""
from pathlib import Path
import sys, json, zipfile, re, collections
from PIL import Image
from io import BytesIO
root=Path(__file__).resolve().parents[1]
jar=Path(sys.argv[1]); z=zipfile.ZipFile(jar); names=set(z.namelist()); D=json.loads((root/'index-data.js').read_text().split('=',1)[1].strip().rstrip(';'))
textures={}; bad=[]
for p in sorted(names):
 if not re.match(r'^assets/[^/]+/textures/.+\.png$',p): continue
 raw=z.read(p)
 try:
  with Image.open(BytesIO(raw)) as im: w,h=im.size; im.verify()
 except Exception as e: bad.append([p,str(e)]);continue
 out=root/p;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(raw)
 textures[p]=[w,h,p+'.mcmeta' in names]
 if p+'.mcmeta' in names:(root/(p+'.mcmeta')).write_bytes(z.read(p+'.mcmeta'))
models={};states={}; invalid=[]
for p in sorted(names):
 if not re.match(r'^assets/[^/]+/(models/(item|block)/|blockstates/).+\.json$',p):continue
 try: obj=json.loads(z.read(p).decode('utf-8-sig'))
 except Exception: invalid.append(p);continue
 if isinstance(obj,dict): (states if '/blockstates/' in p else models)[p]=obj

def modelpath(ref,kind,namespace='hbm'):
 ns,sep,name=ref.partition(':'); ns,name=(ns,name) if sep else (namespace,ns)
 if not name.startswith(('item/','block/')):name=kind+'/'+name
 return 'assets/'+ns+'/models/'+name+'.json'
def texturepath(ref,ns):
 n,sep,p=ref.partition(':'); n,p=(n,p) if sep else (ns,n)
 return 'assets/'+n+'/textures/'+p.removesuffix('.png')+'.png'
def modelrefs(p,seen=None):
 seen=set() if seen is None else seen
 if p in seen or p not in models:return {},[]
 seen.add(p);m=models[p];ns=p.split('/')[1]; t={};chain=[p]
 parent=m.get('parent')
 if isinstance(parent,str):
  pp=modelpath(parent,'item' if '/item/' in p else 'block',ns if ':' in parent else 'minecraft')
  t,pc=modelrefs(pp,seen);chain+=pc
 t.update({k:(v,ns) for k,v in m.get('textures',{}).items() if isinstance(v,str)}) if isinstance(m.get('textures'),dict) else None
 return t,chain

def resolved(p):
 t,chain=modelrefs(p);out=[]
 # layer0, face, other texture references; ignore particle if better alternatives exist
 for k in sorted(t,key=lambda x:(x=='particle',x not in ('layer0','all','front','side','top'),x)):
  v,ns=t[k]; seen={k}
  while v.startswith('#') and v[1:] in t and v[1:] not in seen:
   seen.add(v[1:]);v,ns=t[v[1:]]
  if not v.startswith('#'):
   path=texturepath(v,ns)
   if path in textures and path not in out:out.append(path)
 return out,chain

def nested_models(v):
 if isinstance(v,dict):
  for k,x in v.items():
   if k=='model' and isinstance(x,str):yield x
   else:yield from nested_models(x)
 elif isinstance(v,list):
  for x in v:yield from nested_models(x)

def unique(a):return list(dict.fromkeys(a))
reg={}; classids={}
for i,c in enumerate(D['classes']):
 if c['n'] in ['com.hbm.blocks.ModBlocks','com.hbm.items.ModItems']:
  typ='block' if c['n'].endswith('ModBlocks') else 'item';classids[typ]=i
  for f in c['f']:
   if f[1]=='Lnet/minecraft/block/Block;' or f[1]=='Lnet/minecraft/item/Item;' or f[1].startswith('Lcom/hbm/items/'):
    reg[(typ,f[0])]=i
lang=D['lang'];entries={}
def add(kind,name):
 key=(kind,name)
 if key not in entries:entries[key]={'kind':kind,'name':name,'title':lang.get(('tile.' if kind=='block' else 'item.')+name+'.name',name),'registry':key in reg,'models':[],'textures':[],'state':None,'match':'none'}
 return entries[key]
for kind,name in reg:add(kind,name)
for k,v in lang.items():
 if k.startswith(('tile.','item.')) and k.endswith('.name'):
  kind='block' if k.startswith('tile.') else 'item';add(kind,k.split('.',1)[1][:-5])
for p in sorted(states):
 if not p.startswith('assets/hbm/'):continue
 name=p.split('/blockstates/')[1][:-5];e=add('block',name);e['state']=p
 e['models']+= [modelpath(m,'block') for m in nested_models(states[p]) if modelpath(m,'block') in models]
blocknames={n for k,n in entries if k=='block'}
for p in sorted(models):
 if not p.startswith('assets/hbm/models/item/'):continue
 name=p.split('/models/item/')[1][:-5]
 if name in blocknames:add('block',name)['models'].append(p)
 else:add('item',name)['models'].append(p)
for (kind,name),e in entries.items():
 for p in ([f'assets/hbm/models/item/{name}.json',f'assets/hbm/models/block/{name}.json'] if kind=='block' else [f'assets/hbm/models/item/{name}.json']):
  if p in models:e['models'].append(p)
 e['models']=unique(e['models']); alltex=[];chain=[]
 for p in e['models']:
  t,c=resolved(p);alltex+=t;chain+=c
 e['models']=unique(e['models']+chain);e['textures']=unique(alltex)
 if e['textures']:e['match']='model'
 else:
  candidates=[f'assets/hbm/textures/{cat}/{name}.png' for cat in (['blocks','items','models'] if kind=='block' else ['items','blocks','models'])]
  e['textures']=[p for p in candidates if p in textures]
  if e['textures']:e['match']='name'
 # Favor actual item icon if explicitly referenced for inventory; otherwise use first resolved texture.
 icon=f'assets/hbm/textures/items/{name}.png'
 e['hero']=icon if icon in e['textures'] else (e['textures'][0] if e['textures'] else None)
 e['class']=classids[kind] if e['registry'] else None
# For custom renderers and metadata variants, suggest only matching names; never claim an exact model match.
bybase=collections.defaultdict(list)
for p in textures: bybase[Path(p).stem.lower()].append(p)
for (kind,name),e in entries.items():
 if e['hero']:continue
 normname=name.lower().replace('.','_')
 candidates=[p for p in bybase[normname] if p.startswith('assets/hbm/')]
 if not candidates:
  candidates=[p for p in textures if p.startswith('assets/hbm/') and Path(p).stem.lower().startswith(normname+'_')]
  # Avoid suggesting overly broad matches for very short names.
  if len(candidates)>60:candidates=[]
 if candidates:
  candidates.sort(key=lambda p: (('/items/' if kind=='item' else '/blocks/') not in p, len(p),p))
  e['textures']=candidates;e['hero']=candidates[0];e['match']='name'
entries=sorted(entries.values(),key=lambda e:(e['kind'],e['name']))
# Preserve original path, metadata, and exact image bytes. Model records are not a runtime registry dump.
obj={'textures':textures,'entries':entries,'invalidModels':invalid,'invalidImages':bad,'counts':{'textures':len(textures),'blocks':sum(e['kind']=='block' for e in entries),'items':sum(e['kind']=='item' for e in entries),'missing':sum(not e['hero'] for e in entries),'registry':len(reg)}}
(root/'visual-data.js').write_text('window.NTM_VISUAL='+json.dumps(obj,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf-8')
print(obj['counts'], 'invalid models',len(invalid),'invalid images',bad[:5]); print(collections.Counter((e['kind'],e['match']) for e in entries))
