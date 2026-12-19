"""Build small self-contained inventory previews from the original mod PNGs.
Cubes are an isometric approximation of vanilla cube models, not game renders.
Unresolved records receive a clearly identified generic symbol."""
from pathlib import Path
import json, sys, zipfile, re, base64, io, collections
from PIL import Image, ImageEnhance, ImageDraw
root=Path(__file__).resolve().parents[1]
v=json.loads((root/'visual-data.js').read_text().split('=',1)[1].strip().rstrip(';'))
z=zipfile.ZipFile(sys.argv[1]); names=set(z.namelist()); textures=v['textures']; models={}
for p in names:
 if re.match(r'^assets/[^/]+/models/(item|block)/.+\.json$',p):
  try: models[p]=json.loads(z.read(p).decode('utf-8-sig'))
  except (ValueError,UnicodeError): pass
bybase=collections.defaultdict(list)
for p in textures: bybase[re.sub(r'[^a-z0-9]','',Path(p).stem.lower())].append(p)
def png(p):
 im=Image.open(root/p).convert('RGBA'); w,h=im.size
 if textures[p][2] and h>w and h%w==0:im=im.crop((0,0,w,w))
 return im

def sprite(p):
 im=png(p); box=im.getbbox()
 if box:im=im.crop(box)
 im.thumbnail((58,58),Image.Resampling.NEAREST)
 if max(im.size)<48:
  scale=max(1,48//max(im.size)); im=im.resize((im.width*scale,im.height*scale),Image.Resampling.NEAREST)
 o=Image.new('RGBA',(64,64));o.alpha_composite(im,((64-im.width)//2,(64-im.height)//2));return o

def model(p):
 t={};chain=[];seen=set()
 while p in models and p not in seen:
  seen.add(p);m=models[p];chain.append(m); par=m.get('parent','');ns,_,k=par.partition(':');
  if not _:ns,k='minecraft',ns
  p=f'assets/{ns}/models/{k}.json';
 for m in reversed(chain):
  for k,val in m.get('textures',{}).items():
   if isinstance(val,str):t[k]=val
 return t,par if chain else ''

def gettex(t,k):
 x=t.get(k,'');seen=set()
 while x.startswith('#') and x not in seen:
  seen.add(x);x=t.get(x[1:],'')
 if not x:return None
 ns,sep,p=x.partition(':');ns,p=(ns,p) if sep else ('hbm',ns)
 p=f'assets/{ns}/textures/{p}.png';return p if p in textures else None

def cube(paths):
 # inverse affine mapping of 3 visible faces into a 64x64 canvas
 import numpy as np
 out=Image.new('RGBA',(64,64))
 for p,pts,shade in zip(paths,[[(32,3),(60,17),(4,17)],[(4,17),(32,31),(4,47)],[(32,31),(60,17),(32,61)]],[1,.77,.59]):
  im=png(p).resize((32,32),Image.Resampling.NEAREST); im=ImageEnhance.Brightness(im).enhance(shade)
  a,b,c=np.array(pts,float); mat=np.column_stack(((b-a)/32,(c-a)/32));inv=np.linalg.inv(mat);offset=-inv@a
  layer=im.transform((64,64),Image.Transform.AFFINE,(inv[0,0],inv[0,1],offset[0],inv[1,0],inv[1,1],offset[1]),resample=Image.Resampling.NEAREST);out.alpha_composite(layer)
 return out

def uri(im):
 f=io.BytesIO();im.save(f,'PNG',optimize=True);return 'data:image/png;base64,'+base64.b64encode(f.getvalue()).decode()
# Keep canonical model mapping; improve missing metadata/legacy spellings without claiming exact visual variants.
manual={'acid_block':'blocks/acid_still','tape_recorder':'blocks/deco_tape_recorder','wire_advanced_alloy':'items/wire_advancedalloy','canister_generic':'items/canister_blank','oil_canola':'items/canister_canola'}
icons=[]; index={}; counts=collections.Counter();fallbacks=[]
for i,e in enumerate(v['entries']):
 n=e['name'];p=e['hero'];kind=e['kind'];quality='texture';source=p
 if not p:
  if n in manual: p='assets/hbm/textures/'+manual[n]+'.png'
  if p not in textures:p=None
  if not p:
   norm=lambda s:re.sub(r'[^a-z0-9]','',s.lower())
   a=bybase.get(norm(n),[])
   if not a and '.' in n:a=bybase.get(norm(n.split('.')[0]),[])
   a=sorted(a,key=lambda p:(('/items/' if kind=='item' else '/blocks/') not in p,len(p),p))
   if a:p=a[0]
  if p:
   e['hero']=p;e['textures']=list(dict.fromkeys([p]+e['textures']));e['match']='name';source=p;quality='variant'
 if p:
  im=sprite(p)
  if quality!='variant':quality='sprite' if '/items/' in p else 'texture'
  # Prefer the actual inventory sprite, otherwise show cube for supported cube models.
  if kind=='block' and '/items/' not in p:
   for mp in e['models']:
    if '/block/' not in mp:continue
    t,parent=model(mp)
    if parent not in ('block/cube_all','minecraft:block/cube_all','block/cube_column','minecraft:block/cube_column','block/cube_bottom_top','minecraft:block/cube_bottom_top','block/orientable','minecraft:block/orientable','block/cube','minecraft:block/cube'):continue
    faces=[gettex(t,'up') or gettex(t,'top') or gettex(t,'end') or gettex(t,'all'),gettex(t,'north') or gettex(t,'front') or gettex(t,'side') or gettex(t,'all'),gettex(t,'east') or gettex(t,'side') or gettex(t,'all')]
    if all(faces):im=cube(faces);quality='cube';break
  key=uri(im)
  if key not in index:index[key]=len(icons);icons.append(key)
  e['icon']=index[key];e['iconType']=quality
 else:
  e['icon']=None;e['iconType']='fallback';fallbacks.append((kind,n))
 counts[e['iconType']]+=1
v['counts']['missing']=len(fallbacks);v['counts']['iconTypes']=dict(counts)
(root/'visual-data.js').write_text('window.NTM_VISUAL='+json.dumps(v,ensure_ascii=False,separators=(',',':'))+';\n')
(root/'icon-data.js').write_text('window.NTM_ICONS='+json.dumps(icons,separators=(',',':'))+';\n')
print(counts,'unique',len(icons),'missing',len(fallbacks))
