"""
NEXVENDAS — Short "Top 3 achados" com as ofertas que o robô de ofertas (Google Apps Script) postou.

ofertas do robô → escolhe as 3 melhores ainda não usadas → roteiro (IA) → narração → cartões dos produtos
→ vídeo 9:16 com legenda → YouTube do canal NEXVENDAS (com links de afiliado, site e Telegram na descrição)

Uso:
  python achados.py                 → gera e publica
  python achados.py --sem-publicar  → só gera o vídeo (para testar)
"""
import base64
import datetime as dt
import hashlib
import io
import json
import random
import re
import subprocess
import sys
from pathlib import Path

import requests
from cryptography.fernet import Fernet, InvalidToken
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import config
import roteiro
import video
import voz

OFERTAS_API = config._env(
    "OFERTAS_API",
    "https://script.google.com/macros/s/AKfycbwTTnXCRu8VaoSuJxq6G-Ifa3bgDXGcH6FZKzJbVlKfN_vyoXl6cxQwI0p6nPKIMD_KjQ/exec",
)
SITE = config._env("SITE_OFERTAS", "melhoresprodutos.duckdns.org")
TELEGRAM = "https://t.me/vendasarima"
CANAL_NOME = "NEXVENDAS"
USADOS = config.PASTA / "docs" / "achados_usados.json"
HISTORICO = config.PASTA / "docs" / "achados.json"
TOKEN = config.PASTA / "nexvendas.token"
W, H = 1080, 1920


# ───────────────────────── conexão do canal NEXVENDAS (token separado) ─────────────────────────
def _cifra() -> Fernet:
    if not config.YT_CLIENT_SECRET:
        raise RuntimeError("Falta o segredo YT_CLIENT_SECRET.")
    chave = hashlib.sha256(("autovideo-nexvendas:" + config.YT_CLIENT_SECRET).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(chave))


def salvar_token(refresh: str):
    TOKEN.write_bytes(_cifra().encrypt(refresh.encode()))


def carregar_token() -> str:
    if not TOKEN.exists():
        raise RuntimeError("NEXVENDAS não conectado: use o botão 'Conectar NEXVENDAS' no painel.")
    try:
        return _cifra().decrypt(TOKEN.read_bytes()).decode()
    except InvalidToken:
        raise RuntimeError("nexvendas.token não abre com o YT_CLIENT_SECRET atual. Conecte o NEXVENDAS de novo.")


