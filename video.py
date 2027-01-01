"""Monta o vídeo: clipes do Pexels + narração + legendas animadas.

Dois formatos:
  curto → vertical 1080x1920 (TikTok / Shorts), legenda grande no meio
  longo → horizontal 1920x1080 (YouTube), legenda embaixo e título de cada parte
"""
import json
import random
import subprocess
import time
from pathlib import Path

import requests

import config

FPS = config.FPS
CAUDA = 0.6  # segundos de respiro depois da última palavra

PERFIS = {
    "curto": dict(w=1080, h=1920, orientacao="portrait", fonte=96, contorno=7, margem=620,
                  palavras_por_vez=3, seg_cena=None),
    "longo": dict(w=1920, h=1080, orientacao="landscape", fonte=64, contorno=5, margem=70,
                  palavras_por_vez=5, seg_cena=7.0),
}
P = PERFIS["curto"]
W, H = P["w"], P["h"]


def usar_formato(formato: str):
    global P, W, H
    P = PERFIS[formato]
    W, H = P["w"], P["h"]


# ───────────────────────── utilidades ─────────────────────────
def _ffmpeg(*args):
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *map(str, args)]
    try:
        resultado = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        raise RuntimeError("FFmpeg travou (mais de 15 min)")
    if resultado.returncode != 0:
        raise RuntimeError(f"FFmpeg falhou:\n{resultado.stderr[-1500:]}")


def _ganho_para(audio: Path, alvo: float = -14.0) -> float:
    """Mede o volume da narração (LUFS) e devolve quantos dB somar para chegar no alvo."""
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(audio), "-af",
                            "loudnorm=print_format=json", "-f", "null", "-"], capture_output=True, text=True)
        medido = float(json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])["input_i"])
        return max(-10.0, min(20.0, alvo - medido))
    except Exception as erro:
        print(f"   (não consegui medir o volume: {erro}; usando +6 dB)")
        return 6.0


def duracao(arquivo: Path) -> float:
    saida = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(arquivo)],
        capture_output=True, text=True, check=True,
    ).stdout
    return float(json.loads(saida)["format"]["duration"])


