"""Pauta do canal: o que entra, o que fica de fora, o que é repetido e em que dia sai ranking.

Regras combinadas em 01/01/2027:
  • 1 Short automático por dia, só de CURIOSIDADES (animais, lugares, história e mistérios);
  • política, saúde, economia, crime e morte ficam de fora do automático (pedido feito à mão continua livre);
  • nenhum assunto volta antes de 30 dias;
  • terça e sexta saem em formato de ranking.
"""
import json
import re
import unicodedata
from datetime import date, datetime, timedelta

import config

DIAS_SEM_REPETIR = 30
DIAS_DE_RANKING = (1, 4)  # 0 = segunda ... 1 = terça, 4 = sexta

NICHO_CATEGORIAS = [  # uma por dia, em rodízio
    "ANIMAIS: um animal real (diga a espécie) com uma habilidade ou comportamento inacreditável comprovado pela ciência",
    "LUGARES: um lugar real do mundo, com nome e país, que é proibido, abandonado ou geologicamente estranho, e por quê",
    "HISTÓRIA: um episódio histórico curioso e bem documentado, com pessoa, lugar e data",
    "MISTÉRIOS: um mistério real e documentado (lugar assombrado, objeto intrigante ou caso de OVNI investigado)",
    "LUGARES: um lugar real e surpreendente do Brasil, com cidade e estado",
    "ANIMAIS: uma criatura real do fundo do mar que parece de outro planeta (diga a espécie)",
    "HISTÓRIA: uma construção antiga que intriga engenheiros, com nome, país e época",
]

RANKINGS = [
    "lugares do mundo onde é proibido entrar", "animais com superpoderes reais",
    "cidades abandonadas que ainda existem", "criaturas mais estranhas do fundo do mar",
    "ilhas mais isoladas e misteriosas do mundo", "construções antigas que ainda intrigam engenheiros",
    "animais mais resistentes do planeta", "lugares do Brasil que parecem de outro planeta",
    "hotéis e castelos com fama de assombrados", "animais que quase ninguém sabe que existem",
    "lagos mais estranhos do mundo", "desertos mais surpreendentes do planeta",
    "cavernas mais impressionantes do mundo", "objetos históricos que intrigam os pesquisadores",
    "aves mais inacreditáveis da natureza", "vulcões mais curiosos do mundo",
]

_POLITICA = (r"\b(lula|bolsonaro|trump|putin|biden|moro|mendon[çc]a|senad\w+|deputad\w+|vereador\w*|ministr\w+|minist[ée]rios?|"
             r"congresso|stf|tse|elei[çc]\w+|governador\w*|prefeit\w+|partido|pol[íi]tic\w+|planalto|impeachment|"
             r"diplomac\w+|diplom[áa]tic\w+|taiwan|ot\s?an|san[çc][õo]es|tarifa\w*)\b")
_OUTROS = (r"\b(vacina\w*|rem[ée]dio\w*|tratamento\w*|c[âa]ncer|anvisa|mpox|covid|dengue|pandemia|infla[çc][ãa]o|"
           r"imposto\w*|sal[áa]rio\w*|d[óo]lar|futebol|goleiro|jogador\w*|campeonato|novela|bbb|ataque\w*|guerra)\b")


def politica(*textos) -> bool:
    return bool(re.search(_POLITICA, " ".join(str(t or "") for t in textos), re.I))


def fora_do_canal(*textos) -> bool:
    """Assunto do dia que não é curiosidade: política, saúde, economia, futebol, guerra."""
    return politica(*textos) or bool(re.search(_OUTROS, " ".join(str(t or "") for t in textos), re.I))