# ───────────────────────── tema da época (igual ao site) ─────────────────────────
def tema_do_dia(hoje: dt.date) -> dict:
    a = hoje.year

    def pascoa(y):
        b, c, d = y % 19, y // 100, y % 100
        e, f, g = c // 4, c % 4, (c + 8) // 25
        h = (c - g + 1) // 3
        i = (19 * b + c - e - h + 15) % 30
        k, l = d // 4, d % 4
        m = (32 + 2 * f + 2 * k - i - l) % 7
        n = (b + 11 * i + 22 * m) // 451
        mes = (i + m - 7 * n + 114) // 31
        dia = ((i + m - 7 * n + 114) % 31) + 1
        return dt.date(y, mes, dia)

    def domingo(mes, n):
        d = dt.date(a, mes, 1)
        return d + dt.timedelta(days=(6 - d.weekday()) % 7 + 7 * (n - 1))

    p = pascoa(a)
    carn = p - dt.timedelta(days=47)
    nov1 = dt.date(a, 11, 1)
    bf = nov1 + dt.timedelta(days=(3 - nov1.weekday()) % 7 + 22)
    td = dt.timedelta
    temas = [
        (dt.date(a, 12, 1), dt.date(a, 12, 26), "Natal", "#c8102e", "#0f5132", "presentes de Natal"),
        (dt.date(a, 12, 27), dt.date(a, 12, 31), "Ano Novo", "#3b2a8a", "#1b1340", "achados para o Ano Novo"),
        (dt.date(a, 1, 1), dt.date(a, 1, 2), "Ano Novo", "#3b2a8a", "#1b1340", "achados para o Ano Novo"),
        (dt.date(a, 1, 15), dt.date(a, 2, 10), "Volta às aulas", "#0b5fa5", "#082f52", "achados de volta às aulas"),
        (carn - td(10), carn + td(1), "Carnaval", "#7b1fa2", "#3c0f50", "achados de Carnaval"),
        (dt.date(a, 3, 10), dt.date(a, 3, 16), "Dia do Consumidor", "#00897b", "#00332c", "ofertas do Dia do Consumidor"),
        (p - td(14), p, "Páscoa", "#6a3fb0", "#2e1a52", "achados de Páscoa"),
        (domingo(5, 2) - td(14), domingo(5, 2), "Dia das Mães", "#d81b60", "#4a0b27", "presentes para o Dia das Mães"),
        (dt.date(a, 6, 1), dt.date(a, 6, 12), "Dia dos Namorados", "#b71c1c", "#3e0000", "presentes de Dia dos Namorados"),
        (dt.date(a, 6, 13), dt.date(a, 6, 30), "Festa Junina", "#e65100", "#5d4037", "achados juninos"),
        (domingo(8, 2) - td(14), domingo(8, 2), "Dia dos Pais", "#0d47a1", "#06204a", "presentes para o Dia dos Pais"),
        (dt.date(a, 10, 1), dt.date(a, 10, 12), "Dia das Crianças", "#6200ea", "#24005a", "presentes de Dia das Crianças"),
        (dt.date(a, 11, 8), dt.date(a, 11, 11), "11.11", "#d84315", "#3e1408", "ofertas do 11.11"),
        (bf - td(7), bf + td(3), "Black Friday", "#1d1210", "#000000", "ofertas de Black Friday"),
    ]
    for ini, fim, nome, cor, cor2, chamada in temas:
        if ini <= hoje <= fim:
            return {"nome": nome, "cor": cor, "cor2": cor2, "chamada": chamada}
    return {"nome": "", "cor": "#ff4f1f", "cor2": "#1d1210", "chamada": "achados de hoje"}


# ───────────────────────── ofertas ─────────────────────────
def _ler_json(arq: Path, padrao):
    try:
        return json.loads(arq.read_text(encoding="utf-8"))
    except Exception:
        return padrao


def buscar_ofertas() -> list[dict]:
    for tentativa in range(3):
        try:
            r = requests.get(OFERTAS_API, timeout=60)
            r.raise_for_status()
            return [o for o in r.json().get("ofertas", []) if o.get("link") and o.get("img")]
        except Exception as erro:
            print(f"   ⚠️ não consegui ler as ofertas ({erro}), tentando de novo...")
    raise RuntimeError("O robô de ofertas não respondeu.")


def escolher(ofertas: list[dict], quantos: int = 99) -> list[dict]:
    usados = set(_ler_json(USADOS, []))
    novas = [o for o in ofertas if str(o.get("id")) not in usados]

    def pontos(o):
        return float(o.get("desc") or 0) * 2 + float(o.get("nota") or 0) * 10 + min(float(o.get("vendas") or 0), 10000) / 500

    return sorted(novas, key=pontos, reverse=True)[:quantos]


def marcar_usados(itens: list[dict]):
    usados = _ler_json(USADOS, [])
    usados = (usados + [str(o["id"]) for o in itens])[-300:]
    USADOS.write_text(json.dumps(usados), encoding="utf-8")


def preco_br(v) -> str:
    s = f"{float(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def vendas_br(v) -> str:
    v = float(v or 0)
    return (f"{v / 1000:.1f}".replace(".", ",").replace(",0", "") + " mil") if v >= 1000 else str(int(v))