# ───────────────────────── clipes do Pexels ─────────────────────────
def _buscar_pexels(termo: str, ja_usados: set, exigir_relevancia: bool = False, todas: bool = False) -> str | None:
    r = requests.get(
        "https://api.pexels.com/videos/search",
        headers={"Authorization": config.PEXELS_API_KEY},
        params={"query": termo, "orientation": P["orientacao"], "per_page": 15, "size": "medium"},
        timeout=30,
    )
    r.raise_for_status()
    videos = [v for v in r.json().get("videos", []) if v["id"] not in ja_usados and v["duration"] >= 4
              and not foto_ja_usada("pexels", v["id"])]  # nunca repete um vídeo que já saiu no canal
    if not videos:
        return None
    # escolhe pelo que o vídeo REALMENTE mostra (a descrição vem no endereço do Pexels),
    # e evita cenas genéricas de escritório/negócios que não combinam com o assunto
    vazias = {"photo", "video", "image", "footage", "view", "scene", "shot", "close", "the", "and", "with",
              "blurred", "dark", "bright", "old", "night", "cinematic", "people", "man", "woman"}
    palavras_termo = {w for w in termo.lower().replace("-", " ").split() if len(w) > 2} - vazias
    genericas = {"office", "business", "meeting", "handshake", "laptop", "stock", "trading", "kitchen",
                 "corporate", "businessman", "businesswoman", "coworkers", "presentation", "typing"}

    def nota(v):
        slug = set(v.get("url", "").lower().rstrip("/").split("/")[-1].replace("-", " ").split())
        pontos = 3 * len(palavras_termo & slug)
        if (slug & genericas) and not (palavras_termo & genericas):
            pontos -= 5
        return pontos

    ordenados = sorted(enumerate(videos), key=lambda iv: (-nota(iv[1]), iv[0]))
    melhores = [v for _, v in ordenados[:2]]
    # o vídeo precisa mostrar pelo menos metade das palavras importantes da cena (ex.: 'military truck'
    # precisa de 'military' E 'truck'; 'radio telescope' precisa de 'telescope' e 'radio')
    minimo = 3 * (len(palavras_termo) if todas else max(1, -(-len(palavras_termo) // 2)))
    if todas and not palavras_termo:
        return None  # só palavras vagas ("people man"): qualquer vídeo serviria
    if exigir_relevancia and palavras_termo and nota(melhores[0]) < minimo:
        return None  # nenhum vídeo mostra de fato o que a cena pede
    escolhido = random.choice(melhores) if nota(melhores[0]) == nota(melhores[-1]) else melhores[0]
    ja_usados.add(escolhido["id"])
    reservar_foto("pexels", escolhido["id"])
    deitado = P["orientacao"] == "landscape"
    arquivos = [f for f in escolhido["video_files"] if f.get("height") and f.get("width")
                and ((f["width"] >= f["height"]) == deitado)]
    arquivos = arquivos or escolhido["video_files"]
    # o mais próximo da resolução final (sem baixar 4K à toa)
    melhor = min(arquivos, key=lambda f: abs((f.get("height") or 0) - H))
    return melhor["link"]


IMAGINARIOS = (" alien", "ufo", "spaceship", "space ship", "spacecraft", "flying saucer", "extraterrestrial",
               "creature", "monster", "ghost", "humanoid", " et ", "mothership", "abduction", "cryptid",
               "haunted", "apparition", "spirit ", "shadow figure", "poltergeist", "demon", "possessed", "phantom")
# OVNI/UAP: em vez de uma lista fixa (que fazia todo vídeo de OVNI repetir as mesmas fotos), o programa
# PROCURA no Wikimedia Commons fotos/vídeos reais de OVNI — primeiro do próprio caso narrado, depois de
# outros casos — e só usa o que nunca apareceu em nenhum vídeo do canal (fotos_usadas.json).
# Se não achar o suficiente, NÃO completa com imagem genérica: o Short troca de tema (main.py).
OVNI_NO_NOME = ("ufo", "ufos", "uap", "uaps", "ovni", "ovnis", "flying saucer", "disco voador", "unidentified flying", "unidentified aerial",
                "unidentified anomalous", "objeto voador")
# arquivos com "UFO" no nome que NÃO são OVNI de verdade (museu, festa, prédio apelidado de UFO, desenho...)
OVNI_NAO_E = ("museum", "museu", "festival", "bridge", "restaurant", "toy", "costume", "parade", "statue",
              "sculpture", "mural", "building", "hotel", "store", "shop", "sign", "poster", "cartoon", "drawing",
              "illustration", "ilustracao", "artwork", "painting", "comic", "replica", "model", "landing pad",
              "parody", "fake", "logo", "cosplay", "graffiti", "tower", "house", "catcher", "conference", "book",
              "cover", "magazine", "stamp", "sticker", "t-shirt", "game", "lamp", "car", "nebula", "galaxy")
OVNI_BUSCAS_GERAIS = ("UAP official footage", "Unresolved UAP Report", "UAP video", "UFO photograph",
                      "UFO sighting photo", "unidentified flying object photograph", "flying saucer photograph",
                      "OVNI fotografia")
OVNI_TEMA = (" ovni", "ufo", " uap", "disco voador", "extraterr", " alien", " nave ", "luzes misteriosas")
MIN_IMAGENS_CURTO = int(__import__("os").environ.get("MIN_IMAGENS", "6"))  # menos que isso: troca de tema


class PoucasImagens(RuntimeError):
    """Short com menos imagens diferentes que o mínimo (main.py troca de tema e tenta de novo)."""
    def __init__(self, quantas: int):
        super().__init__(f"Só {quantas} imagens diferentes (mínimo {MIN_IMAGENS_CURTO}).")
        self.quantas = quantas


def _imagens_diferentes(clipes: dict) -> int:
    """Conta imagens/vídeos realmente diferentes (o mesmo arquivo baixado duas vezes conta uma vez só)."""
    import hashlib
    vistos = set()
    for c in clipes.values():
        if c and Path(c).exists():
            with open(c, "rb") as f:
                vistos.add((Path(c).stat().st_size, hashlib.md5(f.read(1 << 20)).hexdigest()))
    return len(vistos)
CREDITOS: list[str] = []  # créditos das fotos da Wikimedia usadas no vídeo (vão para a descrição)
UA = {"User-Agent": "AutoVideoBot/1.0 (https://github.com/leoventurelli-cell/autovideo)"}


def _normalizar_foto(arquivo: Path):
    """Regrava qualquer imagem (PNG, GIF, TIFF, WebP...) como JPEG RGB de tamanho razoável,
    para o FFmpeg abrir sem surpresa."""
    from PIL import Image
    with Image.open(arquivo) as im:
        im.seek(0)
        if im.mode in ("RGBA", "LA", "P") or "transparency" in im.info:
            # fundo transparente (desenhos, logos, moléculas) vira BRANCO; antes virava tela preta
            im = im.convert("RGBA")
            fundo = Image.new("RGBA", im.size, (255, 255, 255, 255))
            fundo.alpha_composite(im)
            im = fundo
        im = im.convert("RGB")
        im.thumbnail((2400, 2400))
        im.save(arquivo, "JPEG", quality=92)


# apelidos que na Wikipédia são outra coisa (ex.: "Lula" em português é o molusco)
APELIDOS = {"lula": "Luiz Inácio Lula da Silva", "bolsonaro": "Jair Bolsonaro", "jair bolsonaro": "Jair Bolsonaro",
            "moraes": "Alexandre de Moraes", "xandão": "Alexandre de Moraes", "dilma": "Dilma Rousseff",
            "colares": "Colares (Pará)", "ilha de colares": "Colares (Pará)", "pentágono": "The Pentagon", "pentagono": "The Pentagon", "fhc": "Fernando Henrique Cardoso", "temer": "Michel Temer", "alckmin": "Geraldo Alckmin",
            "flávio": "Flávio Bolsonaro", "eduardo bolsonaro": "Eduardo Bolsonaro", "tarcísio": "Tarcísio de Freitas",
            "trump": "Donald Trump", "milei": "Javier Milei", "pelé": "Pelé", "neymar": "Neymar", "stf": "Supremo Tribunal Federal",
            "pf": "Polícia Federal (Brasil)", "tse": "Tribunal Superior Eleitoral"}
# página de desambiguação (o nome serve pra várias coisas): não usa
NAO_E_ISSO = ("desambigua", "disambiguation", "página de")
# bicho/planta: só é engano quando o pedido era uma PESSOA (ex.: "Lula" virando o molusco). Para animais
# de verdade (peixe-leão, tubarão...) a foto da espécie é exatamente o que queremos.
E_BICHO = ("espécie", "género", "gênero", "ordem de", "molusco", "cefalópode", "família de", "species", "genus",
           "order of")


# logo, brasão, bandeira, mapa, brinquedo, desenho: ficam horríveis no vídeo e não mostram o assunto
# (ex.: 'Força Aérea Brasileira' virava o brasão, 'Pentágono' virava a figura geométrica)
RUINS = ("logo", "seal", "emblem", "coat of arms", "brasão", "brasao", "bandeira", "flag", "selo", "insignia",
         "símbolo", "simbolo", "icon", "wordmark", "diagram", "locator", "location map", "mapa", "map of",
         "municip", "escudo", "roundel", "badge", "brinquedo", "toy", "stamp", "cartoon")
PEDE_SIMBOLO = ("bandeira", "flag", "brasão", "brasao", "logo", "mapa", "map", "selo", "seal", "escudo", "emblem")
VIDEO_MIME = ("video/webm", "video/ogg", "video/mp4")
FOTO_MIME = ("image/jpeg", "image/png", "image/webp", "image/tiff")
_VAZIAS_BUSCA = {"video", "foto", "photo", "image", "imagem", "footage", "picture", "the", "and", "dos", "das", "com"}


def _arquivo_ruim(arquivo: str, pedido: str) -> bool:
    if any(p in pedido.lower() for p in PEDE_SIMBOLO):
        return False  # o trecho fala da bandeira/mapa: aí pode
    a = arquivo.lower().replace("_", " ")
    return a.endswith((".svg", ".svg.png", ".gif", ".pdf", ".djvu")) or any(p in a for p in RUINS)


def _sem_acento(t: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", str(t).lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _tem_palavra(texto: str, palavras) -> bool:
    """Alguma das palavras/expressões aparece como palavra inteira no texto (sem acento, minúsculo)."""
    import re as _re
    t = " " + _re.sub(r"[^a-z0-9]+", " ", _sem_acento(texto)) + " "
    return any(f" {_sem_acento(p).strip()} " in t for p in palavras)


_LISTAS: dict[str, list] = {}  # o que o Wikimedia já respondeu nesta execução (não pergunta duas vezes)
_II = {"prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1920,
       "action": "query", "format": "json", "formatversion": 2}


def _pesquisar_commons(busca: str) -> list[dict]:
    """Pesquisa do Commons. Às vezes ela responde "ocupado": espera um pouco e tenta mais uma vez."""
    if busca not in _LISTAS:
        for espera in (0, 6):
            time.sleep(espera)
            r = _get_commons("https://commons.wikimedia.org/w/api.php", params={
                **_II, "generator": "search", "gsrnamespace": 6, "gsrlimit": 40, "gsrsearch": busca}).json()
            if "error" not in r:
                break
        else:
            print(f"   ⏳ pesquisa do Commons ocupada para '{busca}'")
            return []  # não guarda: daqui a pouco pode responder
        _LISTAS[busca] = sorted(r.get("query", {}).get("pages", []), key=lambda p: p.get("index", 99))
    return _LISTAS[busca]


def _paginas_do_assunto(nome: str) -> list[dict]:
    """Fotos do assunto SEM usar a pesquisa, das melhores para as piores: a foto principal do artigo da Wikipédia,
    as outras imagens do artigo e, por fim, a categoria do assunto no Commons."""
    chave = "categoria:" + nome
    if chave in _LISTAS:
        return _LISTAS[chave]
    achadas, vistos, principais = [], set(), set()

    def juntar(site, **extra):
        try:
            time.sleep(0.3)
            r = _get_commons(f"https://{site}/w/api.php", params={**_II, **extra}).json()
        except Exception as erro:
            print(f"   {site} sem resposta para '{nome}' ({erro})")
            return
        for p in r.get("query", {}).get("pages", []):
            ii = (p.get("imageinfo") or [{}])[0]
            titulo = p.get("title", ":").split(":", 1)[1]
            if titulo not in vistos and "/wikipedia/commons/" in ii.get("url", ""):  # só licença livre
                vistos.add(titulo)
                achadas.append({**p, "title": "File:" + titulo, "principal": titulo.replace(" ", "_") in principais})

    for lingua in ("en", "pt"):
        try:
            r = _get_commons(f"https://{lingua}.wikipedia.org/w/api.php", params={
                "action": "query", "titles": nome, "prop": "pageimages", "piprop": "name", "redirects": 1,
                "format": "json", "formatversion": 2}).json()
            foto = (r.get("query", {}).get("pages") or [{}])[0].get("pageimage")
            if foto:
                principais.add(foto.replace(" ", "_"))
        except Exception:
            pass
        juntar(f"{lingua}.wikipedia.org", generator="images", titles=nome, gimlimit=50, redirects=1)
    juntar("commons.wikimedia.org", generator="categorymembers", gcmtype="file", gcmlimit=100, gcmtitle=f"Category:{nome}")
    _LISTAS[chave] = sorted(achadas, key=lambda p: not p["principal"])
    return _LISTAS[chave]


def _midia_commons(busca: str, pasta: Path, i: int, exigir: list | None = None,
                   excluir: tuple = (), contar: bool = False, de_categoria: bool = False) -> Path | None:
    """Procura no Wikimedia Commons a FOTO ou o VÍDEO real do que a narração cita (ex.: o vídeo 'Gimbal'
    da Marinha americana, o prédio do Pentágono). O nome do arquivo precisa ter as palavras da busca.
    exigir: lista de grupos de palavras; o nome do arquivo precisa ter ao menos uma de CADA grupo
    (substitui a regra das palavras da busca). Nunca devolve um arquivo já usado em outro vídeo."""
    import html
    import re as _re
    palavras = [p for p in _re.findall(r"\w{3,}", _sem_acento(busca)) if p not in _VAZIAS_BUSCA]
    if len(palavras) < 2 and not exigir:
        return None  # uma palavra só é vaga demais (ex.: 'Colares' trazia a cidade de Portugal)
    minimo = len(palavras) if len(palavras) <= 2 else -(-len(palavras) // 2)
    if de_categoria:
        paginas, exigir = _paginas_do_assunto(busca), exigir or [[busca]]
    else:
        try:
            paginas = _pesquisar_commons(busca)
        except Exception as erro:
            print(f"   Commons sem mídia para '{busca}' ({erro})")
            return None
    quantas = 0
    for p in paginas:
        ii = (p.get("imageinfo") or [{}])[0]
        titulo = p.get("title", "")[5:]
        mime = ii.get("mime", "")
        if mime not in VIDEO_MIME + FOTO_MIME or _arquivo_ruim(titulo, busca):
            continue
        if foto_ja_usada("commons", titulo) or titulo in _NAO_ABREM:
            continue  # já apareceu em algum vídeo do canal (nunca repete) ou já falhou antes
        if exigir:
            if not (p.get("principal") or all(_tem_palavra(titulo, grupo) for grupo in exigir)):
                continue
            if _tem_palavra(titulo, excluir):
                continue
        elif sum(w in _sem_acento(titulo) for w in palavras) < minimo:
            continue  # resultado que não é do assunto
        video = mime in VIDEO_MIME
        if video and ii.get("size", 0) > 80_000_000:
            continue
        if not video and min(ii.get("width", 0), ii.get("height", 0)) < 400:
            continue
        if (exigir and excluir is ITEM_NAO_E) and mime not in VIDEO_MIME + ("image/jpeg", "image/webp"):
            continue  # no Commons, PNG quase sempre é mapa, gráfico ou desenho; foto é JPEG
        if exigir and ii.get("height") and not 0.45 < ii.get("width", 0) / ii["height"] < 2.2:
            continue  # panorâmica: no Short vira uma tirinha no meio da tela
        if contar:
            quantas += 1
            continue
        url = ii["url"] if video else (ii.get("thumburl") or ii["url"])
        # o endereço às vezes vem com "?utm_source=..." no fim: a extensão é a do arquivo, sem isso
        extensao = Path(ii["url"].split("?")[0]).suffix.lower() or ".webm"
        destino = pasta / (f"clipe_{i}_commons{extensao}" if video else f"clipe_{i}.jpg")
        try:
            with _get_commons(url, stream=True, timeout=180) as d:
                d.raise_for_status()
                with open(destino, "wb") as f:
                    for bloco in d.iter_content(1 << 20):
                        f.write(bloco)
            if video:  # testa de verdade: monta 1 segundo de cena; vídeo que não abre é descartado
                teste = pasta / f"teste_{i}.mp4"
                _cena_de_video_inteiro(destino, 1.0, teste)
                teste.unlink(missing_ok=True)
            else:
                _normalizar_foto(destino)
        except Exception as erro:
            print(f"   ⚠️  '{titulo}' não abriu, procurando outro ({str(erro)[-100:]})")
            _NAO_ABREM.add(titulo)
            destino.unlink(missing_ok=True)
            continue
        meta = ii.get("extmetadata", {})
        autor = _re.sub("<[^>]+>", "", html.unescape(meta.get("Artist", {}).get("value", ""))).strip()
        licenca = meta.get("LicenseShortName", {}).get("value", "")
        CREDITOS.append(f"{titulo}: {autor or 'Wikimedia Commons'} ({licenca}, Wikimedia Commons)")
        reservar_foto("commons", titulo)
        print(f"   {'🎞️  vídeo' if video else '🖼️  foto'} real do Commons para '{busca}': {titulo}")
        return destino
    return quantas if contar else None


# fotos do assunto: o nome do arquivo precisa trazer o nome do animal/lugar/caso; desenho e placa não servem
ITEM_NAO_E = ("drawing", "illustration", "painting", "engraving", "sketch", "sign", "plaque", "skeleton", "statue",
              "sculpture", "model", "replica", "poster", "book", "cover", "plate", "chart", "graph", "desenho", "gravura",
              "map", "karte", "carte", "mri", "ct", "3d", "anatomy", "morphology", "morphologie", "phylogenetic", "rrna",
              "reconstruction", "reconstrution", "distribution", "range", "embryo", "embryology", "skull", "fossil",
              "hokusai", "vedute", "print", "woodcut", "lithograph", "watercolor", "watercolour", "etching",
              "souvenir", "restaurant", "station", "airport", "railway", "logo", "juggling", "selfie", "menu", "ticket", "postcard", "stamp",
              "coin", "banknote", "toy", "cartoon", "mascot", "costume", "tattoo", "screenshot", "football", "fc",
              "ride", "cart", "food", "market", "drum", "drums", "people", "children", "tourist", "tourists", "tourism",
              "tourisme", "festival", "surrounding", "surroundings", "near", "road", "street", "bus", "car", "mosque",
              "school", "village", "farm", "panorama", "panoramic", "flag", "entrance", "parking", "shop", "collage", "montage",
              "dish", "meat", "market", "skeletons", "taxidermy", "stuffed", "specimen", "jar", "microscope", "x-ray")


def fotos_livres(nomes: list[str]) -> int:
    """Quantas fotos/vídeos reais, livres e ainda não usados existem do assunto."""
    def contar(**kw):
        return max((_midia_commons(n, Path("."), 0, exigir=[nomes], excluir=ITEM_NAO_E, contar=True, **kw) or 0
                    for n in nomes), default=0)
    quantas = contar(de_categoria=True)
    return quantas if quantas >= 8 else max(quantas, contar())


def _foto_do_item(nomes: list[str], pasta: Path, i: int) -> Path | None:
    for de_categoria in (True, False):
        for n in nomes:
            achado = _midia_commons(n, pasta, i, exigir=[nomes], excluir=ITEM_NAO_E, de_categoria=de_categoria)
            if achado:
                return achado
    return None


_NAO_ABREM: set[str] = set()  # arquivos do Commons que já falharam (não baixa de novo)


def _get_commons(url: str, **kw):
    """Pede ao Wikimedia com calma: se ele disser 'muitos pedidos' (429), espera e tenta de novo."""
    kw.setdefault("timeout", 30)
    for espera in (0, 8, 20, 45):
        if espera:
            print(f"   ⏳ Wikimedia pediu calma; esperando {espera}s")
            time.sleep(espera)
        resp = requests.get(url, headers=UA, **kw)
        if getattr(resp, "status_code", 200) != 429:
            return resp
        resp.close()
    resp.raise_for_status()
    return resp


# ───────────────────────── fotos já usadas (nunca repetir) ─────────────────────────
# Toda foto/vídeo real usado (Wikimedia Commons, Wikipédia e banco de vídeo Pexels) fica anotado em
# fotos_usadas.json, que o GitHub salva depois de cada vídeo. Uma mídia anotada NUNCA volta a aparecer
# em nenhum vídeo do canal. (Imagens desenhadas por IA são sempre novas, por isso não entram.)
FOTOS_USADAS = Path(__file__).with_name("fotos_usadas.json")
_REGISTRO: set[str] | None = None        # o que já saiu em vídeos anteriores
_USADAS_NESTE_VIDEO: set[str] = set()    # o que o vídeo em montagem já pegou


def _chave_foto(origem: str, ident) -> str:
    """'commons:paul trent ufo mcminnville.jpg', 'pexels:12345' (sem 'File:', sem _ e sem acento)."""
    ident = str(ident).strip()
    if ident.lower().startswith(("file:", "arquivo:")):
        ident = ident.split(":", 1)[1]
    origem = "commons" if origem in ("wiki", "wikipedia") else origem
    return f"{origem}:{' '.join(_sem_acento(ident).replace('_', ' ').split())}"


def _registro() -> set[str]:
    global _REGISTRO
    if _REGISTRO is None:
        try:
            dados = json.loads(FOTOS_USADAS.read_text(encoding="utf-8"))
            _REGISTRO = set(dados.get("usadas", [])) if isinstance(dados, dict) else set()
        except Exception:
            _REGISTRO = set()
    return _REGISTRO


def foto_ja_usada(origem: str, ident) -> bool:
    chave = _chave_foto(origem, ident)
    return chave in _registro() or chave in _USADAS_NESTE_VIDEO


def reservar_foto(origem: str, ident):
    _USADAS_NESTE_VIDEO.add(_chave_foto(origem, ident))


def comecar_video():
    """Esquece o que uma tentativa anterior (que não virou vídeo) tinha pegado."""
    _USADAS_NESTE_VIDEO.clear()


def registrar_fotos_usadas():
    """Chamado quando o vídeo fica pronto: anota de vez as mídias dele em fotos_usadas.json."""
    novas = _USADAS_NESTE_VIDEO - _registro()
    if not novas:
        return
    _registro().update(novas)
    FOTOS_USADAS.write_text(json.dumps({
        "explicacao": "Fotos e vídeos que já apareceram em algum vídeo do canal. O AutoVídeo nunca usa de novo "
                      "nada desta lista. Para liberar uma foto, apague a linha dela.",
        "usadas": sorted(_registro())}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"   📒 {len(novas)} fotos/vídeos anotados como usados (total: {len(_registro())})")
    _USADAS_NESTE_VIDEO.clear()


def _candidatas_pessoa(nome: str) -> list[str]:
    """Outras fotos reais (JPEG do Commons) cujo nome de arquivo traz o sobrenome/nome da pessoa."""
    import re as _re
    palavras = [p for p in _re.findall(r"\w{3,}", _sem_acento(nome)) if p not in ("da", "de", "do", "dos", "das")]
    if not palavras:
        return []
    chave = palavras[-1] if len(palavras) == 1 else None
    try:
        r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30, params={
            "action": "query", "format": "json", "formatversion": 2, "generator": "search", "gsrnamespace": 6,
            "gsrlimit": 40, "gsrsearch": f"{nome} filetype:bitmap", "prop": "imageinfo",
            "iiprop": "size|mime"}).json()
    except Exception:
        return []
    achadas = []
    for p in sorted(r.get("query", {}).get("pages", []), key=lambda p: p.get("index", 99)):
        ii = (p.get("imageinfo") or [{}])[0]
        titulo = p.get("title", "")[5:]
        t = _sem_acento(titulo)
        if ii.get("mime") != "image/jpeg" or _arquivo_ruim(titulo, nome):
            continue
        if min(ii.get("width", 0), ii.get("height", 0)) < 600:
            continue
        # precisa citar a pessoa no nome do arquivo (ao menos 2 palavras do nome, ou a única)
        if (chave and chave not in t) or (not chave and sum(w in t for w in palavras) < min(2, len(palavras))):
            continue
        achadas.append(titulo)
    return achadas


def _escolher_foto_pessoa(nome: str, oficial: str) -> str | None:
    """Escolhe, entre o retrato da Wikipédia e outras fotos reais da pessoa, uma que NUNCA apareceu em
    nenhum vídeo. Se todas já foram usadas, devolve None (a cena fica sem foto; nada de repetir)."""
    candidatas = list(dict.fromkeys([oficial] + _candidatas_pessoa(nome)[:20]))
    for c in candidatas:
        if not foto_ja_usada("commons", c):
            reservar_foto("commons", c)
            if c != oficial:
                print(f"   🔄 '{nome}': foto real ainda não usada ({c})")
            return c
    print(f"   ⛔ '{nome}': todas as fotos reais encontradas já apareceram em outros vídeos")
    return None


def _foto_wikimedia(nome: str, destino: Path) -> bool:
    """Foto real (pessoa, lugar, objeto) da Wikipédia, só se o arquivo estiver no Wikimedia Commons
    (licença livre). Guarda autor e licença em CREDITOS."""
    import html
    import re as _re
    pedido = nome.strip()
    nome = APELIDOS.get(pedido.lower(), pedido)
    # parece nome de pessoa? (2+ palavras com maiúscula, ou veio de um apelido) → bicho/planta é engano
    pessoa = nome != pedido or sum(p[:1].isupper() for p in nome.split()) >= 2
    for lingua in ("pt", "en"):
        try:
            r = requests.get(f"https://{lingua}.wikipedia.org/w/api.php", headers=UA, timeout=30, params={
                "action": "query", "titles": nome, "prop": "pageimages|pageprops|description",
                "piprop": "original|name", "redirects": 1, "format": "json"}).json()
            pagina = next(iter(r.get("query", {}).get("pages", {}).values()), {})
            arquivo = pagina.get("pageimage")
            descricao = str(pagina.get("description", "")).lower()
            if ("disambiguation" in pagina.get("pageprops", {}) or any(p in descricao for p in NAO_E_ISSO)
                    or (pessoa and any(p in descricao for p in E_BICHO))):
                print(f"   '{nome}' na Wikipédia ({lingua}) é outra coisa: {descricao or 'desambiguação'}")
                continue
            if not arquivo:
                continue
            if _arquivo_ruim(arquivo, pedido):
                print(f"   '{nome}' ({lingua}) só tem logo/brasão/mapa ({arquivo}); procurando foto de verdade")
                continue
            if pessoa:  # nunca repete foto: pega uma foto real da pessoa que ainda não saiu em vídeo
                arquivo = _escolher_foto_pessoa(nome, arquivo)
                if not arquivo:
                    return False
            elif foto_ja_usada("commons", arquivo):
                print(f"   '{nome}' ({lingua}): a foto da Wikipédia já saiu em outro vídeo; procurando outra")
                continue
            else:
                reservar_foto("commons", arquivo)
            info = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30, params={
                "action": "query", "titles": f"File:{arquivo}", "prop": "imageinfo",
                "iiprop": "url|extmetadata", "iiurlwidth": 1920, "format": "json"}).json()
            pag = next(iter(info.get("query", {}).get("pages", {}).values()), {})
            ii = (pag.get("imageinfo") or [None])[0]
            if not ii or "/wikipedia/commons/" not in ii.get("url", ""):
                continue  # imagem só da Wikipédia (uso restrito): não usa
            meta = ii.get("extmetadata", {})
            autor = _re.sub("<[^>]+>", "", html.unescape(meta.get("Artist", {}).get("value", ""))).strip()
            licenca = meta.get("LicenseShortName", {}).get("value", "")
            url = ii.get("thumburl") or ii["url"]
            img = requests.get(url, headers=UA, timeout=60)
            img.raise_for_status()
            destino.write_bytes(img.content)
            _normalizar_foto(destino)
            CREDITOS.append(f"{nome}: {autor or 'Wikimedia Commons'} ({licenca}, Wikimedia Commons)")
            return True
        except Exception as erro:
            print(f"   foto de '{nome}' indisponível ({erro})")
    return False


_VAZIAS_PEXELS = {"the", "and", "with", "over", "from", "into", "onto", "for", "that", "this", "while", "its",
                  "his", "her", "their", "realistic", "cinematic", "photo", "vertical", "composition", "scene",
                  "showing", "mysterious", "glowing", "bright", "dramatic", "image", "view"}


def _pexels_reserva(descricao: str, usados: set, destino: Path) -> Path | None:
    """A IA de imagem está fora do ar: usa um VÍDEO real de banco com as palavras principais da cena
    (ex.: 'night vigil bonfire villagers' → 'night vigil bonfire'), em vez de repetir outra imagem."""
    import re as _re
    palavras = [w for w in _re.findall(r"[a-z]{3,}", _sem_acento(descricao)) if w not in _VAZIAS_PEXELS]
    # o vídeo tem que mostrar TODAS as palavras: aceitar uma só punha um casal sorrindo em vídeo de tornado
    for termo in dict.fromkeys([" ".join(palavras[:3]), " ".join(palavras[:2])]):
        if not termo:
            continue
        try:
            link = _buscar_pexels(termo, usados, exigir_relevancia=True, todas=True)
            if not link:
                continue
            with requests.get(link, stream=True, timeout=180) as r:
                r.raise_for_status()
                with open(destino, "wb") as f:
                    for bloco in r.iter_content(1 << 20):
                        f.write(bloco)
            print(f"   🎞️  vídeo de banco no lugar da IA: '{termo}'")
            return destino
        except Exception as erro:
            print(f"   banco de vídeo falhou para '{termo}' ({erro})")
    return None


_VAZIAS_CASO = {"caso", "case", "ovni", "ovnis", "ufo", "ufos", "uap", "disco", "voador", "voadores", "objeto",
                "misterio", "misterioso", "misteriosa", "luzes", "luz", "sobre", "como", "que", "para", "por",
                "uma", "the", "and", "foto", "fotos", "video", "videos", "real", "reais", "avistamento", "sighting",
                "incidente", "incident", "explicacao", "optica", "repetidas", "historia", "verdade", "sabe"}


# palavras do roteiro que, nos nomes dos arquivos do Commons, aparecem de outro jeito
# (os vídeos que o governo americano liberou se chamam "... UAP Official Footage from the USG" / "DOW-UAP-PR...")
SINONIMOS_CASO = {
    "pentagono": ("usg", "dow", "dod", "aaro", "unresolved"), "pentagon": ("usg", "dow", "dod", "aaro", "unresolved"),
    "aaro": ("usg", "dow", "aaro", "unresolved"), "governo": ("usg", "dow"), "eua": ("usg", "dow", "navy"),
    "americano": ("usg", "dow", "navy"), "americana": ("usg", "dow", "navy"), "marinha": ("navy",),
    "resolvidos": ("unresolved",), "explicados": ("unresolved",), "liberou": ("usg", "dow", "release"),
    "divulgados": ("usg", "dow", "release"), "oficiais": ("official", "usg"), "nimitz": ("nimitz", "flir1"),
}
_OVNI = {"do_caso": 0}  # quantas fotos/vídeos do PRÓPRIO caso o vídeo em montagem achou
MIN_OVNI_DO_CASO = int(__import__("os").environ.get("MIN_OVNI_DO_CASO", "3"))


def _palavras_do_caso(assunto: str) -> list[str]:
    import re as _re
    # ano sozinho não conta ("1958" também é o ano de outros casos)
    caso = [w for w in _re.findall(r"[a-z0-9]{4,}", _sem_acento(assunto)) if w not in _VAZIAS_CASO and not w.isdigit()]
    extras = [x for w in caso for x in SINONIMOS_CASO.get(w, ())]
    return list(dict.fromkeys(caso + extras))


def _ovni_real(assunto: str, pasta: Path, i: int, so_do_caso: bool = False) -> Path | None:
    """Foto ou vídeo REAL de OVNI que nunca saiu no canal. Primeiro do próprio caso narrado
    (ex.: 'Trindade 1958 UFO'); só depois — e só para completar um caso que já tem mídia própria — de outros
    casos reais. Nunca desenho, museu ou banco de imagem."""
    caso = _palavras_do_caso(assunto)
    if caso:
        principais = " ".join(caso[:3])
        for busca in dict.fromkeys((principais + " UFO", principais + " UAP", principais + " OVNI",
                                    "UAP Official Footage USG", "Unresolved UAP Report")):
            achado = _midia_commons(busca, pasta, i, exigir=[OVNI_NO_NOME, caso], excluir=OVNI_NAO_E)
            if achado:
                _OVNI["do_caso"] += 1
                return achado
    if so_do_caso or _OVNI["do_caso"] == 0:
        return None  # o caso não tem mídia real própria: não tapa com OVNI de outro lugar
    for busca in OVNI_BUSCAS_GERAIS:
        achado = _midia_commons(busca, pasta, i, exigir=[OVNI_NO_NOME], excluir=OVNI_NAO_E)
        if achado:
            return achado
    return None


def baixar_clipes(cenas: list[str], pasta: Path, so_reais: bool = False, ovni: bool = False,
                  assunto: str = "") -> dict[str, Path | None]:
    """Uma mídia por termo (sem repetir termos):
       'wiki:Nome'  → foto real da Wikimedia (pessoas, lugares, objetos famosos)
       'ia:cena'    → imagem gerada por IA (ET, nave, criaturas, cenas imaginadas)
       'ovni:caso'  → foto/vídeo REAL de OVNI (do caso, ou de outro caso real)
       outro termo  → vídeo do Pexels que mostre a cena; se nada combinar, imagem de IA da mesma cena.
    Nenhuma foto/vídeo real que já saiu em outro vídeo do canal é usado de novo (fotos_usadas.json).
    Termo sem mídia fica None: a montagem estica a cena vizinha e, se faltar muita imagem, o Short troca de
    tema (nada de foto genérica ou repetida para tapar buraco).
    so_reais=True (notícia): só fotos reais da Wikimedia.
    ovni=True: cenas imaginadas (nave, ET) viram foto/vídeo REAL de OVNI; nunca desenho de IA."""
    unicos = list(dict.fromkeys(cenas))
    usados, clipes = set(), {}
    for i, termo in enumerate(unicos):
        prefixo = termo.split(":", 1)[0]
        tipo, _, valor = termo.partition(":") if prefixo in ("wiki", "ia", "commons", "ovni", "item") else ("", "", termo)
        valor = valor.strip()
        if not tipo and any(p in f" {termo.lower()} " for p in IMAGINARIOS):
            tipo = "ia"  # banco de vídeo não tem ET/nave de verdade: desenha a cena (ou, se for OVNI, foto real)
        if tipo == "ovni" or (tipo == "ia" and ovni):
            clipes[termo] = _ovni_real(valor if tipo == "ovni" else assunto, pasta, i)
            if not clipes[termo]:
                print(f"   ⛔ '{termo}': nenhuma foto real de OVNI que ainda não tenha saído no canal")
            continue
        if tipo == "item":  # 'item:Axolotl|Axolote#2' → foto real daquele assunto, ou nada
            clipes[termo] = _foto_do_item(valor.split("#")[0].split("|"), pasta, i)
            continue
        if tipo == "wiki":
            foto = pasta / f"clipe_{i}.jpg"
            if _foto_wikimedia(valor, foto):
                clipes[termo] = foto
                print(f"   🖼️  foto real {i + 1}/{len(unicos)}: '{valor}'")
                continue
        if tipo in ("wiki", "commons") or so_reais:  # foto ou VÍDEO real do que foi citado, no Commons
            achado = _midia_commons(valor or termo, pasta, i)
            if achado:
                clipes[termo] = achado
                continue
        if tipo == "wiki":  # nome real sem foto livre: NUNCA desenha com IA (seria um rosto falso de pessoa real)
            clipes[termo] = (_pexels_reserva(valor, usados, pasta / f"clipe_{i}.mp4")
                             if config.PEXELS_API_KEY and not so_reais and not ovni else None)
            continue
        if ovni:  # tema de OVNI: só foto/vídeo REAL (do caso, ou do lugar/pessoa citado); nada de banco ou IA
            clipes[termo] = _ovni_real(assunto, pasta, i)
            if not clipes[termo]:
                print(f"   ⛔ '{termo}': sem foto/vídeo real (tema de OVNI não usa banco de imagem nem IA)")
            continue
        if tipo == "commons":
            tipo = "ia"  # sem foto livre: desenha a cena
        if so_reais:
            clipes[termo] = None  # notícia: só foto real
            print(f"   ⛔ '{termo}' sem foto real nova (notícia: só foto real)")
            continue
        if tipo == "ia" and config.PEXELS_API_KEY:  # primeiro um VÍDEO real de banco que mostre a cena
            achado = _pexels_reserva(valor, usados, pasta / f"clipe_{i}.mp4")
            if achado:
                clipes[termo] = achado
                continue
        if tipo == "ia" or not config.PEXELS_API_KEY:
            img = pasta / f"clipe_{i}.jpg"
            if _imagem_ia(f"{valor}, realistic cinematic photo, vertical composition" if P["orientacao"] == "portrait"
                          else f"{valor}, realistic cinematic photo", img, rapido=True):
                clipes[termo] = img
                print(f"   🎨 imagem IA {i + 1}/{len(unicos)}: '{valor}'")
            else:
                clipes[termo] = None
            continue
        caminho = pasta / f"clipe_{i}.mp4"
        try:
            link = _buscar_pexels(termo, usados, exigir_relevancia=True)
            if not link:  # nenhum vídeo mostra de fato a cena: desenha a cena (nunca um vídeo genérico)
                img = pasta / f"clipe_{i}.jpg"
                if _imagem_ia(f"{termo}, realistic cinematic photo", img, rapido=True):
                    clipes[termo] = img
                    print(f"   🎨 imagem IA {i + 1}/{len(unicos)}: '{termo}' (sem vídeo que combine)")
                else:
                    clipes[termo] = None
                    print(f"   ⛔ '{termo}': nada que combine com a cena")
                continue
            with requests.get(link, stream=True, timeout=180) as r:
                r.raise_for_status()
                with open(caminho, "wb") as f:
                    for bloco in r.iter_content(1 << 20):
                        f.write(bloco)
            clipes[termo] = caminho
            print(f"   🎞️  clipe {i + 1}/{len(unicos)}: '{termo}'")
        except Exception as erro:
            print(f"   ⚠️  '{termo}' sem clipe: {erro}")
            clipes[termo] = None
    # OVNI: cenas que ficaram sem nada tentam mais uma foto/vídeo REAL de OVNI ainda não usado
    if ovni:
        for j, termo in enumerate([t for t in unicos if clipes.get(t) is None]):
            achado = _ovni_real(assunto, pasta, 100 + j)
            if not achado:
                break
            clipes[termo] = achado
    return clipes


def _sem_buracos(plano: list[tuple[str, float]], clipes: dict, sem_repetir: bool = False) -> list[tuple[str, float]]:
    """Cena sem imagem não vira foto repetida nem fundo genérico: o tempo dela vai para a cena anterior
    (ou a seguinte, se for a primeira). sem_repetir=True (Short): a mesma imagem não volta mais adiante."""
    novo: list[list] = []
    sobra = 0.0
    vistos: set = set()
    for termo, seg in plano:
        repetida = sem_repetir and clipes.get(termo) is not None and clipes.get(termo) in vistos
        if clipes.get(termo) is None or repetida:
            if novo:
                novo[-1][1] += seg
            else:
                sobra += seg
            continue
        novo.append([termo, seg + sobra])
        vistos.add(clipes.get(termo))
        sobra = 0.0
    return [tuple(c) for c in novo] or plano


# ───────────────────────── legendas ─────────────────────────
def _grupos_de_palavras(palavras: list[dict], maximo=3, pausa=0.35):
    grupos, atual = [], []
    for i, p in enumerate(palavras):
        atual.append(p)
        proxima = palavras[i + 1] if i + 1 < len(palavras) else None
        fim_de_frase = proxima is None or proxima["inicio"] - p["fim"] > pausa
        if len(atual) >= maximo or fim_de_frase:
            grupos.append(atual)
            atual = []
    return grupos


def _tempo_ass(s: float) -> str:
    h, resto = divmod(max(s, 0), 3600)
    m, s = divmod(resto, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _limpo(t: str) -> str:
    return str(t).replace("{", "").replace("}", "").replace("\n", " ")


def criar_legendas(palavras: list[dict], destino: Path, titulos: list[tuple[float, str]] | None = None,
                   ranking: dict | None = None):
    """Legenda palavra a palavra com destaque; no longo, também o título de cada parte."""
    cabecalho = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Padrao,{config.FONTE_LEGENDA},{P['fonte']},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{P['contorno']},3,2,80,80,{P['margem']},1
Style: Titulo,{config.FONTE_LEGENDA},{int(P['fonte'] * 1.25)},&H0000E5FF,&H0000E5FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,3,18,0,8,80,80,70,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    linhas = []
    for inicio, titulo in titulos or []:
        margem = 330 if H > W else 0  # no Short, abaixo da barra do topo do TikTok/YouTube
        linhas.append(f"Dialogue: 1,{_tempo_ass(inicio)},{_tempo_ass(inicio + 3.5)},Titulo,,0,0,{margem},,"
                      f"{{\\fad(250,300)}}{_limpo(titulo).upper()}")
    if ranking:  # título fixo em duas linhas (a 2ª em amarelo) + "Nº 4 · NOME" enquanto fala do item
        fim_tudo = palavras[-1]["fim"] + CAUDA
        a, b = (_limpo(x) for x in ranking["titulo"])
        corpo = min(92, int(1500 / max(len(a), len(b), 1)))
        linhas.append(f"Dialogue: 1,{_tempo_ass(0.05)},{_tempo_ass(fim_tudo)},Padrao,,60,60,0,,"
                      f"{{\\an8\\pos({W // 2},250)\\fs{corpo}}}{a}\\N{{\\c{config.COR_DESTAQUE}}}{b}")
        itens = ranking["itens"]
        for n, (inicio, posicao, nome) in enumerate(itens):
            fim = itens[n + 1][0] if n + 1 < len(itens) else fim_tudo
            linhas.append(f"Dialogue: 1,{_tempo_ass(inicio)},{_tempo_ass(fim)},Titulo,,0,0,480,,"
                          f"{{\\fad(150,100)\\fs66}}Nº {posicao} · {_limpo(nome).upper()}")
    grupos = list(_grupos_de_palavras(palavras, maximo=P["palavras_por_vez"]))
    for g, grupo in enumerate(grupos):
        proximo = grupos[g + 1][0]["inicio"] if g + 1 < len(grupos) else None
        textos = [_limpo(p["texto"]).upper() for p in grupo]
        for i, p in enumerate(grupo):
            inicio = p["inicio"]
            fim = grupo[i + 1]["inicio"] if i + 1 < len(grupo) else p["fim"] + 0.12
            if proximo is not None:
                fim = min(fim, proximo - 0.01)
            partes = [
                f"{{\\c{config.COR_DESTAQUE}\\fscx112\\fscy112}}{t}{{\\r}}" if j == i else t
                for j, t in enumerate(textos)
            ]
            efeito = "{\\fad(60,0)}" if i == 0 else ""
            linhas.append(
                f"Dialogue: 0,{_tempo_ass(inicio)},{_tempo_ass(fim)},Padrao,,0,0,0,,{efeito}{' '.join(partes)}"
            )
    destino.write_text(cabecalho + "\n".join(linhas) + "\n", encoding="utf-8")


# ───────────────────────── montagem ─────────────────────────
CORES_FUNDO = [
    ("0x0f2027", "0x2c5364"), ("0x41295a", "0x2f0743"), ("0x16222a", "0x3a6073"),
    ("0x1f1c2c", "0x928dab"), ("0x0b486b", "0xf56217"), ("0x232526", "0x414345"),
]


def _preparar_cena(clipe: Path | None, segundos: float, destino: Path, inicio_clipe: float = 0.0):
    if clipe is None:
        c0, c1 = random.choice(CORES_FUNDO)
        _ffmpeg(
            "-f", "lavfi", "-i", f"gradients=s={W}x{H}:c0={c0}:c1={c1}:speed=0.02:r={FPS}",
            "-t", f"{segundos:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", destino,
        )
        return
    if clipe.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
        try:
            _normalizar_foto(clipe)  # imagem quebrada falha aqui, antes do FFmpeg
            return _cena_de_foto(clipe, segundos, destino)
        except Exception as erro:
            print(f"   ⚠️  foto {clipe.name} não abriu ({str(erro)[-120:]}); usando fundo animado")
            return _preparar_cena(None, segundos, destino)
    if "_commons" in clipe.name:
        try:
            return _cena_de_video_inteiro(clipe, segundos, destino, inicio_clipe)
        except Exception as erro:
            print(f"   ⚠️  vídeo {clipe.name} não abriu ({str(erro)[-120:]}); usando fundo animado")
            return _preparar_cena(None, segundos, destino)
    _cena_de_video(clipe, segundos, destino, inicio_clipe)


def _cena_de_video_inteiro(clipe: Path, segundos: float, destino: Path, inicio_clipe: float = 0.0):
    """Vídeo real do Commons (quase sempre deitado): mostra o quadro INTEIRO sobre o próprio vídeo desfocado,
    sem cortar o objeto filmado."""
    entrada = ["-stream_loop", "-1"]
    if inicio_clipe > 0:
        inicio_clipe = inicio_clipe % max(duracao(clipe) - 1.0, 1.0)
    if inicio_clipe > 0.1:
        entrada += ["-ss", f"{inicio_clipe:.2f}"]
    _ffmpeg(
        *entrada, "-i", clipe, "-t", f"{segundos:.3f}", "-filter_complex",
        f"[0:v]fps={FPS},split[a][b];"
        f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,eq=brightness=-0.15[f];"
        f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease[c];"
        "[f][c]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", destino,
    )


def _cena_de_foto(clipe: Path, segundos: float, destino: Path):
    if True:
        # foto: fundo desfocado preenchendo a tela + a foto inteira por cima, com zoom lento
        quadros = max(1, int(segundos * FPS))
        zoom = "1+0.10*on/" + str(quadros) if random.random() < 0.5 else "1.10-0.10*on/" + str(quadros)
        _ffmpeg(
            "-loop", "1", "-i", clipe, "-filter_complex",
            f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,eq=brightness=-0.15[f];"
            f"[0:v]scale={W}:{H}:force_original_aspect_ratio=decrease[a];"
            f"[f][a]overlay=(W-w)/2:(H-h)/2,scale={W * 2}:{H * 2},"
            f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={quadros}:s={W}x{H}:fps={FPS},"
            "setsar=1,format=yuv420p",
            "-t", f"{segundos:.3f}", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", destino,
        )


def _cena_de_video(clipe: Path, segundos: float, destino: Path, inicio_clipe: float = 0.0):
    # zoom lento (efeito "Ken Burns"), alternando a direção, para não ficar parado
    ida = random.random() < 0.5
    x = f"(in_w-{W})/2*(1-t/{segundos:.3f})" if ida else f"(in_w-{W})/2*(t/{segundos:.3f})"
    filtro = (
        f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
        f"scale={int(W * 1.08)}:-2,crop={W}:{H}:{x}:(in_h-{H})/2,"
        f"setsar=1,fps={FPS},format=yuv420p"
    )
    entrada = ["-stream_loop", "-1"]
    if inicio_clipe > 0:
        inicio_clipe = inicio_clipe % max(duracao(clipe) - 1.0, 1.0)
    if inicio_clipe > 0.1:
        entrada += ["-ss", f"{inicio_clipe:.2f}"]
    _ffmpeg(
        *entrada, "-i", clipe, "-t", f"{segundos:.3f}", "-vf", filtro,
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", destino,
    )


def _plano_curto(roteiro: dict, palavras: list[dict], total: float) -> list[tuple[str, float]]:
    """Curto: uma cena por termo, cortes nos inícios de palavra."""
    cenas = roteiro["cenas"][:20] or ["nature"]
    cortes = [0.0]
    for i in range(1, len(cenas)):
        indice = round(i * len(palavras) / len(cenas))
        cortes.append(palavras[min(indice, len(palavras) - 1)]["inicio"])
    cortes.append(total)
    return [(c, max(fim - ini, 0.5)) for c, ini, fim in zip(cenas, cortes, cortes[1:])]


def _inicio_dos_itens(roteiro: dict, palavras: list[dict]) -> list[float]:
    # a narração conta as palavras do texto; a voz pode juntar ou separar alguma: ajusta pela proporção
    escala = len(palavras) / max(1, len(roteiro["roteiro"].split()))
    return [palavras[min(len(palavras) - 1, round(m["palavra"] * escala))]["inicio"] for m in roteiro["ranking"]]


def _plano_ranking(roteiro: dict, palavras: list[dict], total: float, clipes: dict) -> list[tuple[str, float]]:
    """Enquanto fala do item, só aparecem fotos DELE. Abertura e fim usam fotos do número 1."""
    prontas = [[c for c in m["cenas"] if clipes.get(c)] for m in roteiro["ranking"]]
    sem = [m["nome"] for m, p in zip(roteiro["ranking"], prontas) if not p]
    if sem:
        print(f"   ⛔ ranking sem foto real de: {', '.join(sem)}")
        raise PoucasImagens(len(prontas) - len(sem))
    inicios = _inicio_dos_itens(roteiro, palavras) + [total]
    plano = [(prontas[1][-1], max(inicios[0], 0.5))]  # abre com uma foto do 2º item falado
    for fotos, ini, fim in zip(prontas, inicios, inicios[1:]):
        plano += [(f, (fim - ini) / len(fotos)) for f in fotos]
    return plano


def _plano_longo(roteiro: dict, inicios: list[float], total: float) -> list[tuple[str, float]]:
    """Longo: cada parte é picada em cenas de ~7s, alternando os termos daquela parte."""
    plano = []
    limites = inicios + [total]
    for parte, ini, fim in zip(roteiro["partes"], limites, limites[1:]):
        termos = parte["cenas"]
        tamanho = fim - ini
        qtd = max(1, round(tamanho / P["seg_cena"]))
        for j in range(qtd):
            plano.append((termos[j % len(termos)], tamanho / qtd))
    return plano


def _trilha_perigo(destino: Path, segundos: float) -> Path | None:
    """Trilha de suspense feita na hora pelo FFmpeg (sem direito autoral): zumbido grave,
    vento escuro, batida de coração e um agudo que vai e volta."""
    import subprocess
    d = f"{max(20.0, segundos):.1f}"
    fim = float(d) - 3
    entradas = ["-f", "lavfi", "-i", f"sine=f=55:d={d}", "-f", "lavfi", "-i", f"sine=f=58.3:d={d}",
                "-f", "lavfi", "-i", f"sine=f=110.5:d={d}", "-f", "lavfi", "-i", f"anoisesrc=d={d}:c=brown:a=0.25",
                "-f", "lavfi", "-i", "aevalsrc='0.9*sin(2*PI*48*t)*exp(-18*mod(t,0.85))+0.6*sin(2*PI*44*t)"
                f"*exp(-22*mod(t-0.22,0.85))*gte(mod(t,0.85),0.22)':d={d}",
                "-f", "lavfi", "-i", f"aevalsrc='0.18*sin(2*PI*(880+40*sin(2*PI*0.3*t))*t)*(0.5+0.5*sin(2*PI*0.125*t))':d={d}"]
    filtro = ("[0][1][2]amix=inputs=3:normalize=0,volume=0.35,tremolo=f=0.5:d=0.4[drone];"
              "[3]lowpass=f=300,volume=0.6[wind];[4]lowpass=f=150,volume=0.9[heart];"
              "[5]highpass=f=600,volume=0.5,aecho=0.8:0.7:400:0.4[str];"
              f"[drone][wind][heart][str]amix=inputs=4:normalize=0,afade=t=in:d=2,afade=t=out:st={fim:.1f}:d=3,"
              "loudnorm=I=-16,aformat=channel_layouts=stereo:sample_rates=44100")
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", *entradas, "-filter_complex", filtro, "-b:a", "96k",
                        str(destino)], check=True, timeout=300)
        print("   🎵 trilha de perigo pronta")
        return destino
    except Exception as erro:
        print(f"   ⚠️  trilha de perigo falhou: {erro}")
        return None


def _trilha_psicodelica(destino: Path, segundos: float) -> Path | None:
    """Trilha psicodélica/mística feita na hora pelo FFmpeg (sem direito autoral): zumbido grave que ondula,
    acorde etéreo com eco longo, arpejo pentatônico brilhante e um "ar" suave, tudo com phaser."""
    import subprocess
    d = f"{max(20.0, segundos):.1f}"
    fim = float(d) - 3
    k = "mod(floor(t*3),5)"
    nota = f"if(eq({k},0),0,if(eq({k},1),3,if(eq({k},2),7,if(eq({k},3),10,12))))"
    entradas = [
        "-f", "lavfi", "-i", f"aevalsrc='0.35*sin(2*PI*65.41*t+2*sin(2*PI*0.07*t))+0.25*sin(2*PI*98.0*t+1.5*sin(2*PI*0.05*t))':d={d}",
        "-f", "lavfi", "-i", f"aevalsrc='0.12*(sin(2*PI*261.63*t)+sin(2*PI*329.63*t)+sin(2*PI*392.0*t))*(0.6+0.4*sin(2*PI*0.1*t))':d={d}",
        "-f", "lavfi", "-i", f"aevalsrc='0.22*sin(2*PI*523.25*pow(2,{nota}/12)*t)*exp(-5*mod(t,0.3333))':d={d}",
        "-f", "lavfi", "-i", f"anoisesrc=d={d}:c=pink:a=0.08"]
    filtro = ("[0]volume=0.8,aphaser=type=t:speed=0.3:decay=0.6[dr];[1]aecho=0.8:0.85:600|900:0.5|0.35,volume=0.9[pad];"
              "[2]aecho=0.8:0.8:333|666:0.45|0.3,aphaser=speed=0.5,volume=0.7[arp];"
              "[3]highpass=f=2000,lowpass=f=6000,volume=0.4[air];"
              f"[dr][pad][arp][air]amix=inputs=4:normalize=0,afade=t=in:d=2,afade=t=out:st={fim:.1f}:d=3,"
              "loudnorm=I=-16,aformat=channel_layouts=stereo:sample_rates=44100")
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", *entradas, "-filter_complex", filtro, "-b:a", "96k",
                        str(destino)], check=True, timeout=300)
        print("   🎵 trilha psicodélica pronta")
        return destino
    except Exception as erro:
        print(f"   ⚠️  trilha psicodélica falhou: {erro}")
        return None


def _trilha_curiosidade(destino: Path, segundos: float) -> Path | None:
    """Trilha de fundo padrão feita na hora pelo FFmpeg (sem direito autoral, nada para o TikTok bloquear):
    lo-fi calmo de curiosidade, acordes Lá menor-Fá-Dó-Sol, baixo, arpejo suave, batida leve e chimbal."""
    import subprocess
    d = f"{max(20.0, segundos):.1f}"
    fim = float(d) - 3
    c = "mod(floor(t/2.6667),4)"  # troca de acorde a cada compasso (90 bpm)

    def nota(a, f, cc, g):
        return f"if(eq({c},0),{a},if(eq({c},1),{f},if(eq({c},2),{cc},{g})))"
    r = nota(110.0, 87.31, 130.81, 98.0)        # baixo: lá, fá, dó, sol
    n1 = nota(220.0, 174.61, 261.63, 196.0)
    n2 = nota(261.63, 220.0, 329.63, 246.94)
    n3 = nota(329.63, 261.63, 392.0, 293.66)
    m = "mod(t,2.6667)"
    env = f"pow(sin(PI*{m}/2.6667),0.6)"  # sobe e desce suave dentro do compasso (sem estalo na troca)
    k = "mod(floor(t*3),4)"
    arp = f"if(eq({k},0),{n1},if(eq({k},1),{n2},if(eq({k},2),{n3},{n2})))*2"
    b = "mod(t,0.6667)"
    entradas = [
        "-f", "lavfi", "-i", f"aevalsrc='{env}*(0.16*sin(2*PI*{n1}*{m})+0.13*sin(2*PI*{n2}*{m})+0.12*sin(2*PI*{n3}*{m}))':d={d}",
        "-f", "lavfi", "-i", f"aevalsrc='{env}*0.35*sin(2*PI*{r}*{m})':d={d}",
        "-f", "lavfi", "-i", f"aevalsrc='0.16*sin(2*PI*{arp}*mod(t,0.3333))*exp(-7*mod(t,0.3333))*(1-exp(-200*mod(t,0.3333)))':d={d}",
        "-f", "lavfi", "-i", f"aevalsrc='0.55*sin(2*PI*(45+70*exp(-28*mod(t,1.3333)))*mod(t,1.3333))*exp(-9*mod(t,1.3333))':d={d}",
        "-f", "lavfi", "-i", f"aevalsrc='0.10*(random(0)*2-1)*exp(-45*mod(t-0.3333,0.6667))*gte(t,0.3333)':d={d}",
    ]
    filtro = ("[0]lowpass=f=2500,aecho=0.8:0.6:300|500:0.3|0.2[pad];[1]lowpass=f=300[bx];"
              "[2]lowpass=f=4000,aecho=0.8:0.7:333|667:0.35|0.2[arp];[3]lowpass=f=200[kick];[4]highpass=f=6000[hat];"
              f"[pad][bx][arp][kick][hat]amix=inputs=5:normalize=0,afade=t=in:d=2,afade=t=out:st={fim:.1f}:d=3,"
              "loudnorm=I=-16,aformat=channel_layouts=stereo:sample_rates=44100")
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", *entradas, "-filter_complex", filtro, "-b:a", "96k",
                        str(destino)], check=True, timeout=300)
        print("   🎵 trilha de fundo pronta")
        return destino
    except Exception as erro:
        print(f"   ⚠️  trilha de fundo falhou: {erro}")
        return None


