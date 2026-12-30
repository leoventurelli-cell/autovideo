"""Teste da busca de manchetes nos pedidos feitos à mão. Só escreve textos: não grava, não publica."""
import roteiro
import tendencias

PEDIDOS = [  # (pedido como chega do painel, o que se espera)
    ("morte do goleiro diogenes do santos na lancha em buzios ontem", "noticia"),
    ("calor extrem de um lado ciclone do outro. Dois Brasis agora no final de 2026", "noticia"),
    ("por que o mar é salgado", "igual"),
    ("prefeito de Xyzlândia do Norte inventou hoje a chuva de abacaxi", "recusa"),
    ("Teste. TÍTULO EXATO: Meu título NARRAÇÃO EXATA: Meu texto.", "igual"),
]


def main():
    falhas = 0
    for pedido, esperado in PEDIDOS:
        print(f"\n===== {pedido}  (espero: {esperado})", flush=True)
        try:
            tema = tendencias.contexto_do_pedido(pedido)
            obtido = "igual" if tema == pedido else "noticia"
        except tendencias.PedidoSemManchetes as erro:
            tema, obtido = None, "recusa"
            print(f"   {erro}")
        print(f"   RESULTADO: {obtido} {'OK' if obtido == esperado else 'DIFERENTE DO ESPERADO'}")
        falhas += obtido != esperado
        if obtido == "noticia":
            try:
                r = roteiro.textos_virais(roteiro.gerar(tema, []), "curto", tema)
                r = roteiro.revisar_noticia(r, tema)
                print(f"   TÍTULO: {r['titulo']}\n   NARRAÇÃO: {r['roteiro']}\n   DESCRIÇÃO: {r['descricao']}")
            except Exception as erro:
                falhas += 1
                print(f"   ROTEIRO FALHOU: {erro}")
    raise SystemExit(1 if falhas else 0)


if __name__ == "__main__":
    main()