# ───────────────────────── roteiro ─────────────────────────
def _normal(t: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFD", str(t).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _fala_do_produto(fala: str, nome: str) -> bool:
    """A fala precisa citar pelo menos uma palavra importante do nome do anúncio."""
    comuns = {"com", "para", "sem", "kit", "de", "da", "do", "em", "e", "a", "o", "novo", "nova", "original", "unidade",
              "pecas", "peca", "cor", "cores", "tamanho", "promocao", "oferta", "envio", "imediato", "pronta", "entrega"}
    chaves = [p for p in re.findall(r"[a-z0-9]+", _normal(nome)) if len(p) >= 4 and p not in comuns]
    texto = _normal(fala)
    return any(p in texto for p in chaves[:6])


def _item_seguro(o: dict) -> dict:
    nota = str(round(float(o.get("nota") or 0), 1)).replace(".", ",")
    return {"nome_curto": " ".join(o["nome"].split()[:4]),
            "fala": f"{' '.join(o['nome'].split()[:8])}. Está saindo por {preco_br(o['preco'])}, "
                    f"com nota {nota} e mais de {vendas_br(o.get('vendas'))} vendidos."}


def escrever_roteiro(itens: list[dict], tema: dict) -> dict:
    dados = [
        {"posicao": i + 1, "nome": o["nome"], "preco": preco_br(o["preco"]), "desconto_pct": round(float(o.get("desc") or 0)),
         "nota": round(float(o.get("nota") or 0), 1), "vendidos": vendas_br(o.get("vendas"))}
        for i, o in enumerate(itens)
    ]
    prompt = f"""Você escreve roteiros de YouTube Shorts para o canal de achadinhos "{CANAL_NOME}" ({config.IDIOMA}).
Tema da época: {tema['chamada']}.
Produtos (dados reais da loja, NÃO invente nada além disso):
{json.dumps(dados, ensure_ascii=False, indent=1)}

Regras:
- Tom animado e honesto, como um amigo que garimpou boas ofertas. Nada de exagero ou promessa falsa.
- Só use as informações acima: nome, preço, desconto, nota e quantidade vendida. Pode dizer para quem o produto serve
  com base no nome, mas NÃO invente especificações (potência, material, garantia etc.).
- Escreva preços por extenso para a narração (ex.: "59 reais e 90"), e desconto como "35 por cento".
- Varie o jeito de começar: não comece sempre igual.
- Duração total falada: 40 a 55 segundos.

Responda só com JSON:
{{
 "titulo": "título do Short, até 70 caracteres, chamativo e verdadeiro, pode ter 1 emoji",
 "gancho": "1 frase curta de abertura (até 12 palavras)",
 "itens": [{{"nome_curto": "nome do produto em até 4 palavras", "fala": "2 ou 3 frases sobre este produto"}}],
 "fechamento": "1 ou 2 frases: os links estão na descrição e tem mais ofertas no site e no Telegram",
 "hashtags": ["#achadinhos", "#shopee", "..."]
}}
Os itens devem vir na mesma ordem e na mesma quantidade ({len(itens)}) dos produtos."""
    try:
        pedir = roteiro._pedir_ao_groq if config.GROQ_API_KEY else roteiro._pedir_ao_gemini
        r = pedir(prompt)
        if len(r.get("itens", [])) == len(itens) and r.get("titulo"):
            # trava: cada fala tem que citar o próprio produto (palavra do nome do anúncio);
            # se a IA trocar ou inventar, aquele trecho é refeito com os dados reais do anúncio
            for o, it in zip(itens, r["itens"]):
                if not _fala_do_produto(it.get("fala", "") + " " + it.get("nome_curto", ""), o["nome"]):
                    print(f"   ⚠️ fala não bate com o produto, usando texto seguro: {o['nome'][:40]}")
                    it.update(_item_seguro(o))
            return r
        print("   ⚠️ roteiro da IA veio incompleto, usando o modelo pronto")
    except Exception as erro:
        print(f"   ⚠️ IA do roteiro falhou ({erro}), usando o modelo pronto")
    return {
        "titulo": f"{len(itens)} {tema['chamada']} com desconto 🔥",
        "gancho": random.choice(["Olha só o que eu achei com desconto hoje!", "Separei os melhores achados do dia pra você!",
                                 "Achadinhos com desconto de verdade, olha isso!"]),
        "itens": [{"nome_curto": " ".join(o["nome"].split()[:4]),
                   "fala": f"{' '.join(o['nome'].split()[:8])}. Está saindo por {preco_br(o['preco'])}, "
                           f"com nota {str(round(float(o.get('nota') or 0), 1)).replace('.', ',')} e mais de {vendas_br(o.get('vendas'))} vendidos."}
                  for o in itens],
        "fechamento": "Os links estão na descrição. E tem muito mais oferta no site e no nosso canal do Telegram!",
        "hashtags": ["#achadinhos", "#shopee", "#ofertas", "#promoção"],
    }


# ───────────────────────── cartões (imagens) ─────────────────────────
def _fonte(tamanho: int) -> ImageFont.FreeTypeFont:
    for nome in ("Poppins-Bold.ttf", "Poppins-SemiBold.ttf"):
        arq = config.PASTA_FONTES / nome
        if arq.exists():
            return ImageFont.truetype(str(arq), tamanho)
    for arq in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",):
        if Path(arq).exists():
            return ImageFont.truetype(arq, tamanho)
    return ImageFont.load_default()


def _cor(hexa: str) -> tuple:
    hexa = hexa.lstrip("#")
    return tuple(int(hexa[i:i + 2], 16) for i in (0, 2, 4))


def _fundo(tema: dict) -> Image.Image:
    c1, c2 = _cor(tema["cor"]), _cor(tema["cor2"])
    fundo = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(fundo)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3)))
    return fundo


