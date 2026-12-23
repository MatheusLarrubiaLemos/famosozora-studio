# Texto do pedido de cortes numa resposta so: o de copiar e colar (texto_pedido) e o da ponte de automacao, com a
# transcricao junto e o formato completo do cortes.json (pedido_automatico). O botao "Escolher os cortes" nao usa mais
# este: ele faz a escolha em passos (cortes_com_claude.gerar_cortes), com a mesma regua.
# Sem numero fixo de Shorts: so os cortes que valem a pena (pode ser 0). Cada corte traz os pontos de cada criterio, a
# prova, clima, motivo e, se houver efeitos na pasta, as sugestoes de efeitos sonoros (so as categorias com arquivo).
from pathlib import Path

from nucleo.comum import com_ingles
from shorts import duracao as tamanho
from shorts.cortes import CLIMAS, VERSAO, maximo_de_shorts

# a regra do gancho (campo "abertura"), igual em todos os pedidos
GANCHO = (
    "Quase sempre null: o corte abre direto na ação. Só use quando o começo do corte é calmo e existe, antes da virada, "
    "um pedaço de 1 a 2,5 segundos que deixa a pergunta no ar (a mira, o pulo, o \"confia em mim\"). Ele passa antes do "
    "corte e NUNCA mostra a virada, a risada nem o resultado: acaba antes dela."
)
MAXIMOS = {"virada": 25, "entende": 20, "prende": 20, "reacao": 20, "celular": 15}  # somam 100


def texto_sons(categorias: list, maximo_efeitos: int) -> str:
    """Parte do pedido sobre efeitos sonoros e troca de musica. So oferece as categorias que tem arquivo."""
    troca = (
        "  Pode sugerir trocar a música num momento-chave (ex.: virada épica): "
        '{"tempo": "...", "tipo": "musica", "clima": "epico", "motivo": "virada"} (no máximo 1 por Short).\n'
    )
    if not categorias or maximo_efeitos <= 0:
        return '- "sons" (opcional): não há efeitos sonoros na pasta, então nenhum efeito.\n' + troca
    return (
        f'- "sons" (opcional): efeitos sonoros. Categorias disponíveis: {", ".join(categorias)}. '
        'Formato: [{"tempo": "00:12:15.4", "categoria": "impacto", "motivo": "tomou o soco"}] '
        "(tempo do vídeo original, como inicio e fim).\n"
        "  Regras: efeito só quando combina com o momento; nada de som em todo segundo (o canal não quer cara de "
        f"edição frenética); no máximo {maximo_efeitos} por Short; nunca em cima de uma fala. "
        "Na maioria dos cortes, 0 ou 1 efeito basta.\n" + troca
    )


def texto_pedido(nome: str, pasta: Path, diretrizes: Path, cfg: dict, categorias: list | None = None) -> str:
    return (
        f'Claude, escolhe os cortes do projeto "{nome}".\n'
        f"Pasta: {pasta}\n"
        f"Siga as DIRETRIZES DO CANAL ({diretrizes}). Resumo:\n"
        + regras(cfg, categorias)
        + texto_duracao(cfg)
        + "Salva o cortes.json na pasta."
    )


