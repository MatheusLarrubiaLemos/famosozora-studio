# Base do programa: onde ficam as pastas, os ajustes e as configuracoes, mais pequenas funcoes de texto,
# tempo e arquivos .json usadas por todas as outras partes.
import json
import os
import re
import sys
import time
from pathlib import Path

FERRAMENTAS = Path(__file__).resolve().parent.parent  # pasta do codigo (GitHub: app; instalado: ferramentas)
PASTA_APP = FERRAMENTAS.parent  # raiz do programa (app instalado ou pasta do GitHub)
# O programa e os seus arquivos ficam SEPARADOS:
#   - programa: instalado pelo .exe (ou a pasta do GitHub, no modo desenvolvedor)
#   - pasta de trabalho: videos e projetos em producao (padrao: Documentos\FamosoZora). E DESCARTAVEL:
#     depois de postar, pode limpar. Por isso as configuracoes e as musicas NAO ficam nela.
APP_INSTALADO = (FERRAMENTAS / "APP_INSTALADO").exists()  # False = rodando da pasta do GitHub
PASTA_BIN = PASTA_APP / "bin"  # app: ffmpeg.exe e ffprobe.exe
PASTA_PADRAO = FERRAMENTAS / "padrao"  # configuracoes iniciais (config.json etc.)
DADOS_APP = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "FamosoZora Studio"
ARQ_AJUSTES = DADOS_APP / "ajustes.json"
# o "Juntar videos" anota aqui o caminho do ultimo video que juntou (o "Transcrever" abre nessa pasta)
REPO_URL = "https://github.com/MatheusLarrubiaLemos/famosozora-studio"


def ler_ajustes() -> dict:
    try:
        return json.loads(ARQ_AJUSTES.read_text(encoding="utf-8"))
    except Exception:
        return {}


def salvar_ajustes(mudancas: dict):
    """Grava os ajustes deste PC (pasta de trabalho, ultima tela...). Grava inteiro de uma vez (gravar_json):
    se o PC desligar no meio, o arquivo antigo fica inteiro (antes podia ficar pela metade e perder tudo)."""
    atual = ler_ajustes()
    atual.update(mudancas)
    DADOS_APP.mkdir(parents=True, exist_ok=True)
    gravar_json(ARQ_AJUSTES, atual)


def pasta_trabalho_padrao() -> Path:
    return Path.home() / "Documents" / "FamosoZora"


PASTA_CANAL = Path(ler_ajustes().get("pasta_trabalho") or pasta_trabalho_padrao())  # pasta de trabalho
PASTA_SHORTS = PASTA_CANAL / "shorts"
PASTA_VIDEOS = PASTA_CANAL / "videos"
PASTA_OUTRO = PASTA_CANAL / "outro"  # o outro (final padrao) dos videos longos: voce coloca o seu outro.mp4 aqui
PASTA_PUBLICAR = PASTA_CANAL / "publicar"  # pacotes de postagem (video, thumb e dados) que o Claude publica
PASTA_FILA = PASTA_CANAL / "configuracoes"  # fila de publicacao (fila_publicacao.json)
# Configuracoes e musicas:
#   - pasta do GitHub (modo desenvolvedor): app\padrao e musicas\. O que mudar ali vai para o GitHub
#     no Commit + Push e chega aos outros PCs.
#   - app instalado: %LOCALAPPDATA%\FamosoZora Studio\configuracoes, \musicas e \efeitos. Valem JUNTO
#     com as que vem dentro do app (as do GitHub).
PASTA_CONFIG = (DADOS_APP / "configuracoes") if APP_INSTALADO else PASTA_PADRAO
PASTA_MUSICAS_APP = PASTA_APP / "musicas"
PASTA_MUSICAS = (DADOS_APP / "musicas") if APP_INSTALADO else PASTA_MUSICAS_APP
PASTA_EFEITOS_APP = PASTA_APP / "efeitos"  # efeitos sonoros, por categoria (risada, impacto...)
PASTA_EFEITOS = (DADOS_APP / "efeitos") if APP_INSTALADO else PASTA_EFEITOS_APP
# Ligar o automatico e a pasta das gravacoes sao escolhas DESTE PC. No modo desenvolvedor o config.json vai para o GitHub (publico),
# entao elas ficam neste arquivo a parte, fora do repositorio. No app instalado, o config.json ja e so deste PC.
SO_DESTE_PC = ("automatico_ligado", "automatico_pasta", "automatico_papo_respondido", "automatico_tirar_papo",
               "automatico_corretor", "aprender_ligado", "aprender_aplicar", "aprender_testar",
               "serie_modo", "serie_modo_perguntado", "olhar_live", "aprender_series")  # fmt: skip
ARQ_DESTE_PC = DADOS_APP / "config_deste_pc.json"
ARQUIVOS_CONFIG = ("config.json", "vocabulario.txt", "correcoes.txt", "censura.txt")

if PASTA_BIN.exists():  # ffmpeg que vem junto com o app
    os.environ["PATH"] = str(PASTA_BIN) + os.pathsep + os.environ.get("PATH", "")


def preparar_pasta_trabalho():
    """Cria a pasta de trabalho (so as pastas de producao) e garante as configuracoes deste PC."""
    for p in (PASTA_SHORTS, PASTA_VIDEOS, PASTA_PUBLICAR):
        p.mkdir(parents=True, exist_ok=True)
    preparar_pasta_outro()
    preparar_configuracoes()
    from shorts.biblioteca import preparar_pastas  # aqui dentro: o modulo de audio tambem usa este arquivo

    preparar_pastas()  # subpastas de musica por clima e de efeitos, e as musicas soltas copiadas para geral