def _quebrar(d: ImageDraw.ImageDraw, texto: str, fonte, largura: int, max_linhas: int) -> list[str]:
    palavras, linhas, atual = texto.split(), [], ""
    for p in palavras:
        teste = (atual + " " + p).strip()
        if d.textlength(teste, font=fonte) <= largura:
            atual = teste
        else:
            if atual:
                linhas.append(atual)
            atual = p
    if atual:
        linhas.append(atual)
    if len(linhas) > max_linhas:
        linhas = linhas[:max_linhas]
        linhas[-1] = linhas[-1].rstrip(".,") + "…"
    return linhas


def _sem_emoji(t: str) -> str:
    """A fonte do vídeo não tem emojis: tira para não aparecer quadradinho."""
    return re.sub(r"[^\w\s.,:;!?%$&@#()'\"/+\-–—…ºªçÇãõáéíóúâêôàüÃÕÁÉÍÓÚÂÊÔÀÜ]", "", str(t)).strip()


def _centro(d, y, texto, fonte, cor=(255, 255, 255), sombra=True):
    texto = _sem_emoji(texto)
    larg = d.textlength(texto, font=fonte)
    x = (W - larg) / 2
    if sombra:
        d.text((x + 4, y + 5), texto, font=fonte, fill=(0, 0, 0))
    d.text((x, y), texto, font=fonte, fill=cor)