# ───────────────────────── não repetir assunto ─────────────────────────
_GENERICAS = set("""a ao aos as com como da das de do dos e em entre era esta este foi mais na nas no nos o os ou para pela
pelo pelos por porque qual quando que quem se sem ser seu sobre sua um uma
animal animais incriveis incrivel habilidade habilidades inacreditavel inacreditaveis comprovada comprovadas cientifica
cientificas ciencia extraordinarias lugar lugares misterio misterios misterioso misteriosos misteriosa real reais
mundo mundial brasil brasileiro brasileira terra planeta caso casos historia historico historica fato fatos sabe
revela revelou revelado verdade enigma detalhe plano segredo estranho estranha estranhos surpreendente motivo explica
explicacao explicou ninguem nunca ainda tudo todo todos ate agora hoje ontem anos ano virada criatura criaturas fundo
cidade cidades grande grandes humano humana pode poderia aconteceria acontece mudou nova novo antiga antigo avistamento
avistamentos objeto objetos voador ovni ovnis ufo ataque ataques eua estados unidos governo evidencias estudos ranking
quase voce mais cinco investigado investigados documentado parece outro norte leste oeste casa ilha castelo hotel
mar lago deserto caverna construcao templo peixe ave que top seculo sobreviver natureza descoberta descobertas morte vida monitorado monitorados familia especie""".split())


def _chaves(texto: str) -> set[str]:
    t = unicodedata.normalize("NFKD", str(texto).lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    saida = set()
    for p in re.findall(r"[a-z]{4,}", t):
        curta = p[:-1] if p.endswith("s") else p
        if p not in _GENERICAS and curta not in _GENERICAS:
            saida.add(curta)
    return saida


def _nomes(texto: str) -> set[str]:
    """Nomes próprios do texto (Cuba, Nimitz, Amityville): um só em comum já é o mesmo assunto."""
    palavras = re.findall(r"[^\W\d_]{4,}", str(texto))
    return set().union(*(_chaves(p) for p in palavras[1:] if p[0].isupper() and not p.isupper())) if palavras else set()


def repetido(assunto: str, recentes: list[str]) -> str | None:
    """Devolve o assunto recente igual ou muito parecido, se houver."""
    novo, nomes = _chaves(assunto), _nomes(assunto)
    if not novo:  # "animais com habilidades incríveis": não diz QUAL, e acaba saindo toda semana
        return "assunto genérico demais (diga o nome do animal, do lugar ou do caso)"
    for antigo in reversed(recentes):
        velho = _chaves(antigo)
        comum = novo & velho
        if comum & (nomes | _nomes(antigo)) or (len(comum) >= 2 and len(comum) * 2 >= min(len(novo), len(velho))):
            return antigo
    return None


def recentes(dias: int = DIAS_SEM_REPETIR) -> list[str]:
    """Assuntos dos vídeos feitos nos últimos 30 dias (lidos do painel, que tem as datas)."""
    try:
        videos = json.loads((config.PASTA / "docs" / "videos.json").read_text(encoding="utf-8"))
    except Exception:
        return []
    limite = (datetime.now() - timedelta(days=dias)).date().isoformat()
    return [str(v.get("assunto") or v.get("titulo") or "") for v in videos
            if str(v.get("data", "")) >= limite and not v.get("chamada_de")]


# ───────────────────────── tema do dia ─────────────────────────
def dia_de_ranking(hoje: date | None = None) -> bool:
    return (hoje or date.today()).weekday() in DIAS_DE_RANKING


def ranking_do_dia(hoje: date | None = None) -> str:
    hoje = hoje or date.today()
    n = hoje.toordinal() // 7 * len(DIAS_DE_RANKING) + sum(d < hoje.weekday() for d in DIAS_DE_RANKING)
    return RANKINGS[n % len(RANKINGS)]


def tema_do_dia(deslocamento: int = 0) -> str:
    categoria = NICHO_CATEGORIAS[(date.today().toordinal() + deslocamento) % len(NICHO_CATEGORIAS)]
    return (f"Escolha UM caso real, específico e documentado desta categoria: {categoria}. "
            "Um assunto só no vídeo inteiro. Precisa dar MUITA vontade de ver o final e ter fotos reais livres. "
            "Nada de política, saúde, crime ou morte recente.")


def temas_reserva() -> list[str]:
    """Três categorias diferentes da de hoje, para quando o tema não tem boas imagens."""
    return [tema_do_dia(n) for n in (1, 2, 3)]