def _trilha_generica(destino: Path, segundos: float, bpm: float, acordes: list, baixos: list, arp_div: int,
                     kick_cada: int, brilho: float, chimbal: float, rotulo: str) -> Path | None:
    """Trilha feita na hora pelo FFmpeg (sem direito autoral): acordes com subida/descida suave (sem estalo),
    baixo, arpejo dedilhado, batida e chimbal. Cada estilo muda andamento, tom e brilho."""
    import subprocess
    d = f"{max(20.0, segundos):.1f}"
    fim = float(d) - 3
    batida = 60.0 / bpm
    comp = 4 * batida  # um compasso por acorde
    n = len(acordes)
    c = f"mod(floor(t/{comp:.4f}),{n})"

    def escolhe(valores):
        e = f"{valores[-1]}"
        for k in range(n - 2, -1, -1):
            e = f"if(eq({c},{k}),{valores[k]},{e})"
        return e
    n1, n2, n3 = (escolhe([a[j] for a in acordes]) for j in range(3))
    b = escolhe(baixos)
    m = f"mod(t,{comp:.4f})"
    env = f"pow(sin(PI*{m}/{comp:.4f}),0.6)"
    passo = batida / arp_div
    k = f"mod(floor(t/{passo:.4f}),4)"
    arp = f"if(eq({k},0),{n1},if(eq({k},1),{n2},if(eq({k},2),{n3},{n2})))*2"
    p = f"mod(t,{passo:.4f})"
    kb = kick_cada * batida
    entradas = [
        "-f", "lavfi", "-i", f"aevalsrc='{env}*(0.15*sin(2*PI*{n1}*{m})+0.12*sin(2*PI*{n2}*{m})+0.11*sin(2*PI*{n3}*{m}))':d={d}",
        "-f", "lavfi", "-i", f"aevalsrc='{env}*0.33*sin(2*PI*{b}*{m})':d={d}",
        "-f", "lavfi", "-i", f"aevalsrc='0.15*(sin(2*PI*{arp}*{p})+{brilho}*sin(4*PI*{arp}*{p}))*exp(-{3.0 / passo:.2f}*{p})*(1-exp(-300*{p}))':d={d}",
        "-f", "lavfi", "-i", f"aevalsrc='0.5*sin(2*PI*(45+70*exp(-28*mod(t,{kb:.4f})))*mod(t,{kb:.4f}))*exp(-9*mod(t,{kb:.4f}))':d={d}",
        "-f", "lavfi", "-i", f"aevalsrc='{chimbal}*(random(0)*2-1)*exp(-45*mod(t-{batida / 2:.4f},{batida:.4f}))*gte(t,{batida / 2:.4f})':d={d}",
    ]
    filtro = ("[0]lowpass=f=2500,aecho=0.8:0.6:300|500:0.3|0.2[pad];[1]lowpass=f=300[bx];"
              f"[2]lowpass=f=5000,aecho=0.8:0.7:{int(batida * 1000)}|{int(batida * 2000)}:0.3|0.15[arp];"
              "[3]lowpass=f=200[kick];[4]highpass=f=6000[hat];"
              f"[pad][bx][arp][kick][hat]amix=inputs=5:normalize=0,afade=t=in:d=2,afade=t=out:st={fim:.1f}:d=3,"
              "loudnorm=I=-16,aformat=channel_layouts=stereo:sample_rates=44100")
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", *entradas, "-filter_complex", filtro, "-b:a", "96k",
                        str(destino)], check=True, timeout=600)
        print(f"   🎵 trilha de {rotulo} pronta")
        return destino
    except Exception as erro:
        print(f"   ⚠️  trilha de {rotulo} falhou: {erro}")
        return None