LEIA_ME_OUTRO = """PASTA DO OUTRO (final padrao dos videos longos)

Coloque aqui o seu outro: um video curto (ex.: outro.mp4) que entra no FINAL de todo video longo.
- Pode ter qualquer duracao. A "tela final" do YouTube (videos e botao de inscrever) fica nos ultimos
  segundos do video (no maximo 20 s).
- Pode ser de qualquer resolucao, FPS ou audio: o Studio converte na hora para combinar com o episodio.
- Se tiver mais de um video aqui, o Studio usa o primeiro em ordem alfabetica.
- Para um video nao ter o outro, desligue "Incluir outro" na revisao do video longo.
- Pasta vazia = o episodio sai sem outro (o Studio avisa).
"""


def preparar_pasta_outro():
    """Cria a pasta outro\\ com o LEIA-ME (sem mexer no que voce colocou la)."""
    PASTA_OUTRO.mkdir(parents=True, exist_ok=True)
    leia = PASTA_OUTRO / "LEIA-ME.txt"
    if not leia.exists():
        leia.write_text(LEIA_ME_OUTRO, encoding="utf-8")


# Os modelos do Whisper que a tela Configuracoes > Transcricao oferece para o processador
MODELOS_CPU = {"large-v3-turbo": "Melhor texto (large-v3-turbo)", "small": "Mais rápido (small)"}


def migrar_modelo_cpu():
    """1.19.4: o modelo do processador passou de "small" para "large-v3-turbo" (o small pulava trechos inteiros da
    fala). O config.json deste PC foi copiado do padrao antigo com "small": troca uma vez so, se a pessoa nunca
    escolheu o modelo na tela (escolheu = "modelo_cpu_escolhido")."""
    if ler_ajustes().get("migracao_modelo_cpu"):
        return
    arq = PASTA_CONFIG / "config.json"
    try:
        atual = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
    except Exception:
        return  # config com erro: nao mexe (o carregar_config ja avisa)
    if atual.get("modelo_cpu") == "small" and not atual.get("modelo_cpu_escolhido"):
        atual["modelo_cpu"] = "large-v3-turbo"
        gravar_json(arq, atual)
    salvar_ajustes({"migracao_modelo_cpu": "1.19.4"})


def preparar_configuracoes():
    """App instalado: cria a pasta de configuracoes deste PC, aproveitando as que ficavam na pasta de trabalho.
    No modo desenvolvedor nao faz nada: as configuracoes sao as da pasta do GitHub (app\\padrao)."""
    import shutil

    if not APP_INSTALADO:
        return
    PASTA_CONFIG.mkdir(parents=True, exist_ok=True)
    PASTA_MUSICAS.mkdir(parents=True, exist_ok=True)
    antigas = [PASTA_CANAL / "configuracoes", PASTA_SHORTS / "ferramentas"]  # ate a 1.2.0 / antes da 1.0
    for nome in ARQUIVOS_CONFIG:
        destino = PASTA_CONFIG / nome
        if destino.exists():
            continue
        origem = next((a / nome for a in antigas if (a / nome).exists()), None)
        if origem:
            shutil.copy2(origem, destino)
        elif nome == "config.json":
            shutil.copy2(PASTA_PADRAO / nome, destino)
        else:  # listas: as do programa ja valem; este arquivo e so para o que for acrescentado neste PC
            destino.write_text(
                "# Acrescente aqui o que vale so neste PC (um por linha).\n"
                "# O que vem com o programa (do GitHub) ja esta valendo e nao precisa repetir.\n",
                encoding="utf-8",
            )
    migrar_modelo_cpu()
    musicas_antigas = PASTA_SHORTS / "musicas"  # ate a 1.2.0 as musicas ficavam na pasta de trabalho
    if musicas_antigas.exists():
        do_app = {m.name.lower() for m in PASTA_MUSICAS_APP.glob("*")}
        for m in musicas_antigas.iterdir():
            if m.is_file() and m.name.lower() not in do_app and not (PASTA_MUSICAS / m.name).exists():
                shutil.copy2(m, PASTA_MUSICAS / m.name)


def mover_para_antigos(pasta: Path, arquivos) -> Path:
    """Move arquivos para <pasta>\\antigos\\<data e hora> (nada e apagado). Devolve a pasta criada."""
    import shutil
    from datetime import datetime

    destino = pasta / "antigos" / datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    destino.mkdir(parents=True, exist_ok=True)
    for f in arquivos:
        if Path(f).exists():
            shutil.move(str(f), str(destino / Path(f).name))
    return destino


EXTENSOES_VIDEO = {".mp4", ".mov", ".mkv", ".m4v", ".avi", ".ts", ".flv"}
EXTENSOES_AUDIO = {".mp3", ".m4a", ".wav", ".ogg", ".aac", ".flac"}
CANAL_URL = "https://www.youtube.com/@famosozora"
DISCORD_URL = "https://discord.gg/q2e38hchss"  # o convite do Discord do canal (publico)
# Marca na descricao do Short quando o video longo dele ainda nao tem link: se o longo vai na mesma publicacao, o Claude
# troca pelo link dele; senao o Studio troca pelo link do canal (publicacao/rascunhos.ligar_links_dos_shorts).
LINK_DO_LONGO = "[link do vídeo longo]"

PAUSAR = "--pausar" in sys.argv
if PAUSAR:
    sys.argv.remove("--pausar")


