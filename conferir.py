"""Olha cada imagem escolhida e confere se ela combina com o que a narração diz naquele momento.

Usa a visão do Gemini (chave que o canal já tem); se ele não responder, tenta um modelo com visão do Groq.
Se nenhum responder, o vídeo segue como antes e fica um aviso no registro."""
import base64
import re
import subprocess
import time
from pathlib import Path

import requests

import config

PROMPT = """Você é editor de imagem de um canal de curiosidades. O vídeo é sobre: {assunto}

Recebeu {n} imagens, na ordem. Para cada uma, este é o trecho narrado enquanto ela aparece:
{trechos}

REPROVE a imagem se: mostra algo que não tem a ver com o vídeo nem com o trecho (ex.: casal sorrindo em vídeo de
tornado); mostra outro animal, outro lugar famoso ou outra coisa no lugar do que é citado; é logotipo, tela quase
vazia, texto ilegível; ou passa um clima oposto ao do assunto.
APROVE se mostra o assunto, o trecho ou um ambiente que combina com ele. Na dúvida entre as duas, aprove.

Responda SOMENTE com JSON: {{"reprovadas": [{{"imagem": 1, "motivo": "até 8 palavras"}}]}}"""


def _quadro(arquivo: Path, destino: Path) -> bytes | None:
    """Uma foto pequena da mídia (do meio, se for vídeo)."""
    foto = arquivo.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *([] if foto else ["-ss", "1.5"]), "-i", str(arquivo),
                        "-frames:v", "1", "-vf", "scale=448:448:force_original_aspect_ratio=decrease", str(destino)],
                       check=True, timeout=60)
        return destino.read_bytes()
    except Exception:
        return None


def _gemini(prompt: str, fotos: list[bytes]) -> dict:
    import roteiro
    partes = [{"text": prompt}]
    for i, f in enumerate(fotos, 1):
        partes += [{"text": f"Imagem {i}:"},
                   {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(f).decode()}}]
    erro = ""
    for modelo in dict.fromkeys([config.GEMINI_MODELO, "gemini-flash-latest", "gemini-flash-lite-latest"]):
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
                          headers={"x-goog-api-key": config.GEMINI_API_KEY}, timeout=120,
                          json={"contents": [{"parts": partes}],
                                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"}})
        if r.ok:
            print(f"   (imagens conferidas pelo modelo {modelo})")
            return roteiro._json_do_texto(r.json()["candidates"][0]["content"]["parts"][0]["text"])
        erro = f"{modelo}: {r.status_code} {r.text[:160]}"
        if "API key not valid" in r.text:
            raise RuntimeError("a chave GEMINI_API_KEY guardada no GitHub não é válida")
        print(f"   visão indisponível em {erro}")
    raise RuntimeError(erro)


def _groq(prompt: str, fotos: list[bytes]) -> dict:
    import roteiro
    cab = {"Authorization": f"Bearer {config.GROQ_API_KEY}"}
    ids = [m["id"] for m in requests.get(f"{roteiro.GROQ_URL}/models", headers=cab, timeout=30).json().get("data", [])]
    modelos = [i for i in ids if re.search(r"llama-4|vision|-vl|qwen3\.[5-9]", i, re.I)]
    reprovadas = []
    if not modelos:
        raise RuntimeError("Groq sem modelo de visão")
    print(f"   modelos de visão no Groq: {modelos}")
    linhas, erro = prompt, ""
    while modelos:
        try:
            reprovadas = _blocos_groq(modelos[0], cab, linhas, fotos)
            break
        except requests.HTTPError as e:
            erro = f"{modelos[0]}: {e.response.status_code} {e.response.text[:200]}"
            print(f"   visão indisponível em {erro}")
            modelos = modelos[1:]
    else:
        raise RuntimeError(erro)
    print(f"   (imagens conferidas pelo modelo {modelos[0]})")
    return {"reprovadas": reprovadas}


def _blocos_groq(modelo: str, cab: dict, linhas: str, fotos: list[bytes]) -> list:
    import roteiro
    reprovadas = []
    for ini in range(0, len(fotos), 3):  # o modelo aceita até 3 imagens por pedido
        conteudo = [{"type": "text", "text": linhas + f"\n\nAgora confira só as imagens {ini + 1} a "
                     f"{min(ini + 3, len(fotos))}, enviadas abaixo nessa ordem (use esses números)."}]
        conteudo += [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(f).decode()}}
                     for f in fotos[ini:ini + 3]]
        corpo = {"model": modelo, "messages": [{"role": "user", "content": conteudo}], "temperature": 0.1,
                 "max_completion_tokens": 400, "reasoning_effort": "none"}
        for _ in range(5):
            r = requests.post(f"{roteiro.GROQ_URL}/chat/completions", headers=cab, timeout=120, json=corpo)
            if r.status_code == 400 and "reasoning" in r.text and "reasoning_effort" in corpo:
                corpo.pop("reasoning_effort")
                corpo["max_completion_tokens"] = 900
            elif r.status_code == 429 and float(r.headers.get("retry-after") or 20) <= 70:
                time.sleep(float(r.headers.get("retry-after") or 20) + 1)  # limite por minuto: espera a vez
            else:
                break
        r.raise_for_status()
        reprovadas += roteiro._json_do_texto(r.json()["choices"][0]["message"]["content"]).get("reprovadas", [])
    return reprovadas


def reprovar(itens: list[tuple[str, Path, str]], assunto: str, pasta: Path) -> dict[str, str]:
    """itens = [(termo, arquivo, trecho narrado)]. Devolve {termo: motivo} das imagens que não combinam."""
    quadros = [(t, _quadro(a, pasta / f"quadro_{i}.jpg"), x) for i, (t, a, x) in enumerate(itens)]
    for q in pasta.glob("quadro_*.jpg"):
        q.unlink(missing_ok=True)
    quadros = [q for q in quadros if q[1]]
    if not quadros:
        return {}
    prompt = PROMPT.format(assunto=assunto, n=len(quadros),
                           trechos="\n".join(f'{i}. "{x}"' for i, (_, _, x) in enumerate(quadros, 1)))
    for nome, chave, usar in (("Gemini", config.GEMINI_API_KEY, _gemini), ("Groq", config.GROQ_API_KEY, _groq)):
        if not chave:
            continue
        try:
            saida = {}
            for x in usar(prompt, [f for _, f, _ in quadros]).get("reprovadas", []):
                n = int(x.get("imagem", 0))
                if 1 <= n <= len(quadros):
                    saida[quadros[n - 1][0]] = str(x.get("motivo", ""))
            return saida
        except Exception as erro:
            print(f"   ⚠️  {nome} não conferiu as imagens ({str(erro)[:200]})")
    print("::warning title=Imagens::Ninguém conseguiu conferir as imagens deste vídeo; vale olhar antes de divulgar.")
    return {}