def _trilha_misterio(destino: Path, segundos: float) -> Path | None:
    """Mistério/assombração/OVNI: lenta e sombria (Ré menor - Si bemol - Sol menor - Lá)."""
    return _trilha_generica(destino, segundos, 66, [(293.66, 349.23, 440.0), (233.08, 293.66, 349.23),
                            (196.0, 233.08, 293.66), (220.0, 277.18, 329.63)], [73.42, 58.27, 98.0, 110.0],
                            arp_div=1, kick_cada=2, brilho=0.15, chimbal=0.0, rotulo="mistério")


def _trilha_noticia(destino: Path, segundos: float) -> Path | None:
    """Política/notícia: pulso firme de telejornal (Mi menor - Dó - Sol - Ré)."""
    return _trilha_generica(destino, segundos, 100, [(329.63, 392.0, 493.88), (261.63, 329.63, 392.0),
                            (196.0, 246.94, 293.66), (293.66, 369.99, 440.0)], [82.41, 65.41, 98.0, 73.42],
                            arp_div=2, kick_cada=1, brilho=0.35, chimbal=0.09, rotulo="notícia")


def _trilha_ciencia(destino: Path, segundos: float) -> Path | None:
    """Saúde/ciência/descoberta: leve e animada (Dó - Sol - Lá menor - Fá)."""
    return _trilha_generica(destino, segundos, 116, [(261.63, 329.63, 392.0), (196.0, 246.94, 293.66),
                            (220.0, 261.63, 329.63), (174.61, 220.0, 261.63)], [65.41, 98.0, 110.0, 87.31],
                            arp_div=4, kick_cada=2, brilho=0.5, chimbal=0.07, rotulo="ciência")