def carregar_config() -> dict:
    padrao = {
        # transcricao
        "idioma": "pt",
        "dispositivo": "auto",
        "modelo_gpu": "large-v3-turbo",
        "modelo_cpu": "large-v3-turbo",  # ate a 1.19.3 era "small" (mais rapido, mas pulava trechos da fala)
        "whisper_threads": 0,  # threads do Whisper no processador; 0 = automatico (um por nucleo fisico)
        "modelo_precisao": "large-v3",
        "retranscrever_cortes": "auto",
        # layout
        "layout": "camera",
        "altura_camera": 600,
        "camera_area": None,
        "gameplay_area": None,
        # legenda
        "palavras_por_legenda": 3,
        "legenda_palavra_maior": False,  # a palavra falada cresce um pouco (ate a 1.11.3 era sempre)
        "legenda_maiuscula": True,
        "fonte": "Arial Black",
        "tamanho_legenda": 96,
        "borda_legenda": 4,
        "posicao_legenda": 520,
        "cor_por_falante": True,
        "sensibilidade_falantes": 0.9,
        "mostrar_titulo": True,
        "tamanho_titulo": 64,
        # gancho (inicio)
        "usar_abertura": True,
        "transicao": "fade",
        "duracao_transicao": 0.45,
        "mostrar_texto_gancho": False,
        "duracao_gancho": 3.5,
        "tamanho_gancho": 72,
        # final (inscreva-se)
        "duracao_final": 3.5,
        "final_linha_1": "VÍDEO COMPLETO NO CANAL",
        "final_linha_2": "INSCREVA-SE",
        "final_linha_3": "youtube.com/famosozora",
        # cortes (o Claude escolhe so os que valem a pena; isto e so um teto, nunca uma meta)
        "maximo_shorts": None,  # None ou 0 = sem limite
        # tamanho do Short PRONTO (gancho + corte + final), em segundos; passou = acelera ate a velocidade maxima
        "shorts_duracao_maxima": 60,  # 0 = o limite do YouTube (3 minutos)
        "shorts_velocidade_maxima": 1.25,  # 1 = nunca acelera
        # escolha dos Shorts em passos (shorts/escolha.py): sinais da live -> leitura -> nota de 0 a 100 -> juiz -> textos
        "shorts_nota_minima": 65,  # abaixo disso nao vira Short (a melhor linha para o seu gosto: shorts/calibrar.py)
        "shorts_pesos_nota": {"virada": 25, "entende": 20, "prende": 20, "reacao": 20, "celular": 15},
        "shorts_explicacao_maxima": 15,  # precisa de mais segundos de explicacao que isso antes da graca = fora
        "shorts_peso_juiz": 10,  # quantos pontos a comparacao dois a dois pode somar ou tirar da nota
        "shorts_candidatos_hora": 12,  # quantos trechos por hora de live recebem nota (no minimo 12 por live)
        "shorts_vaga_so_claude": 0.34,  # parte dessas vagas que e so do que o Claude viu e nenhum sinal apontou
        "shorts_olhar_maximo": 24,  # em quantos trechos o Claude olha a tela (0 = nenhum)
        "shorts_pontos_hora": 30,  # quantos pontos de risada, grito e chat por hora o Claude recebe para conferir
        "shorts_juntar_sinais_s": 12,  # sinais a menos disso um do outro sao do mesmo lance
        # quanto vale cada sinal (o que nao estiver aqui fica com o valor de shorts/candidatos.PESOS)
        "shorts_pesos_sinais": {"marcador": 10, "momentos": 5, "serie": 5, "risada": 4, "grito": 4, "susto": 4, "chat": 2},
        # montagem dos Shorts (shorts/plano_visual.py, legendas.py e montagem.py)
        "shorts_area_segura": [110, 290, 930, 1300],  # todo texto fica dentro disto (x1, y1, x2, y2 em 1080x1920)
        "shorts_texto_tela": True,  # o texto curto do comeco ("texto_tela" do corte); sem ele no corte, nao inventa
        "shorts_texto_tela_s": 2.6,  # quantos segundos ele fica (2 a 3 costuma bastar)
        "tamanho_texto_tela": 88,
        "shorts_gancho": [1.0, 2.5],  # tamanho do gancho (s) nos cortes novos (os de antes ficam com o que tinham)
        "shorts_fusao_gancho": 0.2,  # mistura entre esse gancho curto e o corte (s); 0 = corte seco
        "shorts_final": "alternar",  # "inscreva" (segundos borrados com INSCREVA-SE), "seco" (acaba na reacao) ou "alternar"
        "shorts_fade_seco": 0.12,  # o final seco abaixa o som neste tempo (s), para nao dar estalo
        "shorts_efeitos": True,  # zoom, tremor, imagem parada... (Configuracoes > Efeitos), so com dois sinais de acordo
        "shorts_destaque_grito": True,  # a palavra gritada fica maior na legenda enquanto e falada
        "shorts_normalizar": True,  # som do Short no volume do YouTube (alvo_lufs e teto_tp, os mesmos do video longo)
        # musica
        "musica": "aleatoria",
        # climas que podem usar a pasta "geral" quando a pasta do clima esta vazia (1.11.4). A "geral" que vem com o
        # programa so tem as musicas calmas de espera do canal: num Short engracado ou caotico ficava "de elevador".
        # ["todos"] = o jeito antigo (qualquer clima usa a geral).
        "musica_geral_serve_para": ["calmo"],
        "volume_musica": 0.18,
        "volume_musica_final": 0.55,
        "ducking_limiar": 0.015,  # a partir de que volume de fala a musica abaixa (menor = abaixa mais cedo)
        "ducking_forca": 10,  # quanto a musica abaixa quando tem fala (maior = abaixa mais)
        "volume_efeitos": 0.8,  # volume padrao dos efeitos sonoros
        "maximo_efeitos": 3,  # no maximo quantos efeitos sonoros por Short (o Claude e avisado)
        # video
        "qualidade_crf": 20,
        "codificar_na_gpu": "auto",
        "shorts_preparar_enquanto_renderiza": True,  # legenda do proximo Short enquanto o atual e montado
        # censura (as palavras sao escolhidas no editor de legendas, Short por Short)
        "censura_audio": "nenhum",  # "nenhum" = so a legenda vira p***; "silencio" ou "bip" mexem no audio
        # video longo (episodio editado)
        "episodio_preset": "veryfast",  # x264 sem NVIDIA: ultrafast/superfast/veryfast/faster/fast/medium
        "episodio_crf": 20,
        "episodio_ajuste_silencio": 2.0,  # leva cada borda de corte para a pausa mais proxima (s; 0 desliga)
        "episodio_fade_emenda": 0.2,  # transicao curta (s) em cada emenda do episodio; 0 = corte seco
        "outro_transicao": 0.6,  # transicao (s) entre o fim do episodio e o outro
        "episodio_cortar_pausas": True,  # corta sozinho as pausas sem fala (videos_longos/pausas.py)
        "episodio_pausa_minima": 4.0,  # pausa sem fala maior que isso (s) vira corte
        "episodio_contexto_antes": 3.0,  # segundos que ficam antes de voltar a falar
        "episodio_contexto_depois": 1.0,  # segundos que ficam depois de parar de falar
        "episodio_acao_sensibilidade": 8.0,  # dB acima do som normal do jogo que contam como acao
        "episodio_partes_simultaneas": 2,  # trechos do episodio montados ao mesmo tempo (1 = um de cada vez)
        # costura do episodio (1.23.0, videos_longos/costura.py): o que liga os pedacos. False = como era antes
        "episodio_costura": True,
        "episodio_cartoes": True,  # "20 minutos procurando a chave depois..." onde pula tempo ou lugar
        "episodio_cartao_salto_s": 120,  # a partir de quanto tempo cortado (s) a emenda ganha cartao
        "episodio_cartao_cada_min": 3.5,  # no maximo 1 cartao a cada tantos minutos do episodio
        "episodio_jl_cut": 0.4,  # o som atravessa a emenda por ate isso (0,2 a 0,5 s; 0 = desliga)
        "episodio_montagem": True,  # tentativas repetidas viram montagem com contador
        "episodio_conversa_pausa": 5.0,  # dentro de uma conversa, so sai pausa a partir disso (s)
        "episodio_efeitos": True,  # poucos efeitos, so nas grandes reacoes (com dois sinais de acordo)
        "episodio_recapitulacao": True,  # ate 30 s do episodio anterior, dentro da introducao, quando este depende dele
        "episodio_promessa_s": 30,  # avisa se o que o titulo promete aparece depois disso (s)
        "episodio_musica": True,  # musica na recapitulacao, na montagem das tentativas e nos melhores momentos
        "episodio_melhores_editado": True,  # "Melhores momentos" e "Resumao" com cartao, zoom nas reacoes e musica
        "episodio_guardar_pedacos_dias": 3,  # pedacos prontos ficam estes dias: mudou um corte, refaz so ele (0 = nao)
        # melhores momentos de serie (1.20.0): modelos do Claude por tarefa e tamanho de cada momento (s)
        "mm_modelo_momentos": "sonnet",  # marca os momentos de cada episodio
        "mm_modelo_roteiro": "opus",  # monta o roteiro da serie (Fase 4)
        "mm_momento_min": 12,
        "mm_momento_max": 120,
        "mm_min_por_hora": 6,  # minutos de video por hora de gameplay (0,5 a 15); o material bom limita
        "mm_nota_minima": 7,  # nota minima do "material bom"
        "mm_piso_min": 60,  # duracao minima (min), so se houver material
        "mm_teto_parte": 150,  # acima disso (min) o video vira Parte 1 / Parte 2
        "mm_por_ep_max": 0,  # momentos por episodio na pre-selecao (0 = o Studio calcula pelo tamanho dele)
        "mm_teto_por_ep": 0.25,  # no maximo 25% do video de um episodio so
        "mm_abertura": "direto",  # direto (padrao) ou trailer (as diretrizes dizem que video longo nao tem gancho)
        "mm_ordem_por_episodio": True,
        "mm_video_inteiro": True,  # serie: um video so, na ordem, sem cartela nem texto (false = blocos com cartela)
        "mm_cartela_duracao": 1.2,
        "mm_respiro": 0.7,  # segundos de respiro entre dois momentos
        "mm_jl_cut": 0.3,  # o som do momento anterior entra 0,3 s por cima do proximo (L-cut; render da Fase 6)
        "mm_teto_flash_min": 15,  # 1 flash a cada 15 min
        "mm_teto_camera_min": 3,  # camera em destaque: 1 a cada 3 min
        "mm_memes": True,  # os memes da pasta memes\ (pasta vazia = nada muda)
        "mm_teto_meme_min": 4,  # no normal, 1 meme a cada 4 min
        "mm_teto_zoom_min": 1,  # zoom: 1 por minuto
        "mm_camera_destaque": True,  # a camera cresce na grande reacao
        "mm_zoom": True,  # zoom leve
        "mm_camera_lenta": True,  # camera lenta curta, so no climax
        "mm_texto_contexto": True,  # texto pequeno ("5a tentativa")
        "mm_texto_impacto": False,
        "mm_top10": True,
        "mm_comparar_duracao": True,  # oferece a versao curta junto, para o dono escolher a duracao assistindo
        "mm_shorts_nota": 9,  # nota a partir da qual o momento vira Short
        # retrospectiva do ano (videos_longos/roteiro_retrospectiva.py): metade do material bom, entre 30 e 60 min
        "mm_retro_min": 30,
        "mm_retro_max": 60,
        "mm_retro_fracao": 0.5,
        "mm_retro_teto_jogo": 0.30,  # um jogo ocupa no maximo 30% do video
        "mm_agradecimento_seg": 2.5,  # quanto tempo o "Obrigado por 2026!" fica na tela, antes do outro
        "mm_musica_modo": "pontual",  # pontual (cartela, climax, montagem, acao sem fala), cama (o tempo todo) ou nenhuma
        "mm_musica_fracao": [0.10, 0.25],  # quanto do video tem musica no modo pontual
        "mm_musica_db_fala": -22,  # musica quando tem fala (dB em relacao a voz)
        "mm_musica_db_acao": -12,  # musica na acao sem fala
        "mm_musica_min_faixa": 28,  # modo cama: cada faixa fica pelo menos isso (s)
        "mm_musica_crossfade": 2.0,
        "mm_musica_sem_repetir_min": 20,  # a mesma faixa so volta depois disso (min), se houver outra
        "episodio_normalizar": True,  # volume final do video longo no padrao do YouTube, sem achatar o som
        "alvo_lufs": -14,
        "teto_tp": -1.5,
        # palavras de intro/despedida A MAIS (alem das de sempre)
        "mm_palavras_intro": [],
        "mm_palavras_despedida": [],
        # os "ouvidos" (autoedit/eventos.py): risada, grito, susto e silencio achados no som da live
        "detector_sons": True,  # False = a analise nao escuta a live (fica como era antes)
        "sons_janela": 2.0,  # quantos segundos o modelo ouve de cada vez
        "sons_passo": 1.0,  # de quanto em quanto tempo ele ouve (0.5 acha um pouco mais e demora o dobro)
        # nota minima (0 a 1) para contar: mais baixo = acha mais e erra mais; 0 = nao procura este tipo
        "sons_limiar_risada": 0.25,
        "sons_limiar_grito": 0.4,  # 0 = so o grito achado pela voz dele (abaixo)
        "sons_limiar_susto": 0.2,  # puxada de ar (so conta logo depois de um silencio que estoura)
        "sons_limiar_comemoracao": 0,  # palmas e torcida: desligado (nao deu para conferir; costuma ser do jogo)
        "sons_limiar_choro": 0,  # desligado: no teste, os personagens do jogo enganavam
        # grito pela voz dele contra ela mesma (nunca pelo volume puro)
        "sons_grito_db": 5.0,  # quantos dB acima da media movel da voz dele
        "sons_grito_desvios": 2.0,  # e quantas vezes o tanto que a voz dele costuma variar
        "sons_grito_destaque_db": 9.0,  # a voz precisa estar isso acima do som de fundo (jogo alto nao e grito)
        "sons_media_min": 4.0,  # tamanho da media movel (minutos)
        "sons_silencio_s": 2.0,  # silencio = pelo menos isso sem fala e com som baixo
        "sons_silencio_db": 15.0,  # som baixo = isso abaixo do volume normal daqueles minutos
        "sons_explosao_db": 6.0,  # silencio que estoura: o salto passa isso do normal, e 3 dB da fala mais forte dele
        # triagem do ano (videos_longos/triagem.py): a retrospectiva escuta todas as lives e so transcreve o que promete
        "triagem_teto_horas": 6,  # no maximo tantas horas de live nova transcritas (mais = acha mais e demora mais)
        "triagem_ler_horas": 12,  # no maximo tantas horas o Claude le, contando as lives que ja tinham transcricao
        "triagem_folga_antes_s": 90,  # cada trecho comeca isto antes da reacao (e o que da a graca a ela)...
        "triagem_folga_depois_s": 60,  # ... e vai ate isto depois
        "triagem_pular_min": 5,  # comeco e fim da live (espera, intro, despedida): so entra com sinal forte
        "triagem_cota_jogo": 0.35,  # um jogo fica com no maximo esta parte das horas (com 3 jogos ou mais)
        "autoedit_versao_padrao": "padrao",  # versao que o editor abre depois da analise (padrao, enxuto, melhores...)
        # versao leve do editor junto com a transcricao ("Transcrever + analisar"): auto = so com placa NVIDIA
        "autoedit_versao_leve_junto": "auto",  # auto, sempre ou nunca
        "episodio_pedaco_max_s": 300,  # trecho longo vira pedacos de ate 5 min (continua de onde parou); 0 = desliga
        # separador de episodios: episodio mais curto que isso (min, depois dos cortes) ganha um aviso (nao e regra)
        "episodios_duracao_min_min": 10,
        # os "olhos" (autoedit/olhar_tela.py): o Claude olha a tela dos momentos escolhidos
        "olhar_tela": True,  # False = ninguem olha a tela (nem para os Shorts)
        "olhar_por_pedido": 6,  # quantos momentos vao em cada pedido (2 imagens por momento)
        "olhar_modelo": "",  # modelo do Claude para olhar ("" = o de sempre do Claude Code)
        # quem fala junto (autoedit/vozes.py): so escuta as janelas pedidas
        "vozes_contar": True,  # False = nao procura gente falando ao mesmo tempo
        "vozes_maximo_min": 20,  # quantos minutos ouvir por live, em volta das reacoes mais fortes (uns 4 s por minuto)
        "vozes_limiar_junto": 0.3,  # certeza minima (0 a 1) para contar duas vozes juntas (menor = acha e erra mais)
        "vozes_limiar_pessoas": 0.95,  # o quanto duas vozes diferem para serem duas pessoas (maior = conta menos gente)
        "vozes_juntas_cheia": 0.25,  # parte da janela com gente falando por cima que ja vale forca 1
        "vozes_sem_reacao": 0.5,  # peso quando nao ha riso nem grito perto (pode ser conversa de personagem do jogo)
        # Claude (pedidos sem janela)
        "claude_pedidos_simultaneos": 2,  # partes de uma live longa pedidas ao mesmo tempo (1 = uma de cada vez)
        # publicacao (YouTube, pelo Claude no seu computador)
        "redes": ["youtube"],  # onde voce publica hoje
        "publicar_shorts_hora": "12:00",  # Shorts: horario de Brasilia, um por dia
        "shorts_seguidos_do_jogo": 2,  # ao publicar varios, no maximo isto seguido do mesmo jogo (0 = nao intercala)
        "descricao_discord": DISCORD_URL,  # o Discord do canal no fim da descricao do video longo; "" = nao por
        "publicar_longo_hora": "18:00",  # sugestao para o video longo (voce pode mudar na hora de publicar)
        "publicar_longo_daqui_a_dias": 1,
        "canal_atualizar_sozinho": True,  # canal ligado: busca os numeros do YouTube ao abrir, uma vez por dia
        "conferir_antes": True,  # "Pronto para publicar?": o que esta errado pede um "publicar assim mesmo"
        "conferir_olhar": True,  # o Claude olha os 7 primeiros segundos e a thumb (1 pedido para cada 6 videos)
        "conferir_repetido_maximo": 50,  # % do video que ja saiu no mesmo formato; acima disso pede um motivo
        "canal_contas": None,  # comparar com a mediana e apontar quedas: None = ainda nao escolheu (docs/LIGAR O CANAL.html)
        "canal_chat": False,  # acompanha o chat enquanto a live esta no ar (canal/chat.py): so a hora e as risadas
        "modelo_postar": "sonnet:low",  # Claude que posta no YouTube Studio (modelo:esforco); "" = padrao do Claude Code
        "publicar_limpar_pacotes_dias": 7,  # pacote de video no ar ha X dias vai para a Lixeira (0 = nunca)
        # espaco em disco (nucleo/espaco.py): passou do limite ou o disco ficou com pouco espaco livre = aviso no
        # Inicio e a tela "Liberar espaco". Limite = projetos + lives originais dos projetos. 0 = desligado.
        "limite_espaco_gb": 150,
        "pedido_ligado": True,  # usa o pedido.json e a categoria do jogo quando o projeto tem (nucleo/pedido.py)
        "olhar_live": False,  # olha a live inteira por fotos (autoedit/olhar_live.py); desligado ate ser medido em live de verdade
        "olhar_a_cada_s": 20,  # uma foto a cada tantos segundos na passada larga
        "olhar_max_mosaicos": 60,  # teto de mosaicos por live: passou, as fotos ficam mais espacadas
        "modelo_olhar": "sonnet:low",  # quem olha as fotos (modelo:esforco)
        "presenca_ligada": True,  # procura se tem alguem na camera (so vale com olhar_live)
        "serie_modo": "marcar",  # saida, espera e farm: "marcar" (so sugere) ou "cortar"
        "serie_modo_perguntado": False,  # ja perguntou (ou voce ja escolheu) se pode cortar sozinho
        "serie_farm_mostra_s": 30,  # quanto do farm aparece antes do pulo
        "aprender_series": True,  # aprende com o que o dono devolve nos episodios
        # o modo automatico (app/automatico/): tudo desligado = o Studio funciona como antes. Liga no Inicio
        "automatico_ligado": False,
        "automatico_pasta": "",  # a pasta das gravacoes ("" = a videos\\ da pasta de trabalho)
        "automatico_papo_respondido": False,
        "automatico_tirar_papo": False,  # papo sem interesse, sem risada e sem reacao sai sozinho (o dono decide)
        "automatico_corretor": False,  # confere cada video pronto como um editor e conserta sozinho, uma vez
        # aprender com videos de referencia (app/aprendizado/): estuda o que estiver na pasta aprender\\ da pasta de trabalho
        "aprender_ligado": False,
        "aprender_aplicar": False,  # usa na edicao o que aprendeu (aprendizado/aplicar.py)
        "aprender_testar": False,  # sorteia nos Shorts o que aprendeu, e os numeros do canal decidem (testes_no_canal.py)
        "aprender_quadros": 24,  # quantos quadros de um video longo o Claude olha
        "automatico_esperar_parte_min": 20,  # depois de uma gravacao acabar, espera isto: pode vir outra parte dela
        "espaco_livre_minimo_gb": 50,  # gerar o episodio de uma live de 9 h precisa de uns 50 GB livres
        # True = o Claude escreve tambem titulo/descricao em ingles e poe como traducao em "Idiomas" do YouTube.
        # Desligado por padrao: com a traducao, quem usa o YouTube em ingles ve o canal todo em ingles.
        "traducao_ingles": False,
        # marcador (autoedit/marcador.py): o trecho que cada marca feita na live aponta. A marca vem DEPOIS do
        # acontecimento, por isso vai bem mais para tras do que para a frente.
        "marcador_antes_s": 45,
        "marcador_depois_s": 10,
        "marcador_pico_s": 8,  # quanto antes da marca costuma estar o melhor ponto
        # chat da live (autoedit/chat_da_live.py): o chat.jsonl do projeto
        "chat_atraso_seg": 20,  # o chat responde uns segundos depois do que acontece
        "chat_minimo_mensagens": 40,  # com menos mensagens que isso na live inteira, o chat nao opina
        # codificador da placa Intel (nucleo/codificador.py). "medir" = so usa se a medicao deste PC aprovou a
        # qualidade (python -m nucleo.codificador --medir <video>); "sempre" = usa se funcionar; "nunca" = desligado
        "codificador_intel": "medir",
        "codificador_intel_look_ahead": False,  # nem toda placa Intel aceita
        "codificador_intel_folga_ssim": 0.003,  # quanto o SSIM pode ficar abaixo do x264
        "codificador_intel_folga_tamanho": 1.25,  # o arquivo pode ficar ate 25% maior que o do x264
        # redes sociais (1.12.0): aba "Reels e TikTok" (app/redes_sociais/). false = a aba some e nada disso roda
        "redes_sociais_ativo": True,
        "redes_sociais_redes": ["tiktok", "instagram"],  # onde o botao "Postar" posta
        "redes_sociais_navegador": "auto",  # auto = Chrome se tiver, senao Edge; ou "chrome" / "msedge"
        "redes_sociais_janela": "normal",  # "minimizada" = a janela do robo fica minimizada (para nao entrar na live)
        "redes_sociais_modo": "automatico",  # "assistido" = o robo preenche tudo e VOCE clica em Publicar
        "redes_sociais_dias_na_lista": 7,
        "redes_sociais_maximo_por_dia": 3,  # por rede: mais que isso parece spam
        "redes_sociais_tentativas": 2,  # so para erro ANTES de clicar em Publicar
        "redes_sociais_liberar_antes": False,  # True = pode postar antes do horario do YouTube
    }
    # primeiro o config.json que vem com o programa (GitHub); depois o deste PC, que tem a palavra final
    deste_pc = [] if APP_INSTALADO else [ARQ_DESTE_PC]
    for arq in _sem_repetir(PASTA_PADRAO / "config.json", PASTA_CONFIG / "config.json", *deste_pc):
        if arq.exists():
            try:
                padrao.update(json.loads(arq.read_text(encoding="utf-8")))
            except Exception as e:
                print(f"[AVISO] {arq} com erro ({e}). Usando valores padrao.")
    return padrao