def _baixar_foto(url: str) -> Image.Image | None:
    """Baixa a foto do próprio anúncio. Se falhar ou vier pequena/estranha, o produto fica FORA do vídeo."""
    for tentativa in range(3):
        try:
            r = requests.get(url, timeout=40, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            foto = Image.open(io.BytesIO(r.content)).convert("RGB")
            if min(foto.size) < 250:
                print(f"   ⚠️ foto pequena demais ({foto.size}), produto descartado")
                return None
            return foto
        except Exception as erro:
            print(f"   ⚠️ foto do produto não baixou ({erro})")
    return None


def cartao_produto(o: dict, pos: int, nome_curto: str, tema: dict, destino: Path, foto: Image.Image):
    img = _fundo(tema)
    d = ImageDraw.Draw(img)
    # selo da posição
    d.rounded_rectangle([60, 190, 250, 300], radius=55, fill=(255, 210, 63))
    _f = _fonte(70)
    d.text((155 - d.textlength(f"#{pos}", font=_f) / 2, 200), f"#{pos}", font=_f, fill=(29, 18, 16))
    # nome
    fn = _fonte(64)
    y = 330
    for linha in _quebrar(d, _sem_emoji(nome_curto).upper(), fn, W - 120, 2):
        _centro(d, y, linha, fn)
        y += 78
    # foto do produto (a do próprio anúncio na Shopee) num cartão branco
    caixa = (90, 520, W - 90, 520 + 760)
    sombra = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sombra).rounded_rectangle([caixa[0] + 10, caixa[1] + 18, caixa[2] + 10, caixa[3] + 18], radius=48, fill=(0, 0, 0, 110))
    img.paste(sombra.filter(ImageFilter.GaussianBlur(14)), (0, 0), sombra.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(caixa, radius=48, fill=(255, 255, 255))
    if foto:
        bw, bh = caixa[2] - caixa[0] - 60, caixa[3] - caixa[1] - 60
        foto.thumbnail((bw, bh), Image.LANCZOS)
        img.paste(foto, (caixa[0] + 30 + (bw - foto.width) // 2, caixa[1] + 30 + (bh - foto.height) // 2))
    # preço e desconto
    fp = _fonte(110)
    preco = preco_br(o["preco"])
    desc = round(float(o.get("desc") or 0))
    y = 1320
    larg = d.textlength(preco, font=fp)
    etiqueta = f"-{desc}%" if desc > 0 else ""
    fe = _fonte(60)
    larg_e = d.textlength(etiqueta, font=fe) + 50 if etiqueta else 0
    x = (W - larg - larg_e - (24 if etiqueta else 0)) / 2
    d.text((x + 5, y + 6), preco, font=fp, fill=(0, 0, 0))
    d.text((x, y), preco, font=fp, fill=(255, 255, 255))
    if etiqueta:
        ex = x + larg + 24
        d.rounded_rectangle([ex, y + 22, ex + larg_e, y + 112], radius=18, fill=(255, 210, 63))
        d.text((ex + 25, y + 30), etiqueta, font=fe, fill=(29, 18, 16))
    fm = _fonte(48)
    nota = str(round(float(o.get("nota") or 0), 1)).replace(".", ",")
    _centro(d, 1465, f"Nota {nota}   |   {vendas_br(o.get('vendas'))} vendidos", fm, cor=(255, 240, 200))
    img.save(destino, quality=92)


def cartao_texto(titulo: str, sub: str, tema: dict, destino: Path, rodape: str = ""):
    img = _fundo(tema)
    d = ImageDraw.Draw(img)
    if tema.get("nome"):
        fs = _fonte(54)
        selo = f"ESPECIAL {tema['nome'].upper()}"
        lw = d.textlength(selo, font=fs) + 80
        d.rounded_rectangle([(W - lw) / 2, 330, (W + lw) / 2, 430], radius=50, fill=(255, 210, 63))
        d.text(((W - lw) / 2 + 40, 345), selo, font=fs, fill=(29, 18, 16))
    ft = _fonte(96)
    linhas = _quebrar(d, _sem_emoji(titulo).upper(), ft, W - 120, 5)
    y = 560
    for linha in linhas:
        _centro(d, y, linha, ft)
        y += 112
    fs2 = _fonte(56)
    for linha in _quebrar(d, sub, fs2, W - 160, 3):
        _centro(d, y + 40, linha, fs2, cor=(255, 240, 200))
        y += 70
    if rodape:
        fr = _fonte(50)
        for i, linha in enumerate(rodape.split("\n")):
            _centro(d, 1480 + i * 70, linha, fr, cor=(255, 255, 255))
    img.save(destino, quality=92)


# ───────────────────────── vídeo ─────────────────────────
def _cena(imagem: Path, segundos: float, destino: Path):
    quadros = max(int(segundos * config.FPS), 1)
    video._ffmpeg(
        "-loop", "1", "-i", imagem, "-t", f"{segundos:.3f}",
        "-vf", f"scale=1296:2304,zoompan=z='min(1+0.0009*on,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
               f":d={quadros}:s={W}x{H}:fps={config.FPS},format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", config.FPS, destino,
    )


def montar(cartoes: list[Path], tempos: list[float], audio: Path, palavras: list[dict], pasta: Path) -> Path:
    video.usar_formato("curto")
    total = video.duracao(audio) + video.CAUDA
    lista = pasta / "cenas.txt"
    with open(lista, "w") as f:
        for i, img in enumerate(cartoes):
            fim = tempos[i + 1] if i + 1 < len(tempos) else total
            cena = pasta / f"cena_{i}.mp4"
            _cena(img, max(fim - tempos[i], 0.5), cena)
            f.write(f"file '{cena.name}'\n")
    legendas = pasta / "legendas.ass"
    video.criar_legendas(palavras, legendas)
    # no achado, a legenda fica embaixo (a foto e o preço ocupam o meio da tela)
    txt = legendas.read_text(encoding="utf-8")
    txt = re.sub(r"^(Style: Padrao,(?:[^,]*,){20})\d+", lambda m: m.group(1) + "230", txt, flags=re.M)
    legendas.write_text(txt, encoding="utf-8")
    trilha = None
    try:
        trilha = video._trilha_curiosidade(pasta / "trilha.mp3", total + 2)
    except Exception as erro:
        print(f"   (sem trilha: {erro})")
    entradas = ["-f", "concat", "-safe", "0", "-i", lista, "-i", audio]
    if trilha:
        entradas += ["-stream_loop", "-1", "-i", trilha]
        filtro_audio = (f"[1:a]apad=pad_dur={video.CAUDA}[voz];[2:a]volume=0.16,afade=t=out:st={total - 1.5:.2f}:d=1.5[mus];"
                        "[voz][mus]amix=inputs=2:duration=first:normalize=0[a0]")
    else:
        filtro_audio = f"[1:a]apad=pad_dur={video.CAUDA}[a0]"
    ganho = video._ganho_para(audio, alvo=-14.0)
    filtro_audio += (f";[a0]volume={ganho:.1f}dB,alimiter=limit=0.89:attack=5:release=80:level=false,"
                     "aformat=sample_rates=48000:channel_layouts=stereo[a]")
    leg = str(legendas).replace("\\", "/").replace(":", "\\:")
    fontes = str(config.PASTA_FONTES).replace("\\", "/").replace(":", "\\:")
    final = pasta / "achados_final.mp4"
    video._ffmpeg(
        *entradas, "-filter_complex", f"[0:v]ass='{leg}':fontsdir='{fontes}'[v];{filtro_audio}",
        "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", final,
    )
    return final


# ───────────────────────── descrição e publicação ─────────────────────────
def descricao(rot: dict, itens: list[dict], tema: dict) -> str:
    linhas = [rot["titulo"], "", f"Os {len(itens)} {tema['chamada']}, escolhidos pela nota, pelas vendas e pelo desconto:", ""]
    for i, (o, it) in enumerate(zip(itens, rot["itens"]), 1):
        nota = str(round(float(o.get("nota") or 0), 1)).replace(".", ",")
        desc = round(float(o.get("desc") or 0))
        linhas += [
            f"{i}) {o['nome']}",
            f"💰 {preco_br(o['preco'])}" + (f" (-{desc}%)" if desc > 0 else "") + f" | ⭐ {nota} | {vendas_br(o.get('vendas'))} vendidos",
            f"👉 {o['link']}",
            "",
        ]
    linhas += [
        f"🌐 Todas as ofertas do dia: http://{SITE}",
        f"📲 Receba as promoções no Telegram: {TELEGRAM}",
        "",
        "Preços e estoque podem mudar a qualquer momento. Os links acima são de afiliado: comprando por eles, "
        "o canal pode receber uma comissão da loja, sem custo extra para você.",
        "",
        " ".join(dict.fromkeys([h if h.startswith("#") else "#" + h for h in rot.get("hashtags", [])] + ["#achadinhos", "#shorts"])),
    ]
    return "\n".join(linhas)[:4900]


def publicar(arquivo: Path, rot: dict, texto: str) -> str:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    cred = Credentials(token=None, refresh_token=carregar_token(), token_uri="https://oauth2.googleapis.com/token",
                       client_id=config.YT_CLIENT_ID, client_secret=config.YT_CLIENT_SECRET,
                       scopes=["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"])
    cred.refresh(Request())
    yt = build("youtube", "v3", credentials=cred, cache_discovery=False)
    tags = [h.lstrip("#") for h in rot.get("hashtags", [])] + ["achadinhos", "ofertas", "shopee", "promoção"]
    corpo = {
        "snippet": {"title": rot["titulo"][:100], "description": texto, "tags": list(dict.fromkeys(tags))[:15],
                    "categoryId": "26", "defaultLanguage": "pt-BR", "defaultAudioLanguage": "pt-BR"},
        "status": {"privacyStatus": config.YT_PRIVACIDADE, "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True},
        "paidProductPlacementDetails": {"hasPaidProductPlacement": True},
    }
    partes = "snippet,status,paidProductPlacementDetails"

    def enviar(c, p):
        media = MediaFileUpload(str(arquivo), mimetype="video/mp4", chunksize=16 * 1024 * 1024, resumable=True)
        pedido = yt.videos().insert(part=p, body=c, media_body=media)
        resp = None
        while resp is None:
            _, resp = pedido.next_chunk()
        return resp

    try:
        resp = enviar(corpo, partes)
    except HttpError as e:
        print(f"   (YouTube recusou um campo extra, enviando sem ele: {str(e)[:160]})")
        corpo.pop("paidProductPlacementDetails", None)
        corpo["status"].pop("containsSyntheticMedia", None)
        resp = enviar(corpo, "snippet,status")
    url = f"https://youtube.com/shorts/{resp['id']}"
    priv = resp.get("status", {}).get("privacyStatus")
    print(f"::notice title=NEXVENDAS::{url} ({priv})")
    if priv == "private" and config.YT_PRIVACIDADE != "private":
        print("::warning title=NEXVENDAS::O YouTube deixou o vídeo PRIVADO (projeto da API ainda sem auditoria). "
              "Mude para público no YouTube Studio.")
    return url


# ───────────────────────── principal ─────────────────────────
def main():
    publicar_agora = "--sem-publicar" not in sys.argv
    hoje = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).date()
    tema = tema_do_dia(hoje)
    print(f"🛍️ NEXVENDAS — {tema['chamada']} ({hoje:%d/%m/%Y})")

    itens, fotos = [], {}
    for o in escolher(buscar_ofertas()):
        foto = _baixar_foto(o["img"])
        if foto is None:
            print(f"   ⛔ sem foto confiável, fica de fora: {o['nome'][:50]}")
            continue
        itens.append(o)
        fotos[str(o["id"])] = foto
        if len(itens) == 3:
            break
    if len(itens) < 2:
        print("::notice title=NEXVENDAS::Ainda não há ofertas novas suficientes (mínimo 2). Tento na próxima.")
        return
    print("   Produtos: " + " | ".join(o["nome"][:40] for o in itens))

    rot = escrever_roteiro(itens, tema)
    rot["itens"] = rot["itens"][:len(itens)]
    pasta = config.PASTA_SAIDA / f"achados_{dt.datetime.now():%Y%m%d_%H%M%S}"
    pasta.mkdir(parents=True, exist_ok=True)

    print("🎙️ Narração...")
    partes = [rot["gancho"]] + [it["fala"] for it in rot["itens"]] + [rot["fechamento"]]
    partes = [roteiro.limpar_narracao(p) for p in partes]
    audio = pasta / "voz.mp3"
    palavras, inicios = voz.gerar_partes(partes, audio, pausa=0.35)

    print("🖼️ Cartões...")
    cartoes = [pasta / "c0.jpg"]
    cartao_texto(rot["titulo"], f"{len(itens)} {tema['chamada']} com desconto", tema, cartoes[0])
    for i, (o, it) in enumerate(zip(itens, rot["itens"]), 1):
        c = pasta / f"c{i}.jpg"
        cartao_produto(o, i, it.get("nome_curto") or o["nome"], tema, c, fotos[str(o["id"])])
        cartoes.append(c)
    fim = pasta / "cfim.jpg"
    cartao_texto("Links na descrição", "Mais ofertas todo dia", tema, fim, rodape=f"{SITE}\nTelegram: @vendasarima")
    cartoes.append(fim)

    print("🎬 Montando o vídeo...")
    final = montar(cartoes, inicios, audio, palavras, pasta)
    texto = descricao(rot, itens, tema)
    (pasta / "descricao.txt").write_text(texto, encoding="utf-8")
    print(f"✅ Vídeo pronto: {final}")

    url = ""
    if publicar_agora:
        url = publicar(final, rot, texto)
        marcar_usados(itens)
        hist = _ler_json(HISTORICO, [])
        hist.append({"data": f"{dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))):%Y-%m-%d %H:%M}", "titulo": rot["titulo"],
                     "url": url, "produtos": [o["nome"] for o in itens]})
        HISTORICO.write_text(json.dumps(hist[-200:], ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