ESTILOS_MUSICA = [  # assunto do vídeo → trilha (a primeira que bater)
    ("misterio", r"assombr|fantasma|esp[íi]rito|terror|maldi|ovni|alien|extraterr|disco voador|mist[ée]rio|"
                 r"enigma|lenda|abandonad|proibid|paranormal|dem[ôo]nio|bruxa|morte|vida ap[óo]s"),
    ("noticia", r"pol[íi]tic|elei[çc]|presidente|congresso|senado|stf|governo|minist|guerra|trump|lula|"
                r"crise|tarifa|imposto|economia|greve"),
    ("ciencia", r"sa[úu]de|cura|vacina|rem[ée]dio|tratamento|c[âa]ncer|ci[êe]ncia|cientista|descobert|nasa|"
                r"espa[çc]o|planeta|tecnologia|c[ée]rebro|corpo"),
]


def _estilo_musica(roteiro: dict) -> str:
    import re
    texto = " ".join(str(roteiro.get(k, "")) for k in ("assunto", "titulo", "roteiro"))[:3000]
    for estilo, padrao in ESTILOS_MUSICA:
        if re.search(padrao, texto, re.I):
            return estilo
    return "fundo"


TRILHAS = {"perigo": _trilha_perigo, "psicodelica": _trilha_psicodelica, "fundo": _trilha_curiosidade,
           "misterio": _trilha_misterio, "noticia": _trilha_noticia, "ciencia": _trilha_ciencia}  # nome → gerador


