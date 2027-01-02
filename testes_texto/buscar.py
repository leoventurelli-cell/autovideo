import sys,time,json;sys.path.insert(0,'.')
import video,re,html
out=[]
for q in open('testes_texto/busca.txt',encoding='utf-8').read().splitlines():
    if not q.strip(): continue
    out.append('## '+q)
    try:
        r=video._get_commons("https://commons.wikimedia.org/w/api.php",params={"action":"query","format":"json","formatversion":2,"generator":"search","gsrnamespace":6,"gsrlimit":25,"gsrsearch":q,"prop":"imageinfo","iiprop":"url|size|mime|extmetadata"}).json()
    except Exception as e: out.append(str(e)); continue
    for p in sorted(r.get("query",{}).get("pages",[]),key=lambda p:p.get("index",99)):
        ii=(p.get("imageinfo") or [{}])[0]; m=ii.get("extmetadata",{}); t=p["title"][5:]
        if ii.get("mime") not in video.VIDEO_MIME+video.FOTO_MIME: continue
        d=re.sub("<[^>]+>","",html.unescape(m.get("ImageDescription",{}).get("value","")))[:260].replace("\n"," ")
        out.append(f"{'USADA ' if video.foto_ja_usada('commons',t) else ''}{t} | {ii['mime']} {ii.get('width')}x{ii.get('height')} {ii.get('size',0)//1000}kB {ii.get('duration','')} | {m.get('LicenseShortName',{}).get('value')} | {m.get('DateTimeOriginal',{}).get('value','')[:40]} | {d}")
    time.sleep(2)
open('teste_saida/busca.txt','w',encoding='utf-8').write("\n".join(out))
