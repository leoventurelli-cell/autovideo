"""Confere a lista de assuntos.py SEM usar IA: quantas fotos novas cada um tem e quais seriam as primeiras.
Escreve lista.txt e uma folha de fotos do ranking de teste. Nada é publicado."""
import io
import sys
from pathlib import Path

import requests
from PIL import Image, ImageDraw

import assuntos
import pauta
import roteiro
import video

todos = {c["nome"]: c for _, l in assuntos.CATEGORIAS for c in l}
for r in assuntos.RANKINGS:
    todos.update({c["nome"]: c for c in r[3] if c["nome"] not in todos})
linhas, folhas = [], []
parte, partes = int(sys.argv[1]), int(sys.argv[2])
for c in list(todos.values())[parte::partes]:
    nome = c["nome"].split(" (")[0]
    nomes = list(dict.fromkeys(n for n in (c["nome_en"], c["cientifico"], nome) if len(n) >= 4))
    n = video.fotos_livres(nomes)
    artigo = len(roteiro.artigo_wikipedia(c["nome"]) or roteiro.artigo_wikipedia(c["nome_en"]))
    achadas = []
    for x in nomes:
        for p in video._paginas_do_assunto(x):
            ii, t = p["imageinfo"][0], p["title"][5:]
            if (ii["mime"] in video.FOTO_MIME and not video._arquivo_ruim(t, x) and not video.foto_ja_usada("commons", t)
                    and (p["principal"] or video._tem_palavra(t, nomes)) and not video._tem_palavra(t, video.ITEM_NAO_E)
                    and min(ii["width"], ii["height"]) >= 400 and 0.45 < ii["width"] / ii["height"] < 2.2
                    and t not in [a[0] for a in achadas]):
                achadas.append((t, ii.get("thumburl") or ii["url"]))
    linhas.append(f"{'OK ' if n >= 8 and artigo else 'so ranking' if n >= 3 and artigo else 'FALTA'}\t{n}\t{artigo}\t{c['nome']}\t{[a[0] for a in achadas[:3]]}")
    print(linhas[-1], flush=True)
    folhas.append((c["nome"], [a[1] for a in achadas[:5]]))
Path("lista.txt").write_text("\n".join(linhas), encoding="utf-8")
largura, altura = 180, 130
folha = Image.new("RGB", (largura * 5, (altura + 16) * len(folhas)), "white")
d = ImageDraw.Draw(folha)
for y, (nome, urls) in enumerate(folhas):
    d.text((4, y * (altura + 16) + 2), nome.encode("ascii", "replace").decode(), fill="black")
    for x, u in enumerate(urls):
        try:
            im = Image.open(io.BytesIO(video._get_commons(u.replace("/1920px-", "/330px-"), timeout=60).content)).convert("RGB")
            im.thumbnail((largura - 4, altura))
            folha.paste(im, (x * largura, y * (altura + 16) + 15))
        except Exception as erro:
            print("foto", nome, str(erro)[:80])
folha.save(f"folha_{parte}.jpg", quality=80)