def _tirar_imagens_que_nao_combinam(plano, clipes: dict, palavras: list[dict], assunto: str, pasta: Path):
    import conferir
    itens, t = [], 0.0
    for termo, seg in plano:
        arquivo = clipes.get(termo)
        if arquivo and all(termo != x[0] for x in itens):
            trecho = " ".join(p["texto"] for p in palavras if t - 0.1 <= p["inicio"] < t + seg)
            itens.append((termo, arquivo, trecho))
        t += seg
    for termo, motivo in conferir.reprovar(itens, assunto, pasta).items():
        print(f"   🚫 imagem reprovada em '{termo}': {motivo}")
        clipes[termo] = None


def montar(roteiro: dict, audio: Path, palavras: list[dict], pasta: Path,
           formato: str = "curto", inicios_partes: list[float] | None = None,
           aceitar_poucas: bool = False) -> Path:
    usar_formato(formato)
    total = duracao(audio) + CAUDA
    if formato == "longo":
        plano = _plano_longo(roteiro, inicios_partes, total)
        titulos = [(ini + 0.2, p["titulo"]) for p, ini in zip(roteiro["partes"], inicios_partes)][1:]
    else:
        plano = _plano_curto(roteiro, palavras, total)
        # gancho escrito na tela nos primeiros segundos: quem passa o dedo lê antes mesmo de ouvir
        gancho = str(roteiro.get("texto_capa") or "").strip()
        titulos = [(0.05, gancho)] if gancho else None

    print(f"🎬 Baixando clipes ({len(set(t for t, _ in plano))} temas, {len(plano)} cenas)...")
    comecar_video()
    _OVNI["do_caso"] = 0
    texto_todo = " " + " ".join([str(roteiro.get(k, "")) for k in ("titulo", "assunto", "roteiro")]).lower() + " "
    ovni = not roteiro.get("fonte") and any(p in texto_todo for p in OVNI_TEMA)  # com fonte, as fotos já são do caso
    assunto = str(roteiro.get("assunto") or roteiro.get("titulo") or "")
    if ovni and formato != "longo":  # abre com o OVNI de verdade: é o que segura o dedo nos 2 primeiros segundos
        plano = [("ovni:" + assunto, plano[0][1])] + plano[1:]
    clipes = baixar_clipes([t for t, _ in plano], pasta, so_reais=bool(roteiro.get("so_fotos_reais")), ovni=ovni,
                           assunto=assunto)
    if formato != "longo":  # olha cada imagem de verdade; a que não combina sai (a cena vizinha ocupa o lugar)
        _tirar_imagens_que_nao_combinam(plano, clipes, palavras, assunto, pasta)
    plano = _sem_buracos(plano, clipes, sem_repetir=formato != "longo")
    if formato != "longo":
        diferentes = _imagens_diferentes(clipes)
        print(f"   🖼️  {diferentes} imagens diferentes")
        if diferentes < MIN_IMAGENS_CURTO and not aceitar_poucas:
            raise PoucasImagens(diferentes)
        if ovni and _OVNI["do_caso"] < MIN_OVNI_DO_CASO and not aceitar_poucas:
            print(f"   ⛔ só {_OVNI['do_caso']} fotos/vídeos reais DESTE caso de OVNI (mínimo {MIN_OVNI_DO_CASO}): "
                  "o resto seria OVNI de outro lugar")
            raise PoucasImagens(_OVNI["do_caso"])

    if roteiro.get("ranking") and formato != "longo":
        plano = _plano_ranking(roteiro, palavras, total, clipes)

    print("✂️  Preparando cenas...")
    lista = pasta / "cenas.txt"
    vezes: dict[str, int] = {}
    with open(lista, "w") as f:
        for i, (termo, seg) in enumerate(plano):
            uso = vezes.get(termo, 0)
            vezes[termo] = uso + 1
            cena = pasta / f"cena_{i}.mp4"
            # quando o mesmo clipe se repete, começa de outro ponto dele
            _preparar_cena(clipes.get(termo), seg, cena, inicio_clipe=uso * 3.0)
            f.write(f"file '{cena.name}'\n")
            if formato == "longo" and (i + 1) % 10 == 0:
                print(f"   {i + 1}/{len(plano)} cenas prontas")

    print("📝 Criando legendas...")
    legendas = pasta / "legendas.ass"
    ranking = None
    if roteiro.get("ranking") and formato != "longo":
        ranking = {"titulo": roteiro["titulo_tela"], "itens": [
            (ini, m["posicao"], m["nome"]) for ini, m in zip(_inicio_dos_itens(roteiro, palavras), roteiro["ranking"])]}
        titulos = None
    criar_legendas(palavras, legendas, titulos, ranking)

    print("🎧 Juntando tudo...")
    final = pasta / "video_final.mp4"
    musicas = sorted(config.PASTA_MUSICA.glob("*.mp3"))
    volume_musica = config.VOLUME_MUSICA
    if roteiro.get("musica") in TRILHAS:  # trilha de clima pedida no tema (perigo, psicodélica...)
        trilha = TRILHAS[roteiro["musica"]](pasta / f"trilha_{roteiro['musica']}.mp3", total + 2)
        if trilha:
            musicas, volume_musica = [trilha], max(config.VOLUME_MUSICA, 0.22)
    if not musicas:  # sem trilha pedida: trilha própria (sem direito autoral) escolhida pelo assunto do vídeo
        estilo = _estilo_musica(roteiro)
        trilha = TRILHAS[estilo](pasta / f"trilha_{estilo}.mp3", total + 2) or _trilha_curiosidade(
            pasta / "trilha_fundo.mp3", total + 2)
        if trilha:
            musicas, volume_musica = [trilha], max(config.VOLUME_MUSICA, 0.18)
    entradas = ["-f", "concat", "-safe", "0", "-i", lista, "-i", audio]
    if musicas:
        entradas += ["-stream_loop", "-1", "-i", random.choice(musicas)]
        audio_filtro = (
            f"[1:a]apad=pad_dur={CAUDA}[voz];"
            f"[2:a]volume={volume_musica},afade=t=out:st={total - 1.5:.2f}:d=1.5[mus];"
            "[voz][mus]amix=inputs=2:duration=first:normalize=0[a0]"
        )
    else:
        audio_filtro = f"[1:a]apad=pad_dur={CAUDA}[a0]"
    # volume no padrão das redes (~-14 LUFS) com ganho FIXO (medido antes) + limitador suave:
    # o loudnorm dinâmico ficava subindo/abaixando o som e "cortava" o começo das frases.
    ganho = _ganho_para(audio, alvo=-14.0)
    audio_filtro += (f";[a0]volume={ganho:.1f}dB,alimiter=limit=0.89:attack=5:release=80:level=false,"
                     "aformat=sample_rates=48000:channel_layouts=stereo[a]")

    legendas_esc = str(legendas).replace("\\", "/").replace(":", "\\:")
    fontes_esc = str(config.PASTA_FONTES).replace("\\", "/").replace(":", "\\:")
    _ffmpeg(
        *entradas,
        "-filter_complex",
        f"[0:v]ass='{legendas_esc}':fontsdir='{fontes_esc}'[v];{audio_filtro}",
        "-map", "[v]", "-map", "[a]",
        "-t", f"{total:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21" if formato == "longo" else "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        final,
    )
    return final


