"""Build the self-contained offline edition from local wiki files."""
from pathlib import Path
import base64, json, re, sys
root = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1]) if len(sys.argv)>1 else root.parent / 'NTM-Wiki-Modern.html'
s = (root/'index.html').read_text(encoding='utf-8')
s = s.replace('<link rel="stylesheet" href="style.css">','<style>'+ (root/'style.css').read_text(encoding='utf-8') +'</style>')
for name in ['index-data.js','wiki-content.js','visual-data.js','visual-ui.js','icon-data.js','app.js']:
    data = (root/name).read_text(encoding='utf-8')
    if name=='index-data.js':
        data = re.sub(r'previews/[0-9a-f]+\.png',lambda m:'data:image/png;base64,'+base64.b64encode((root/m[0]).read_bytes()).decode('ascii'),data)
    if name=='visual-ui.js':
        paths=json.loads((root/'visual-data.js').read_text(encoding='utf-8').split('=',1)[1].strip().rstrip(';'))['textures']
        data='window.NTM_TEXTURE_URLS='+json.dumps({p:'data:image/png;base64,'+base64.b64encode((root/p).read_bytes()).decode('ascii') for p in paths},separators=(',',':'))+';'
    data=re.sub(r'</script',lambda m:r'<\/script',data,flags=re.I)
    s=s.replace(f'<script src="{name}"></script>',f'<script>{data}</script>')
out.write_text(s,encoding='utf-8')
print(out, out.stat().st_size)
