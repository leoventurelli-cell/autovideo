"""Vídeo da MOAB com cada imagem escolhida à mão e presa ao trecho da fala (sem publicar)."""
import sys, re, time, html, subprocess
sys.path.insert(0, '.')
import main, video
API = "https://commons.wikimedia.org/w/api.php"
ATAQUE = "GBU-43 MOAB Iran 2027.webm"
# (trecho da fala, [arquivos do Commons em ordem de preferência], segundo inicial se for vídeo)
CENAS = [
    ("Os Estados Unidos lançaram", [ATAQUE], 0),
    ("Ela pesa quase", ["MOAB bomb.jpg"], 0),
    ("Foi na sexta", ["MC-130J Commando II near Hurlburt Field.jpg"], 0),
    ("O alvo foi", [ATAQUE], 10.6),
    ("O comando militar", ["United Arab Emirates, Oman, and the Persian Gulf (MODIS 2016-04-29).jpg"], 0),
    ("a ilha de Farsi", ["Farsi island-en.png"], 0),
    ("E tem um detalhe", ["MC-130J Commando II taking off.JPG"], 0),
    ("Ela desliza", [ATAQUE], 8),
    ("Ela também não", ["MOABprototype.jpg"], 0),
    ("Explode perto", [ATAQUE], 16.4),
    ("A força é", ["MOABAFAM.JPG"], 0),
    ("mas a bomba de Hiroshima", ["Atomic cloud over Hiroshima.jpg"], 0),
    ("Antes disso", ["?MOAB Afghanistan", "?MOAB strike Achin", "?Nangarhar airstrike",
                     "MC-130J Commando II Low Level Flight over Ukraine and the Black Sea (6781639).jpg"], 7),
    ("Segundo os americanos", ["Iss069e056939.jpg"], 0),
    ("Até agora", ["Oil tanker Niovi seized by Iran's Islamic Revolutionary Guard Corps Navy.webm"], 14),
    ("Você acha", ["MC-130J Commando II Low Level Flight over Ukraine and the Black Sea (6781642).jpg"], 0),
]
FIM = {10.6: 11.9, 8: 11.9}  # para antes do clarão que deixa a câmera térmica preta
CACHE = {}


def pedir(**kw):
    for espera in (0, 5, 10, 20, 30):
        time.sleep(espera)
        try:
            r = video._get_commons(API, params={"action": "query", "format": "json", "formatversion": 2, "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1920, **kw}).json()
            pgs = [p for p in r.get("query", {}).get("pages", []) if p.get("imageinfo")]
            if pgs:
                return sorted(pgs, key=lambda p: p.get("index", 0))
        except Exception as e:
            print("   ", str(e)[:150])
    return []


def baixar(nome, pasta):
    if nome in CACHE:
        return CACHE[nome]
    if nome.startswith("?"):
        pgs = pedir(generator="search", gsrnamespace=6, gsrlimit=30, gsrsearch=nome[1:])
        print("   busca", nome, [p["title"][5:] for p in pgs])
        pgs = [p for p in pgs if re.search(r"moab|gbu-43|nangarhar airstrike|achin", p["title"], re.I) and "iran" not in p["title"].lower()
               and p["title"][5:] not in [a for _, l, _ in CENAS for a in l] and p["imageinfo"][0]["mime"] in video.VIDEO_MIME]
    else:
        pgs = pedir(titles="File:" + nome)
    if not pgs:
        return None
    ii = pgs[0]["imageinfo"][0]; titulo = pgs[0]["title"][5:]
    ehvideo = ii["mime"] in video.VIDEO_MIME
    url = ii["url"] if ehvideo else (ii.get("thumburl") or ii["url"])
    ext = "." + ii["url"].split("?")[0].rsplit(".", 1)[-1].lower() if ehvideo else ".jpg"
    arq = pasta / f"orig_{len(CACHE)}{ext}"
    with video._get_commons(url, timeout=180) as d:
        d.raise_for_status(); arq.write_bytes(d.content)
    if not ehvideo:
        video._normalizar_foto(arq)
    m = ii.get("extmetadata", {})
    autor = re.sub("<[^>]+>", "", html.unescape(m.get("Artist", {}).get("value", ""))).strip()[:80]
    lic = m.get("LicenseShortName", {}).get("value", "")
    desc = re.sub("<[^>]+>", "", html.unescape(m.get("ImageDescription", {}).get("value", "")))[:400]
    video.CREDITOS.append(f"{titulo}: {autor or 'Wikimedia Commons'} ({lic}, Wikimedia Commons)")
    video.reservar_foto("commons", titulo)
    print(f"   OK {titulo} | {lic} | {autor} | {video.duracao(arq) if ehvideo else ''} | {desc}")
    CACHE[nome] = (arq, ehvideo)
    return CACHE[nome]


def norm(t):
    return re.sub(r"[^a-z0-9]", "", video._sem_acento(t))


def plano(roteiro, palavras, total):
    texto, donos = "", []
    for k, p in enumerate(palavras):
        n = norm(p["texto"]); texto += n; donos += [k] * len(n)
    cortes, pos = [], 0
    for trecho, _, _ in CENAS:
        achou = texto.index(norm(trecho), pos); pos = achou + 1
        cortes.append(palavras[donos[achou]]["inicio"])
    cortes[0] = 0.0; cortes.append(total)
    video._DUR = [b - a for a, b in zip(cortes, cortes[1:])]
    for (t, _, _), d in zip(CENAS, video._DUR): print(f"   {d:5.1f}s  {t}")
    return [(f"cena{k}", d) for k, d in enumerate(video._DUR)]


def clipes(cenas, pasta, **kw):
    saida = {}
    for k, (trecho, nomes, ini) in enumerate(CENAS):
        item = next((x for x in (baixar(n, pasta) for n in nomes) if x), None)
        assert item, f"sem imagem para: {trecho}"
        arq, ehvideo = item
        if ehvideo:
            corte = pasta / f"clipe_{k}_commons.mp4"
            resta = FIM.get(ini, video.duracao(arq)) - ini
            dur = min(video._DUR[k] + 0.3, resta)
            lento = max(1.0, (video._DUR[k] + 0.3) / dur)  # se o trecho acabar antes, passa mais devagar (sem repetir)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(ini), "-t", f"{dur:.2f}", "-i", str(arq), "-an",
                            "-vf", f"setpts={lento:.3f}*(PTS-STARTPTS),scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(corte)], check=True)
            print(f"   corte {trecho}: {ini}s +{dur:.1f}s, {lento:.2f}x mais lento")
            saida[f"cena{k}"] = corte
        else:
            foto = pasta / f"clipe_{k}.jpg"; foto.write_bytes(arq.read_bytes()); saida[f"cena{k}"] = foto
    return saida


video._plano_curto, video.baixar_clipes = plano, clipes
sys.argv = ["main.py", "--formato", "curto", "--sem-publicar", "--tema", open("testes_texto/moab.txt", encoding="utf-8").read()]
main.main()