# ───────────────────────── thumbnail (capa) ─────────────────────────
# o serviço grátis de imagens às vezes fica lotado: para não atrasar o horário do vídeo,
# depois de 2 falhas seguidas (ou 8 minutos gastos) as cenas usam fotos reais / banco de vídeo
_IA = {"inicio": None, "falhas_seguidas": 0}
LIMITE_IA_SEGUNDOS = 8 * 60


def _imagem_ia(prompt: str, destino: Path, rapido: bool = False) -> bool:
    """Gera uma imagem do tema com IA grátis (Pollinations, sem chave). False se falhar."""
    from urllib.parse import quote
    if rapido:
        _IA["inicio"] = _IA["inicio"] or time.time()
        if _IA["falhas_seguidas"] >= 2 or time.time() - _IA["inicio"] > LIMITE_IA_SEGUNDOS:
            return False  # serviço lotado hoje: não espera mais
    estilo = ("cinematic YouTube thumbnail background, dramatic lighting, high contrast, vivid colors, "
              "sharp focus, mysterious atmosphere, no text, no letters, no watermark")
    if rapido:  # imagem de cena do vídeo (não é capa)
        estilo = "photorealistic, cinematic lighting, high detail, no text, no letters, no watermark"
    larg, alt = (1080, 1920) if (rapido and P["orientacao"] == "portrait") else (1280, 720)
    url = (f"https://image.pollinations.ai/prompt/{quote(prompt + ', ' + estilo)}"
           f"?width={larg}&height={alt}&nologo=true&enhance=true&seed={random.randint(1, 99999)}")
    cab = {"User-Agent": "Mozilla/5.0 (AutoVideo; +https://github.com)", "Accept": "image/*"}
    for tentativa in range(2 if rapido else 4):
        try:
            r = requests.get(url + ("&referrer=autovideo" if tentativa % 2 else ""), headers=cab,
                             timeout=60 if rapido else 150)
            tipo = r.headers.get("content-type", "")
            if r.ok and tipo.startswith("image"):
                destino.write_bytes(r.content)
                _normalizar_foto(destino)
                _IA["falhas_seguidas"] = 0
                return True
            print(f"   imagem IA: tentativa {tentativa + 1} → {r.status_code} (servidor ocupado)")
            if r.status_code in (402, 429):
                time.sleep(10 if rapido else 25)  # limite de pedidos do serviço grátis: espera a fila andar
        except Exception as erro:
            print(f"   imagem IA: tentativa {tentativa + 1} falhou ({erro})")
        time.sleep(4 if rapido else 8)
    if rapido:
        _IA["falhas_seguidas"] += 1
        if _IA["falhas_seguidas"] == 2:
            print("::warning title=Imagens de IA::serviço de imagens lotado; as próximas cenas usam fotos reais e banco de vídeo.")
    if not rapido:
        print("::warning title=Capa::A IA de imagem não respondeu; usei uma cena do vídeo.")
    return False