def com_ingles(cfg: dict | None = None) -> bool:
    """True = o Studio pede e publica tambem o titulo e a descricao em ingles (traducao em "Idiomas" do YouTube).
    Ajuste "traducao_ingles" do config.json (ou a caixa em Configuracoes > Claude). Padrao: desligado."""
    return bool((cfg if cfg is not None else carregar_config()).get("traducao_ingles", False))


def _sem_repetir(*arquivos: Path) -> list:
    """No modo desenvolvedor a pasta padrao e a pasta de configuracoes sao a mesma: le uma vez so."""
    vistos, out = set(), []
    for a in arquivos:
        chave = str(a).lower()
        if chave not in vistos:
            vistos.add(chave)
            out.append(a)
    return out


_CONFIG_COMPARTILHADA = None


def config_compartilhada() -> dict:
    """A mesma configuracao para todos os arquivos de um programa (quem muda um valor, muda para todos)."""
    global _CONFIG_COMPARTILHADA
    if _CONFIG_COMPARTILHADA is None:
        _CONFIG_COMPARTILHADA = carregar_config()
    return _CONFIG_COMPARTILHADA


def salvar_config(mudancas: dict):
    pessoais = {} if APP_INSTALADO else {k: v for k, v in mudancas.items() if k in SO_DESTE_PC}
    if pessoais:
        _juntar_no_arquivo(ARQ_DESTE_PC, pessoais)
    if resto := {k: v for k, v in mudancas.items() if k not in pessoais}:
        _juntar_no_arquivo(PASTA_CONFIG / "config.json", resto)