def regras(cfg: dict, categorias: list | None = None) -> str:
    """As regras dos cortes (iguais no pedido de copiar e colar e no da ponte)."""
    maximo = maximo_de_shorts(cfg)
    try:
        maximo_efeitos = max(0, int(cfg.get("maximo_efeitos", 3)))
    except (TypeError, ValueError):
        maximo_efeitos = 3
    linha = f"{float(cfg.get('shorts_nota_minima', 65)):g}"
    explicacao = f"{float(cfg.get('shorts_explicacao_maxima', 15)):g}"
    teto = f"- No máximo {maximo} cortes (é só um teto, não uma meta: se só 2 forem bons, mande 2).\n" if maximo else ""
    return (
        "- O vídeo é a versão bruta da live: escolha momentos em que estou JOGANDO "
        "(nada de espera, menu, intro ou papo fora do jogo).\n"
        "- Quem vai ver nunca viu o canal e decide em 2 segundos se fica. O Short apresenta, o vídeo longo aprofunda: "
        "cada corte se entende sozinho, com começo, meio e fim, sem picotar.\n"
        "- A reação vale mais que o lance: risada de verdade, grito, susto, raiva, \"não acredito\".\n"
        "- Título honesto e chamativo, só sobre o que acontece no corte (sem mentir). "
        "NÃO coloque o nome do vídeo, da live, do episódio nem do canal no título (nem no fim, nem depois de "
        '" - ", " | " ou entre parênteses): o título é só a frase do momento.\n'
        "- Falas naturais: palavrão fica na fala e na legenda, mas palavrão forte não entra no título nem no texto da tela. "
        "De 2 a 4 hashtags do jogo ou do assunto (nada de #shorts, #gaming ou #viral); o conteúdo é que vende.\n"
        + ("- Inclua também título e descrição em inglês (youtube_titulo_en, youtube_descricao_en).\n"
           if com_ingles(cfg) else "- Tudo em português (o canal não publica tradução em inglês).\n")
        + "QUANTOS CORTES: gere só os cortes que valem a pena: chamativos e/ou engraçados. "
        'Pode ser 0, 3 ou 15. Qualidade acima de quantidade. Se nada prestar, salve "cortes": [].\n'
        f"{teto}"
        'NOTA: depois de achar os trechos, dê os "pontos" de cada um, com a mesma régua para todos (quase tudo numa live é '
        "comum: ponto baixo é o normal):\n"
        "- virada (0 a 25): tem uma piada, um susto ou uma reviravolta clara dentro do corte?\n"
        "- entende (0 a 20): quem nunca viu o canal nem o jogo entende sozinho?\n"
        "- prende (0 a 20): os 2 primeiros segundos já são problema, perigo, absurdo ou pergunta?\n"
        "- reacao (0 a 20): a reação é de verdade, não de apresentador?\n"
        "- celular (0 a 15): dá para entender numa tela pequena, sem ler mapa, menu ou letra miúda?\n"
        f'"nota100" é a soma e "nota" é ela dividida por 10. Menos de {linha} não vira corte: nunca baixe a régua para ter '
        "algum.\n"
        f"NÃO ENTRA, seja qual for a nota: precisa de mais de {explicacao} segundos de explicação; piada que só quem "
        "acompanha o canal entende; lance em que o resultado não aparece; mapa ou menu que não dá para ler; zoação que "
        "humilha uma pessoa de verdade; trecho que já virou Short.\n"
        "Em cada corte, além do que já vai:\n"
        '- "prova": a frase exata em que a piada ou a virada acontece, copiada da transcrição letra por letra; "virada": o '
        "segundo dela;\n"
        f'- "abertura": o gancho, ou null. {GANCHO}\n'
        '- "texto_tela": de 3 a 7 palavras que aparecem nos primeiros 2 a 3 segundos. Dá o contexto ou cria a expectativa e '
        "NÃO conta o que acontece;\n"
        '- "enquadramento": "reacao" (câmera em cima e jogo embaixo: a graça está na reação), "jogo" (jogo em tela cheia) '
        'ou "" (tanto faz);\n'
        f'- "clima": um de {" | ".join(CLIMAS)} (escolhe a música de fundo);\n'
        '- "motivo": 1 frase dizendo por que o trecho prende;\n'
        f"{texto_sons(categorias or [], maximo_efeitos)}"
        f'Use "versao": {VERSAO} no arquivo.\n'
        "Legenda corrigida e textos pro YouTube (por enquanto só publico no YouTube): youtube_titulo (até 100 "
        "caracteres), youtube_descricao (use {link} onde vai o link do vídeo completo) e tags. "
    )