def criar_capa(video_mp4: Path, titulo: str, destino: Path, prompt_ia: str | None = None) -> Path:
    """Capa 1280x720 para o YouTube: imagem do tema feita por IA (ou um quadro do vídeo)
    + frase curta e grande, no estilo das capas que mais recebem cliques."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFont

    fundo = destino.with_suffix(".fundo.jpg")
    usou_ia = bool(prompt_ia) and _imagem_ia(prompt_ia, fundo)
    if usou_ia:
        img = Image.open(fundo).convert("RGB")
        w, h = img.size  # amplia ~7% e corta: some a marca d'água do canto
        img = img.resize((int(w * 1.07), int(h * 1.07)), Image.LANCZOS)
        img = img.crop((0, 0, w, h)).resize((1280, 720), Image.LANCZOS)
        img = ImageEnhance.Contrast(img).enhance(1.12)
        print("   🖼️  capa criada com imagem de IA")
    else:
        # cena do vídeo sem a faixa de legenda (corta a parte de baixo, onde ela fica)
        _ffmpeg("-ss", f"{duracao(video_mp4) * 0.3:.1f}", "-i", video_mp4, "-frames:v", "1",
                "-vf", "crop=iw:ih*0.74:0:0,scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720", fundo)
        img = Image.open(fundo).convert("RGB")

    # escurece o lado esquerdo (onde vai o texto) com um degradê
    sombra = Image.new("L", (1280, 720))
    ds = ImageDraw.Draw(sombra)
    for x in range(1280):
        ds.line([(x, 0), (x, 720)], fill=int(215 * max(0.0, 1 - x / 900) ** 1.3))
    img = Image.composite(Image.new("RGB", (1280, 720), (0, 0, 0)), img, sombra)
    d = ImageDraw.Draw(img)
    fonte_arq = str(config.PASTA_FONTES / "Poppins-Bold.ttf")

    palavras = titulo.upper().split()
    tamanho = 150
    while True:  # até 3 linhas na metade esquerda
        fonte = ImageFont.truetype(fonte_arq, tamanho)
        linhas, atual = [], ""
        for p in palavras:
            teste = f"{atual} {p}".strip()
            if d.textlength(teste, font=fonte) <= 760:
                atual = teste
            else:
                if atual:
                    linhas.append(atual)
                atual = p
        linhas.append(atual)
        if (len(linhas) <= 3 and max(d.textlength(l, font=fonte) for l in linhas) <= 800) or tamanho <= 64:
            break
        tamanho -= 8

    altura_linha = int(tamanho * 1.08)
    y = (720 - altura_linha * len(linhas)) // 2
    for n, linha in enumerate(linhas):
        cor = "#FFE500" if n == len(linhas) - 1 else "#FFFFFF"  # última linha em amarelo
        d.text((56, y), linha, font=fonte, fill=cor, stroke_width=max(5, tamanho // 12), stroke_fill="#000000")
        y += altura_linha
    # faixa vermelha fina embaixo do texto
    d.rectangle((60, y + 22, 60 + 220, y + 36), fill="#FF1E1E")
    img.save(destino, "JPEG", quality=92)
    fundo.unlink(missing_ok=True)
    return destino


# ───────────────────────── Short de chamada para o vídeo longo ─────────────────────────
def _quebrar(d, texto, fonte, largura_max):
    linhas, atual = [], ""
    for p in texto.split():
        teste = f"{atual} {p}".strip()
        if d.textlength(teste, font=fonte) <= largura_max:
            atual = teste
        else:
            if atual:
                linhas.append(atual)
            atual = p
    if atual:
        linhas.append(atual)
    return linhas


def criar_chamada(video_longo: Path, titulo: str, destino: Path, segundos: float = 58.0,
                  inicio: float = 0.0) -> Path:
    """Short vertical (1080x1920) com o começo do vídeo longo + faixas
    "VÍDEO COMPLETO NO CANAL", para levar o público do Shorts até o vídeo longo."""
    from PIL import Image, ImageDraw, ImageFont

    total = duracao(video_longo)
    segundos = max(10.0, min(segundos, total - inicio))
    fonte_arq = str(config.PASTA_FONTES / "Poppins-Bold.ttf")

    # camada transparente com os textos (desenhada no Pillow, não depende do drawtext do FFmpeg)
    cam = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    d = ImageDraw.Draw(cam)
    tam = 84
    while True:
        f = ImageFont.truetype(fonte_arq, tam)
        linhas = _quebrar(d, titulo.upper(), f, 980)
        if len(linhas) <= 4 or tam <= 52:
            break
        tam -= 6
    alt = int(tam * 1.15)
    y = 610 - alt * len(linhas)  # o vídeo começa em y=656
    for n, linha in enumerate(linhas):
        largura = d.textlength(linha, font=f)
        d.text(((1080 - largura) / 2, y), linha, font=f, fill="#FFE500" if n == 0 else "#FFFFFF",
               stroke_width=max(4, tam // 12), stroke_fill="#000000")
        y += alt

    # faixa de baixo
    d.rounded_rectangle((90, 1360, 990, 1530), radius=36, fill=(255, 0, 0, 235))
    f2 = ImageFont.truetype(fonte_arq, 54)
    t2 = "ASSISTA O VÍDEO COMPLETO"
    for texto, fonte, yy in ((t2, f2, 1378), ("NO CANAL  •  LINK NA DESCRIÇÃO", ImageFont.truetype(fonte_arq, 40), 1458)):
        largura = d.textlength(texto, font=fonte)
        d.text(((1080 - largura) / 2, yy), texto, font=fonte, fill="#FFFFFF")
    camada = destino.with_suffix(".camada.png")
    cam.save(camada)

    fade = max(0.0, segundos - 1.2)
    _ffmpeg(
        "-ss", f"{inicio:.2f}", "-t", f"{segundos:.2f}", "-i", video_longo, "-i", camada,
        "-filter_complex",
        "[0:v]split[a][b];"
        "[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=24:2,eq=brightness=-0.18[fundo];"
        "[b]scale=1080:-2[frente];"
        "[fundo][frente]overlay=0:656[base];"
        f"[base][1:v]overlay=0:0,fade=t=out:st={fade:.2f}:d=1.2,format=yuv420p[v];"
        f"[0:a]afade=t=out:st={fade:.2f}:d=1.2[aud]",
        "-map", "[v]", "-map", "[aud]", "-r", str(FPS),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart", destino,
    )
    camada.unlink(missing_ok=True)
    return destino