def _juntar_no_arquivo(arq: Path, mudancas: dict):
    arq.parent.mkdir(parents=True, exist_ok=True)
    atual = {}
    if arq.exists():
        try:
            atual = json.loads(arq.read_text(encoding="utf-8"))
        except Exception:
            pass
    atual.update(mudancas)
    gravar_json(arq, atual)


def ler_json(arq: Path, padrao=None):
    try:
        return json.loads(Path(arq).read_text(encoding="utf-8"))
    except Exception:
        return padrao


def gravar_json(arq: Path, dados, no_disco: bool = True):
    """Grava num arquivo temporario e so depois troca: se o PC desligar no meio, o arquivo antigo fica inteiro.
    no_disco=False: nao espera o disco confirmar (so para o que e gravado sem parar, como o estado da automacao)."""
    arq = Path(arq)
    tmp = arq.with_name(f"{arq.name}.{os.getpid()}.gravando")  # dois programas do Studio nao escrevem no mesmo
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(dados, ensure_ascii=False, indent=2))
        if no_disco:
            f.flush()
            os.fsync(f.fileno())
    trocar_arquivo(tmp, arq)


def trocar_arquivo(novo: Path, arq: Path, tentativas: int = 10):
    """Poe "novo" no lugar de "arq". No Windows, quem estiver lendo o arquivo (antivirus, copia para a nuvem, outra parte
    do Studio) faz a troca falhar por um instante: tenta de novo por uns 2 segundos."""
    for k in range(1, tentativas + 1):
        try:
            os.replace(novo, arq)
            return
        except PermissionError:
            if k == tentativas:
                Path(novo).unlink(missing_ok=True)
                raise
            time.sleep(0.04 * k)