FORMATO = """{
  "versao": 4,
  "correcoes": {"palavra que o Whisper errou": "palavra certa"},
  "cortes": [
    {
      "inicio": "00:12:03.5",
      "fim": "00:12:38.0",
      "titulo": "título curto, sem o nome do vídeo (vira o nome do arquivo e aparece no topo do Short)",
      "abertura": null,
      "texto_tela": "de 3 a 7 palavras",
      "legenda": "o que é falado no corte, corrigido e fiel à fala; [[assim]] na palavra que você não tem certeza",
      "youtube_titulo": "até 100 caracteres, sem o nome do vídeo no final",
      "youtube_descricao": "1 ou 2 frases + ▶ Vídeo completo: {link} + 2 a 4 hashtags do jogo",
      "tags": ["...", "..."],
      "youtube_titulo_en": "...",
      "youtube_descricao_en": "...",
      "clima": "engracado",
      "motivo": "por que o trecho prende",
      "pontos": {"virada": 20, "entende": 16, "prende": 14, "reacao": 17, "celular": 12},
      "nota100": 79,
      "nota": 7.9,
      "prova": "a frase exata da virada",
      "virada": "00:12:33.4",
      "enquadramento": "reacao",
      "sons": []
    }
  ]
}"""


def formato(cfg: dict) -> str:
    """O FORMATO do cortes.json; sem os campos em ingles quando a traducao esta desligada (config "traducao_ingles")."""
    if com_ingles(cfg):
        return FORMATO
    return "".join(linha for linha in FORMATO.splitlines(keepends=True) if "_en\"" not in linha)


def texto_duracao(cfg: dict) -> str:
    """Parte do pedido sobre o tamanho do corte (o Short pronto tem um maximo; shorts/duracao.py)."""
    maxima = tamanho.duracao_maxima(cfg)
    ideal, acelerado = (int(x) for x in tamanho.limites_do_corte(cfg))  # para baixo: assim cabe de verdade
    final = f"{tamanho.duracao_do_final(cfg):g}".replace(".", ",")
    vel = f"{tamanho.velocidade_maxima(cfg):g}".replace(".", ",")
    texto = (
        f"- TAMANHO: o Short pronto (gancho + corte + final de {final} s) tem no MÁXIMO "
        f"{maxima:.0f} segundos. Então cada corte tem de 15 a {ideal} segundos. Corte bem enxuto: comece "
        "direto na ação (sem aquecimento nem explicação antes) e termine logo depois do ponto alto ou da risada.\n"
    )
    if acelerado > ideal + 1:
        texto += (
            f"  Só se o momento for muito bom e não der para encurtar sem estragar, o corte pode ir até "
            f"{acelerado} s: o Studio acelera o Short (até {vel}x) para caber.\n"
        )
    return texto


def pedido_automatico(nome: str, cfg: dict, categorias: list, diretrizes: str, transcricao: str,
                      parte: int = 1, total: int = 1, intervalo=("", "")) -> str:  # fmt: skip
    """Pedido completo numa resposta so: regras, diretrizes do canal, formato e a transcricao (ou uma parte)."""
    sobre_parte = ""
    if total > 1:
        sobre_parte = (f"\nATENÇÃO: a live é longa e veio dividida. Esta é a PARTE {parte} de {total} "
                       f"(de {intervalo[0]} a {intervalo[1]}). Escolha cortes só desta parte; as outras partes vão "
                       "em outros pedidos. Os tempos são do vídeo inteiro.\n")  # fmt: skip
    return (
        f'Você vai escolher os cortes (Shorts) da live "{nome}" do canal FamosoZora.\n'
        "Regras:\n"
        + regras(cfg, categorias)
        + "\n"
        + texto_duracao(cfg)
        + "- Todo corte começa e termina em fim de frase: de 3 a 10 segundos antes de a situação esquentar até logo "
        "depois da reação (nunca corte uma risada no meio).\n"
        "- Tempos no formato HH:MM:SS.d, do vídeo original (os da transcrição).\n"
        + sobre_parte
        + "\n=== DIRETRIZES DO CANAL (no que discordar das regras acima, valem as de cima) ===\n"
        + diretrizes.strip()
        + "\n\n=== FORMATO DA RESPOSTA ===\n"
        "Responda SÓ com um JSON válido neste formato (sem texto antes ou depois, sem comentários):\n"
        + formato(cfg)
        + "\n\n=== TRANSCRIÇÃO ([início-fim] fala) ===\n"
        + transcricao
    )