# ------------------------------------------------------------------ internet
def abrir_url(endereco: str, tempo: int = 30, cabecalhos: dict | None = None, dados: bytes | None = None,
              metodo: str | None = None):  # fmt: skip
    """Abre um endereco da internet conferindo o certificado do jeito do Windows (biblioteca truststore).
    Sem ela, o Python as vezes recusava o GitHub ("certificate verify failed"), dependendo do servidor.
    dados e metodo: para mandar alguma coisa (sem eles, so busca)."""
    import ssl
    import urllib.request

    try:
        import truststore

        contexto = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        contexto = None  # sem a biblioteca: usa a conferencia normal do Python
    pedido = urllib.request.Request(
        endereco, data=dados, method=metodo, headers={"User-Agent": "FamosoZora-Studio", **(cabecalhos or {})}
    )
    return urllib.request.urlopen(pedido, timeout=tempo, context=contexto)


# ------------------------------------------------------------------ textos
# nomes que o Windows guarda para ele: pasta ou arquivo com um destes nao pode ser criado
NOMES_DO_WINDOWS = {"CON", "PRN", "AUX", "NUL", *(f"{x}{n}" for x in ("COM", "LPT") for n in range(1, 10))}


def nome_seguro(texto: str, limite: int = 80) -> str:
    texto = "".join(ch for ch in texto if ord(ch) < 0x2000)  # tira emojis e simbolos
    texto = re.sub(r'[\\/:*?"<>|\r\n\t]', "", texto).strip().rstrip(".")
    texto = re.sub(r"\s+", " ", texto)
    texto = texto[:limite].strip().rstrip(". ") or "sem_nome"
    return f"{texto} -" if texto.split(".")[0].strip().upper() in NOMES_DO_WINDOWS else texto


def nome_de_pasta(nome) -> bool:
    """E so o nome de uma pasta? Nada de barra, "C:", ".." ou vazio: com eles, "o projeto" seria outra pasta do PC."""
    nome = str(nome or "")
    return bool(nome.strip(" .")) and not re.search(r"[\\/:\0]", nome)


def tempo_txt(seg: float, ms: bool = False) -> str:
    seg = max(0.0, float(seg))
    h = int(seg // 3600)
    m = int(seg % 3600 // 60)
    s = seg % 60
    if ms:
        return f"{h:02d}:{m:02d}:{s:06.3f}"
    return f"{h:02d}:{m:02d}:{int(s):02d}"


def ler_tempo(valor) -> float:
    """Aceita 123.4, "123.4", "02:03.5" ou "01:02:03.5"."""
    if isinstance(valor, (int, float)):
        return float(valor)
    partes = str(valor).strip().replace(",", ".").split(":")
    total = 0.0
    for p in partes:
        total = total * 60 + float(p)
    return total


def _linhas_uteis(arq: Path) -> list:
    """Linhas de um arquivo de lista, sem comentarios (#) e sem linhas vazias."""
    if not arq.exists():
        return []
    linhas = (linha.split("#")[0].strip() for linha in arq.read_text(encoding="utf-8").splitlines())
    return [linha for linha in linhas if linha]


ARQ_DESCRICAO_PADRAO = "descricao_padrao.txt"


def arquivo_descricao_padrao() -> Path:
    """O descricao_padrao.txt deste PC (criado a partir do que vem com o programa, se faltar)."""
    import shutil

    arq = PASTA_CONFIG / ARQ_DESCRICAO_PADRAO
    if not arq.exists() and (PASTA_PADRAO / ARQ_DESCRICAO_PADRAO).exists():
        arq.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(PASTA_PADRAO / ARQ_DESCRICAO_PADRAO, arq)
    return arq


def ler_descricao_padrao() -> str:
    """Texto padrao do canal para o fim da descricao do video longo (sem as linhas //). O arquivo deste PC so com as linhas
    // = ninguem escreveu nada ainda: vale o que vem com o programa. Totalmente vazio = o dono nao quer nada."""
    for arq in (PASTA_CONFIG / ARQ_DESCRICAO_PADRAO, PASTA_PADRAO / ARQ_DESCRICAO_PADRAO):
        if arq.exists():
            tudo = arq.read_text(encoding="utf-8").strip()
            linhas = [linha for linha in tudo.splitlines() if not linha.lstrip().startswith("//")]
            texto = "\n".join(linhas).strip()
            if texto or not tudo:
                return _com_discord(texto.replace("{canal}", CANAL_URL))
    return ""


def _com_discord(texto: str) -> str:
    """O texto padrao com o Discord do canal (issue #53). Quem ja tem um texto proprio neste PC tambem ganha a linha, antes das
    hashtags do fim; se o texto ja fala de um convite do Discord, fica como esta."""
    link = str(carregar_config().get("descricao_discord") or "").strip()
    if not texto or not link or "discord.gg/" in texto or "discord.com/invite" in texto:
        return texto
    linhas, fim = texto.splitlines(), []
    while linhas and (not linhas[-1].strip() or all(p.startswith("#") for p in linhas[-1].split())):
        fim.insert(0, linhas.pop())
    return "\n".join([*linhas, f"Discord do canal: {link}", *fim]).strip()


def ler_vocabulario() -> list[str]:
    """Nomes e termos do canal (vocabulario.txt), um por linha: os do programa mais os deste PC."""
    itens = []
    for arq in _sem_repetir(PASTA_PADRAO / "vocabulario.txt", PASTA_CONFIG / "vocabulario.txt"):
        for linha in _linhas_uteis(arq):
            if linha not in itens:
                itens.append(linha)
    return itens


def ler_correcoes() -> dict:
    """Correcoes automaticas (correcoes.txt): 'errado = certo'. As deste PC valem por cima das do programa."""
    out = {}
    for arq in _sem_repetir(PASTA_PADRAO / "correcoes.txt", PASTA_CONFIG / "correcoes.txt"):
        for linha in _linhas_uteis(arq):
            if "=" in linha:
                a, b = linha.split("=", 1)
                if a.strip():
                    out[a.strip().lower()] = b.strip()
    return out


def pausar_e_sair(codigo: int = 0):
    sys.exit(codigo)


def rodar(main):
    """Roda o main mostrando erros de forma amigavel e pausando no fim se pedido.
    Sai com codigo 1 se deu erro (o lote usa isso para saber que aquele video falhou)."""
    codigo = 0
    try:
        main()
    except KeyboardInterrupt:
        print("\nCancelado.")
        codigo = 1
    except SystemExit as e:
        codigo = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    except Exception as e:
        codigo = 1
        import traceback

        traceback.print_exc()
        from nucleo.registro import ARQ_LOG, registrar

        registrar(f"erro em {sys.argv[0]}", e)
        print(f"\n[ERRO] {e}\nTire um print desta janela e mande pro Claude.\n(detalhes em {ARQ_LOG})")
    finally:
        if PAUSAR:
            try:
                input("\nPressione ENTER para fechar...")
            except Exception:
                pass
    if codigo:
        sys.exit(codigo)
