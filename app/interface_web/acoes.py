# O que os BOTOES da interface nova fazem (telas em HTML, docs/INTERFACE_NOVA.md).
# Cada passo pesado (transcrever, gerar Shorts, gerar o episodio...) roda como
# PROCESSO SEPARADO com o mesmo comando ("python -m shorts.gerar_shorts <pasta>"); aqui so acompanhamos o que ele
# escreve para mostrar a etapa, a % e o tempo que falta (nucleo/progresso.py).
# O pedido de cortes ao Claude roda numa linha separada (shorts/cortes_com_claude.py), igual a janela do Claude.
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from nucleo.comum import FERRAMENTAS, PASTA_SHORTS, gravar_json, ler_json, nome_de_pasta, nome_seguro
from nucleo.progresso import Andamento
from nucleo.registro import registrar

SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
PY = Path(sys.executable)
PY_CONSOLE = PY.with_name("python.exe") if PY.name.lower() == "pythonw.exe" else PY
GUARDAR_LINHAS = 400  # quantas linhas do que a tarefa escreveu ficam na memoria (o "Ver detalhes")
TESTE_DO_ENVIO = "Enviar o vídeo de teste"
MEXEM_NOS_CORTES = ("Escolher os cortes", "Trocar o Short", "Dar nota às sugestões")  # (interface_web/escolha.py)

NOMES = {"nucleo.transcrever": "Transcrever", "shorts.gerar_shorts": "Gerar Shorts",
         "videos_longos.editar_episodio": "Gerar o episódio", "nucleo.ativar_gpu": "Ativar a placa de vídeo",
         "videos_longos.juntar": "Juntar vídeos", "redes_sociais.postar": "Postar no TikTok e Reels",
         "redes_sociais.conectar": "Robô: conectar conta", "videos_longos.compilacao": "Montar a retrospectiva",
         "videos_longos.gerar_compilacao": "Gerar a retrospectiva", "autoedit.analisar": "Analisar a live",
         "videos_longos.serie_melhores": "Analisar a série", "videos_longos.render_melhores": "Gerar os vídeos da série",
         "videos_longos.retrospectiva": "Analisar as lives do ano",
         "nucleo.medir_transcricao": "Medir a transcrição", "qualidade.comparar": "Comparar as versões",
         "nucleo.codificador": "Medir a placa Intel", "nucleo.amostra_efeito": "Amostra do efeito",
         "videos_longos.recapitulacao": "Montar a recapitulação",
         "autoedit.proxy": "Refazer a cópia leve", "canal.coletar": "Atualizar os números do canal", "canal.envio": "Enviar para o YouTube",
         "publicacao.embalagem": "Sugerir título e thumb",
         "canal.corrigir": "Arrumar as descrições", "publicacao.pacote_live": "Preparar a live",
         "canal.chat": "Acompanhar o chat", "publicacao.medir_video": "Conferir antes de publicar"}  # fmt: skip
GERUNDIO = {"Transcrever": "Transcrevendo", "Gerar Shorts": "Gerando os Shorts", "Gerar o episódio": "Gerando o episódio",
            "Ativar a placa de vídeo": "Ativando a placa de vídeo", "Juntar vídeos": "Juntando os vídeos",
            "Montar a retrospectiva": "Montando a retrospectiva", "Gerar a retrospectiva": "Gerando a retrospectiva",
            "Escolher os cortes": "O Claude está escolhendo os cortes", "Analisar a live": "Analisando a live",
            "Publicar no YouTube": "Preparando a publicação", "Título do episódio": "O Claude está escrevendo o título",
            "Liberar espaço": "Mandando para a Lixeira", "Postar no TikTok e Reels": "O robô está postando",
            "Analisar a série": "Analisando a série", "Gerar os vídeos da série": "Gerando os vídeos da série",
            "Analisar as lives do ano": "Analisando as lives do ano",
            "Medir a transcrição": "Medindo a velocidade da transcrição",
            "Comparar as versões": "Comparando a versão anterior com esta",
            "Montar a recapitulação": "O Claude está escolhendo as falas do episódio anterior",
            "Atualizar os números do canal": "Buscando os números do canal",
            "Enviar para o YouTube": "Enviando para o YouTube", TESTE_DO_ENVIO: "Enviando o vídeo de teste (privado)",
            "Acompanhar o chat": "Acompanhando o chat da live",
            "Conferir antes de publicar": "Conferindo os vídeos antes de publicar",
            "Preparar a live": "Preparando a live",
            "Arrumar as descrições": "Arrumando as descrições no canal",
            "Sugerir título e thumb": "Fazendo as sugestões de título e thumb",
            "Aprender com os números": "Aprendendo com os números",
            "Atualizar o Studio": "Atualizando o Studio", "Refazer a cópia leve": "Refazendo a cópia leve do editor",
            "Editar com o Claude": "O Claude está marcando o que sai", "Analisar várias lives": "Analisando as lives",
            "Separar em episódios": "O Claude está separando a live em episódios",
            "Escolher os melhores momentos": "O Claude está escolhendo os melhores momentos", "Ligar o canal": "Esperando você entrar no Google"}  # fmt: skip

_tarefas = {}  # id -> Tarefa (as que terminaram ficam ate a tela dispensar ou o Studio fechar)
_trava = threading.Lock()


def nome_da_tarefa(modulo: str, args) -> str:
    nome = NOMES.get(modulo, modulo.split(".")[-1].replace("_", " ").capitalize())
    if modulo == "shorts.gerar_shorts" and "--so" in args:
        k = list(args).index("--so")
        if k + 1 < len(args):
            nome = f"Renderizar o Short {args[k + 1]}"
    return TESTE_DO_ENVIO if modulo == "canal.envio" and "--teste" in args else nome


TRADUCOES = [("No such file or directory", "arquivo ou pasta não encontrado"),
             ("Permission denied", "o Windows não deixou mexer no arquivo (ele está aberto em outro programa?)"),
             ("No space left on device", "o disco está cheio"),
             ("CUDA out of memory", "faltou memória na placa de vídeo"),
             ("MemoryError", "faltou memória no PC"),
             ("Invalid data found when processing input", "o vídeo parece estragado (o ffmpeg não conseguiu ler)")]  # fmt: skip


def _traduzir(frase: str) -> str:
    """Os erros mais comuns em portugues, com o texto original entre parenteses."""
    for ingles, portugues in TRADUCOES:
        if ingles in frase:
            return f"{portugues[0].upper()}{portugues[1:]}.  ({frase[:160]})"
    return frase


def frase_do_erro(texto: str, codigo) -> str:
    """A linha "[ERRO] ..." que o programa escreveu, ou a ultima linha que diz algo."""
    linhas = [x.strip() for x in texto.replace("\r", "\n").splitlines() if x.strip()]
    for linha in reversed(linhas):
        if linha.startswith("[ERRO]"):
            return _traduzir(linha[6:].strip())
    ignorar = ("Traceback", "File ", "Tire um print", "(detalhes em", "Pressione ENTER", "^")
    for linha in reversed(linhas):
        if not linha.startswith(ignorar):
            return _traduzir(linha)[:300]
    return f"O programa parou com erro (código {codigo})."


class Tarefa:
    """Um passo rodando: processo separado (modulo) ou trabalho numa linha separada (funcao)."""

    def __init__(self, nome: str, projeto: str = "", modulo: str = "", args=()):
        self.id = uuid.uuid4().hex[:10]
        self.nome, self.projeto, self.modulo, self.args = nome, projeto, modulo, [str(a) for a in args]
        self.andamento = Andamento(nome)
        self.linhas = []
        self.fim = None  # codigo de saida (0 = deu certo); None = rodando
        self.parado = False
        self.erro = ""
        self.inicio = time.time()
        self.proc = None
        self.cancelar = threading.Event()
        self.pergunta = ""
        self.aviso_final = ""  # a frase do fim (ex.: o que fazer depois de mandar para o Claude)
        self.depois = None  # funcao chamada quando o processo termina bem (ex.: juntar -> transcrever); devolve Tarefa
        self.do_automatico = False  # foi o modo automatico (app/automatico/motor.py) que comecou, e nao um clique
        self.seguinte = ""  # id da tarefa que comecou depois desta (a automacao segue por ele)

    def escrever(self, texto: str):
        with _trava:
            for linha in texto.replace("\r", "\n").split("\n"):
                if linha.strip():
                    self.linhas.append(linha.rstrip())
            del self.linhas[:-GUARDAR_LINHAS]
        self.andamento.ler_ultima(texto)

    def retrato(self) -> dict:
        r = self.andamento.retrato()
        situacao = "rodando" if self.fim is None else ("parado" if self.parado else ("ok" if self.fim == 0 else "erro"))
        sub = r["frase"] if r["frase"] != "Trabalhando..." else ""
        titulo = GERUNDIO.get(self.nome, self.nome.replace("Renderizar", "Renderizando", 1))
        return {"id": self.id, "nome": self.nome, "projeto": self.projeto, "modulo": self.modulo,
                "situacao": situacao, "titulo": titulo, "frase": sub, "pct": 100 if self.fim == 0 else r["pct"],
                "falta": r["texto_falta"] if self.fim is None else "", "erro": self.erro,
                "pergunta": self.pergunta if self.fim is None else "", "inicio": self.inicio,
                "automatico": self.do_automatico,
                "aviso": self.aviso_final if self.fim == 0 else "", "seguinte": self.seguinte}  # fmt: skip


def _ler_processo(t: Tarefa):
    """Le o que o processo escreve, pedaco por pedaco (a transcricao escreve sem pular linha)."""
    resto = ""
    while True:
        pedaco = t.proc.stdout.read1(4096) if hasattr(t.proc.stdout, "read1") else t.proc.stdout.read(4096)
        if not pedaco:
            break
        texto = pedaco.decode("utf-8", errors="replace")
        t.escrever(texto)
        resto = (resto + texto)[-300:]
        ultima = resto.replace("\r", "\n").split("\n")[-1]
        t.pergunta = ultima.strip() if ultima.endswith(" ") and ultima.rstrip().endswith((":", "?")) else ""
    fim = t.proc.wait()
    if fim != 0 and not t.parado:
        t.erro = frase_do_erro("\n".join(t.linhas[-60:]), fim)
        registrar(f"interface nova: a tarefa {t.nome} parou com erro: {t.erro}")
    if fim == 0 and t.depois and not t.parado:  # a proxima tarefa comeca ANTES de esta aparecer como terminada
        try:
            t.seguinte = t.depois().id
        except Exception as e:  # noqa: BLE001 - a tarefa em si deu certo; o aviso diz que a seguinte nao comecou
            registrar(f"interface nova: a tarefa depois de {t.nome} não começou", e)
            t.aviso_final = f"Pronto, mas não consegui começar o passo seguinte: {e}"
    t.fim = fim
    _gravar_rodando()
    if fim != 0:  # parado a forca no meio da analise: as fotos da live nao podem ficar no disco
        apagar_fotos_da_analise()


def apagar_fotos_da_analise():
    """As fotos que uma analise fechada a forca deixou (as de uma analise viva ficam). Nunca da erro."""
    try:
        from autoedit import presenca

        presenca.limpar_sobras()
    except Exception as e:  # noqa: BLE001 - e so faxina
        registrar("não consegui apagar as fotos da análise", e)


# O modo automatico poe aqui uma funcao(projeto, modulo, nome): chamada ANTES de um clique do dono comecar um passo, para ele ceder
ANTES_DO_CLIQUE = []


def _avisar_o_automatico(projeto: str, modulo: str = "", nome: str = ""):
    for ceder in list(ANTES_DO_CLIQUE):
        try:
            ceder(projeto, modulo, nome)
        except Exception as e:  # noqa: BLE001 - o clique do dono tem que funcionar de qualquer jeito
            registrar("modo automático: não consegui ceder a vez", e)


def rodar_script(modulo: str, *args, projeto: str = "", depois=None, embrulho=()) -> Tarefa:
    """Roda "python -m modulo args" escondido e devolve a Tarefa (o andamento aparece no "Rodando agora").
    depois() = o passo seguinte, se este terminar bem (devolve a Tarefa nova).
    embrulho = ("automatico.passo", trava, processo): o modo automatico roda o mesmo passo por dentro dele (prioridade baixa)."""
    t = Tarefa(nome_da_tarefa(modulo, args), projeto, modulo, args)
    t.depois, t.do_automatico = depois, bool(embrulho)
    if not embrulho:
        _avisar_o_automatico(projeto, modulo)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", HF_HUB_DISABLE_SYMLINKS_WARNING="1")
    cmd = [str(PY_CONSOLE), "-m", *(str(x) for x in embrulho), modulo, *t.args]
    t.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              cwd=str(FERRAMENTAS), env=env, creationflags=SEM_JANELA)  # fmt: skip
    _tarefas[t.id] = t
    threading.Thread(target=_ler_processo, args=(t,), daemon=True).start()
    _gravar_rodando()
    return t


def rodar_funcao(nome: str, trabalho, projeto: str = "", ao_terminar=None, automatico: bool = False) -> Tarefa:
    """Roda trabalho(tarefa) numa linha separada (ex.: o pedido de cortes ao Claude)."""
    t = Tarefa(nome, projeto)
    t.do_automatico = automatico
    if not automatico:
        _avisar_o_automatico(projeto, nome=nome)
    _tarefas[t.id] = t

    def rodar():
        try:
            resultado = trabalho(t)
            if ao_terminar:
                ao_terminar(resultado)
            t.fim = 0
        except Exception as e:  # noqa: BLE001 - o erro aparece na tela, em portugues
            t.fim = 1
            t.parado = t.cancelar.is_set()
            t.erro = str(e) or e.__class__.__name__
            if not t.parado:
                registrar(f"interface nova: {nome} deu erro", e)
        _gravar_rodando()

    threading.Thread(target=rodar, daemon=True).start()
    _gravar_rodando()
    return t


def tarefas() -> list:
    from interface_web import lote

    do_lote = lote.tarefa()  # o lote de Shorts tem motor proprio, mas aparece junto com as outras
    lista = [t.retrato() for t in list(_tarefas.values())] + ([do_lote] if do_lote else [])
    return sorted(lista, key=lambda t: t["inicio"], reverse=True)


def tarefa(id_: str) -> Tarefa | None:
    return _tarefas.get(id_)


def detalhes(id_: str) -> dict:
    from interface_web import lote

    if id_ == lote.ID and lote.tarefa():
        return {**lote.tarefa(), "linhas": lote.linhas()}
    t = _tarefas.get(id_)
    if not t:
        return {"erro": "tarefa não encontrada"}
    with _trava:
        linhas = list(t.linhas[-GUARDAR_LINHAS:])
    return {**t.retrato(), "linhas": linhas}


def parar(id_: str) -> bool:
    from interface_web import lote

    if id_ == lote.ID:
        return lote.cancelar()
    t = _tarefas.get(id_)
    if not t or t.fim is not None:
        return False
    t.parado = True
    t.cancelar.set()
    if t.proc is not None:
        try:
            t.proc.terminate()
        except OSError:
            pass
    return True


def responder(id_: str, texto: str) -> bool:
    t = _tarefas.get(id_)
    if not t or t.proc is None or t.fim is not None:
        return False
    try:
        t.proc.stdin.write((texto + "\n").encode("utf-8"))
        t.proc.stdin.flush()
    except OSError:
        return False
    t.escrever(texto + "\n")
    t.pergunta = ""
    return True


def dispensar(id_: str):
    from interface_web import lote

    if id_ == lote.ID:
        lote.dispensar()
    t = _tarefas.get(id_)
    if t and t.fim is not None:
        _tarefas.pop(id_, None)


def rodando_alguma() -> bool:
    from interface_web import lote

    return any(t.fim is None for t in _tarefas.values()) or lote.rodando()


def parar_para_fechar(menos: str = ""):
    """O Studio vai fechar ou atualizar: a edicao automatica nao comeca nada novo, e o que parar agora nao conta como "voce parou"."""
    _segurar_o_automatico(True)
    parar_todas(menos)


def desistiu_de_fechar():
    """A atualizacao deu errado e o Studio continua aberto: a edicao automatica volta a andar."""
    _segurar_o_automatico(False)


def _segurar_o_automatico(sim: bool):
    try:
        from automatico import motor

        if sim:
            motor.motor().vai_fechar()
        else:
            motor.motor().segurar = False
    except Exception as e:  # noqa: BLE001 - fechar tem que funcionar de qualquer jeito
        registrar("modo automático: não consegui avisar que o Studio vai fechar", e)


def parar_todas(menos: str = ""):
    """Para tudo (menos a tarefa com esse id: a propria atualizacao). O lote fica guardado para continuar depois."""
    from interface_web import lote

    for t in list(_tarefas.values()):
        if t.id != menos:
            parar(t.id)
    lote.parar_para_fechar()


def _gravar_rodando():
    """O "Rodando agora" tambem fica no arquivo pequeno de sempre (o Inicio le de la)."""
    from nucleo import rodando_agora

    try:
        lista = [{"nome": r["nome"], "frase": f"{r['titulo']}" + (f" — {r['frase']}" if r["frase"] else ""),
                  "pct": r["pct"], "falta": r["falta"]} for r in tarefas() if r["situacao"] == "rodando"]  # fmt: skip
        rodando_agora.gravar(lista)
    except Exception:
        pass


def atualizar_rodando():
    """Chamado a cada pedido do Inicio: o % muda enquanto a tarefa roda."""
    if rodando_alguma():
        _gravar_rodando()


# ------------------------------------------------------------------ os passos (o mesmo que os botoes de antes)
class Aviso(Exception):
    """Algo que impede o passo (vira um aviso na tela, nao e erro do programa)."""


def _pasta(nome: str) -> Path:
    pasta = PASTA_SHORTS / nome
    try:
        existe = nome_de_pasta(nome) and pasta.is_dir()
    except OSError:  # nome comprido demais (so pela ponte)
        existe = False
    if not existe:
        raise Aviso("Projeto não encontrado.")
    return pasta


def video_do_projeto(pasta: Path):
    from nucleo.miniatura import video_do_projeto as achar

    return achar(pasta)


def transcrever(nome: str = "", video: str = "", longo: bool = False) -> Tarefa:
    """Transcreve o video do projeto (ou um video da pasta videos\\, ou todos os que faltam)."""
    args = ["--analisar"] if longo else []
    if video:
        args.append(video)
        projeto = nome_seguro(Path(video).stem)
    elif nome:
        v = video_do_projeto(_pasta(nome))
        if not v:
            raise Aviso("Não achei o vídeo desta live (foi movido, renomeado ou apagado?).")
        args.append(str(v))
        projeto = nome
    else:
        projeto = ""
    return rodar_script("nucleo.transcrever", *args, projeto=projeto)


def pedir_cortes(nome: str, automatico: bool = False) -> Tarefa:
    from nucleo import claude_local
    from nucleo.comum import carregar_config
    from shorts.biblioteca import categorias_com_arquivos
    from shorts.cortes_com_claude import gerar_cortes, salvar_cortes

    pasta = _pasta(nome)
    if not (pasta / "transcricao.json").exists():
        raise Aviso("Esse vídeo ainda não foi transcrito. Faça a etapa “Transcrito” antes.")
    if any(t.fim is None and t.nome == "Escolher os cortes" and t.projeto == nome for t in _tarefas.values()):
        raise Aviso("O Claude já está escolhendo os cortes desse vídeo.")
    if any(t.fim is None and t.modulo == "shorts.gerar_shorts" and t.projeto == nome for t in _tarefas.values()):
        raise Aviso("Os Shorts desse vídeo estão sendo gerados agora. Espere terminar para escolher de novo.")
    if not claude_local.disponivel():
        raise Aviso("Não achei o Claude Code neste computador. Use “Copiar o pedido para o Claude” e cole na "
                    "conversa com ele.")  # fmt: skip
    cfg, categorias = carregar_config(), categorias_com_arquivos("efeito")

    def trabalho(t: Tarefa):
        def progresso(parte, total, texto=""):
            t.escrever(f"[{parte}/{total}] {texto}\n")

        dados = gerar_cortes(pasta, nome, cfg, categorias, diretrizes(), t.cancelar, progresso,
                             lambda texto, *a: t.escrever(str(texto) + "\n"))  # fmt: skip
        if not dados["cortes"]:
            t.aviso_final = ("Nenhum trecho passou na nota. A régua não baixa para preencher o dia: é melhor usar um Short "
                             "que já está pronto. Em “Ver os trechos e as notas” você vê o motivo de cada um e pode fazer "
                             "um Short com o que quiser.")  # fmt: skip
        return dados

    return rodar_funcao("Escolher os cortes", trabalho, nome, lambda dados: salvar_cortes(pasta, dados), automatico)


def diretrizes() -> Path:
    """As diretrizes do canal (o arquivo que vai junto nos pedidos ao Claude)."""
    from nucleo.comum import PASTA_APP

    for arq in (PASTA_APP / "DIRETRIZES DO CANAL.md", PASTA_APP / "docs" / "DIRETRIZES DO CANAL.md"):
        if arq.exists():
            return arq
    return PASTA_APP / "docs" / "DIRETRIZES DO CANAL.md"


def texto_pedido_cortes(nome: str) -> str:
    from nucleo.comum import carregar_config
    from shorts.biblioteca import categorias_com_arquivos
    from shorts.pedido_cortes import texto_pedido

    return texto_pedido(nome, _pasta(nome), diretrizes(), carregar_config(), categorias_com_arquivos("efeito"))


def _cortes_parados(nome: str):
    """Gerar enquanto os cortes mudam faria o video de um trecho com o numero de outro."""
    if qual := next((t.nome for t in _tarefas.values() if t.fim is None and t.projeto == nome and t.nome in MEXEM_NOS_CORTES), ""):
        raise Aviso(f"“{qual}” está rodando neste projeto. Espere terminar para gerar os Shorts.")


def refazer_do_zero(nome: str, n: int) -> Tarefa:
    """O Short n outra vez, com a montagem de hoje (Short feito numa versao antiga do Studio)."""
    _cortes_parados(nome)
    return rodar_script("shorts.gerar_shorts", _pasta(nome), "--so", n, "--do-zero", projeto=nome)


def gerar_shorts(nome: str, refazer: bool = False, so: int | None = None) -> Tarefa:
    from nucleo.projetos import info_projeto

    pasta = _pasta(nome)
    if so:
        return rodar_script("shorts.gerar_shorts", pasta, "--so", so, projeto=nome)
    i = info_projeto(pasta)
    if not i["tem_cortes"]:
        raise Aviso("Esse vídeo ainda não tem cortes. Faça a etapa “Cortes” antes.")
    if i["n_cortes"] == 0:
        raise Aviso("O Claude não achou nenhum corte bom nesse vídeo. Se discordar, peça de novo dizendo qual "
                    "momento você queria.")  # fmt: skip
    if refazer:
        from nucleo.limpeza import mandar_para_lixeira

        prontos = pasta / "prontos"
        existentes = [f for f in prontos.glob("*.mp4") if not f.name.startswith("_")] if prontos.exists() else []
        if existentes and not mandar_para_lixeira(existentes):
            raise Aviso("Não consegui mandar os Shorts antigos para a Lixeira. Feche o vídeo se ele estiver aberto "
                        "em outro programa e tente de novo.")  # fmt: skip
    return rodar_script("shorts.gerar_shorts", pasta, projeto=nome)


def gerar_episodio(nome: str, *extra) -> Tarefa:
    return rodar_script("videos_longos.editar_episodio", _pasta(nome), *extra, projeto=nome)


def definir_link(nome: str, link: str):
    pasta = _pasta(nome)
    link = (link or "").strip()
    if link and not link.startswith("http"):
        link = "https://" + link
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    projeto["link_video_completo"] = link
    gravar_json(pasta / "projeto.json", projeto)


def abrir(caminho) -> bool:
    """Abre um arquivo ou pasta no programa do Windows (pasta: no Explorer)."""
    caminho = Path(caminho)
    if not caminho.exists():
        return False
    try:
        if hasattr(os, "startfile"):
            os.startfile(str(caminho))  # noqa: S606 - so arquivos do proprio Studio
        else:
            subprocess.Popen(["xdg-open", str(caminho)])
        return True
    except OSError as e:
        registrar("interface nova: não consegui abrir", e)
        return False


def abrir_pasta_do_projeto(nome: str, sub: str = "") -> bool:
    pasta = _pasta(nome)
    alvo = pasta / sub if sub and (pasta / sub).exists() else pasta
    return abrir(alvo)


EXPLICA_EXCLUIR = {
    "shorts": "mantém a transcrição, os cortes e as edições (dá para gerar de novo)",
    "episodio": "mantém a transcrição e a edição (dá para gerar de novo). Leva junto a cópia leve do editor "
                "(versão leve e miniaturas da análise): o editor refaz sozinho quando você abrir.",
    "projeto": "Shorts, episódio, transcrição, cortes e edições. O vídeo original fica.",
}  # fmt: skip


def opcoes_de_excluir(nome: str, tela: str = "shorts") -> dict:
    """As opcoes da janela Excluir, com quanto cada uma libera."""
    from nucleo.limpeza import MODOS, itens_para_excluir, tamanho_dos_itens, tamanho_txt, video_original
    from publicacao import fila
    from publicacao.pacote import pacotes_dos_videos

    pasta = _pasta(nome)
    itens_da_fila = fila.itens()
    video = video_original(pasta)
    opcoes = []
    for m in ["episodio" if tela == "longos" else "shorts", "projeto", "tudo"]:
        itens = itens_para_excluir(pasta, m)
        pacotes = pacotes_dos_videos(itens_da_fila, itens) if itens else []
        tamanho = tamanho_dos_itens(itens + [pasta_p for _, pasta_p in pacotes])
        if m == "tudo":
            texto, perigo = (f"O VÍDEO ORIGINAL (a live gravada) também vai para a Lixeira: {video}" if video
                             else "O vídeo original não foi encontrado: só o projeto vai."), True  # fmt: skip
        elif m == "projeto" and video and pasta in Path(video).parents:
            texto, perigo = "O vídeo original está DENTRO da pasta do projeto: ele vai junto.", True
        else:
            texto, perigo = EXPLICA_EXCLUIR[m], False
        pendentes = fila.pendentes_em(itens) if itens else []
        opcoes.append({"modo": m, "nome": MODOS[m], "tamanho": tamanho_txt(tamanho), "texto": texto, "perigo": perigo,
                       "vazio": not itens, "pacotes": len(pacotes),
                       "fila": (f"{len(pendentes)} vídeo(s) daqui ainda estão na fila de publicação (agendados ou com "
                                "o Claude): tirar daqui NÃO cancela no YouTube.") if pendentes else ""})  # fmt: skip
    return {"nome": nome, "opcoes": opcoes}


def excluir(nome: str, modo: str) -> str:
    """Manda para a Lixeira: "shorts", "episodio", "projeto" (a pasta) ou "tudo" (pasta + video). Leva junto os
    pacotes de publicacao dos videos daqui que ja estao no ar (o video do pacote e o mesmo arquivo)."""
    from nucleo.limpeza import MODOS, excluir_projeto, itens_para_excluir, tamanho_txt
    from publicacao import fila
    from publicacao.pacote import mandar_pacotes_para_lixeira, marcar_pacotes_limpos, pacotes_dos_videos

    pasta = _pasta(nome)
    if modo not in MODOS:
        raise Aviso("Essa opção não existe.")
    itens = itens_para_excluir(pasta, modo)
    if not itens:
        raise Aviso("Não tem nada para mandar para a Lixeira.")
    pacotes = pacotes_dos_videos(fila.itens(), itens)
    _avisar_o_automatico(nome, nome="Excluir")
    try:
        liberado = excluir_projeto(pasta, modo)
    except OSError as e:
        raise Aviso(str(e)) from None
    finally:
        _avisar_o_automatico(nome, nome="Excluiu")
    if pacotes:
        resultado = mandar_pacotes_para_lixeira(pacotes)
        marcar_pacotes_limpos([id_ for id_, ok, _ in resultado if ok])
        liberado += sum(livre for _, ok, livre in resultado if ok)
    return f"{MODOS[modo]}: {tamanho_txt(liberado)} foram para a Lixeira."


# ------------------------------------------------------------------ area de transferencia, arquivos e janelas
JANELA = {"webview": None, "pode_fechar": False}  # a janela do pywebview (janela.py poe aqui): as caixas "escolher arquivo" usam ela


def copiar(texto: str) -> bool:
    """Poe o texto na area de transferencia do Windows (sem precisar de clique na tela)."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
    k32.GlobalAlloc.restype, k32.GlobalAlloc.argtypes = wintypes.HGLOBAL, [wintypes.UINT, ctypes.c_size_t]
    k32.GlobalLock.restype, k32.GlobalLock.argtypes = wintypes.LPVOID, [wintypes.HGLOBAL]
    k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    u32.SetClipboardData.restype, u32.SetClipboardData.argtypes = wintypes.HANDLE, [wintypes.UINT, wintypes.HANDLE]
    u32.OpenClipboard.argtypes = [wintypes.HWND]
    dados = str(texto).encode("utf-16-le") + b"\0\0"
    for _ in range(20):  # outro programa pode estar com a area de transferencia aberta: tenta de novo
        if u32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return False
    try:
        u32.EmptyClipboard()
        h = k32.GlobalAlloc(0x0002, len(dados))  # GMEM_MOVEABLE
        ponteiro = k32.GlobalLock(h)
        ctypes.memmove(ponteiro, dados, len(dados))
        k32.GlobalUnlock(h)
        return bool(u32.SetClipboardData(13, h))  # CF_UNICODETEXT
    finally:
        u32.CloseClipboard()


def escolher_arquivos(titulo: str, tipos: str = "video", varios: bool = True, pasta: str = "") -> list:
    """A caixa do Windows "Abrir arquivo" (do pywebview). tipos: "video", "imagem" ou "credencial" (do Google)."""
    import webview

    janela = JANELA["webview"]
    if janela is None:
        raise Aviso("Escolher arquivo só funciona na janela do Studio.")
    from nucleo.comum import EXTENSOES_VIDEO

    filtro = {"video": ("Vídeos (" + ";".join(f"*{e}" for e in sorted(EXTENSOES_VIDEO)) + ")",),
              "credencial": ("Credencial do Google (*.json)",)}.get(tipos, ("Imagens (*.png;*.jpg;*.jpeg)",))  # fmt: skip
    inicio = pasta or ultima_pasta(tipos)
    r = janela.create_file_dialog(webview.OPEN_DIALOG, directory=inicio, allow_multiple=varios,
                                  file_types=filtro + ("Todos os arquivos (*.*)",))  # fmt: skip
    escolhidos = [str(x) for x in (r or [])]
    if escolhidos:
        lembrar_pasta(tipos, Path(escolhidos[0]).parent)
    return escolhidos


def ultima_pasta(tipos: str = "video") -> str:
    """A pasta da ultima escolha (1.19.1: antes voltava sempre para a pasta videos\\)."""
    from nucleo.comum import PASTA_CANAL, PASTA_VIDEOS, ler_ajustes

    ultima = str(ler_ajustes().get(f"ultima_pasta_{tipos}") or "")
    if ultima and Path(ultima).is_dir():
        return ultima
    return str(PASTA_VIDEOS if PASTA_VIDEOS.exists() else PASTA_CANAL)


def lembrar_pasta(tipos: str, pasta: Path):
    from nucleo.comum import salvar_ajustes

    try:
        salvar_ajustes({f"ultima_pasta_{tipos}": str(pasta)})
    except OSError as e:
        registrar("não consegui lembrar a última pasta", e)


def escolher_pasta() -> Path | None:
    """A caixa de escolher uma pasta (None = cancelou)."""
    import webview

    janela = JANELA["webview"]
    if janela is None:
        raise Aviso("Escolher pasta só funciona na janela do Studio.")
    r = janela.create_file_dialog(webview.FOLDER_DIALOG, directory=ultima_pasta("video"))
    if not r:
        return None
    pasta = Path(r[0] if isinstance(r, (list, tuple)) else r)
    lembrar_pasta("video", pasta)
    return pasta


def escolher_pasta_de_videos(titulo: str = "Escolha a pasta com as partes") -> list:
    """Escolhe uma PASTA e devolve todos os videos dela na ordem das partes (01, 02... pelo numero do nome).
    Para muitas partes: a caixa de escolher arquivos so cabe uns poucos nomes compridos de cada vez."""
    from nucleo.comum import EXTENSOES_VIDEO
    from videos_longos.juntar import ordem_natural

    pasta = escolher_pasta()
    if pasta is None:
        return []
    videos = sorted((a for a in pasta.iterdir() if a.is_file() and a.suffix.lower() in EXTENSOES_VIDEO), key=ordem_natural)
    if not videos:
        raise Aviso(f"Não achei vídeos (mp4, mkv, mov...) na pasta {pasta.name}.")
    return [str(v) for v in videos]


def _arquivo_permitido(caminho: str) -> Path | None:
    """So arquivos da pasta de trabalho e os efeitos sonoros (ou o video original de um projeto ou de uma live da
    retrospectiva), nada de caminho de fora."""
    from nucleo.comum import (
        DADOS_APP,
        PASTA_CANAL,
        PASTA_EFEITOS,
        PASTA_EFEITOS_APP,
        PASTA_MUSICAS,
        PASTA_MUSICAS_APP,
        PASTA_PUBLICAR,
    )
    from nucleo.etapas import lido

    if not caminho:
        return None
    arq = Path(caminho).resolve()
    sons = [PASTA_EFEITOS, PASTA_EFEITOS_APP, PASTA_MUSICAS, PASTA_MUSICAS_APP, DADOS_APP / "sons_para_ouvir",
            DADOS_APP / "temp" / "ouvir"]  # tocar um som antes de escolher  # fmt: skip
    raizes = [p.resolve() for p in (PASTA_CANAL, PASTA_PUBLICAR, *sons)]
    if any(r == arq or r in arq.parents for r in raizes):
        return arq if arq.exists() else None
    dos_projetos = []
    for pasta in PASTA_SHORTS.iterdir() if PASTA_SHORTS.exists() else []:
        projeto = lido(pasta / "projeto.json", ler_json, {}) or {}  # guardado: uma tela pede dezenas de miniaturas
        fontes = projeto.get("fontes") if projeto.get("modo") == "retrospectiva" else None
        dos_projetos += [str(v) for v in (projeto.get("video"), *(f.get("arquivo") for f in fontes or [])) if v]
    if caminho in dos_projetos or any(Path(v).resolve() == arq for v in dos_projetos):
        return arq if arq.exists() else None
    return None


def transcrever_videos(videos: list, longo: bool) -> Tarefa:
    from nucleo.comum import EXTENSOES_VIDEO

    videos = [v for v in videos if Path(v).suffix.lower() in EXTENSOES_VIDEO and Path(v).is_file()]
    if not videos:
        raise Aviso("Só dá para usar vídeos (mp4, mkv, mov...).")
    projeto = nome_seguro(Path(videos[0]).stem) if len(videos) == 1 else ""
    return rodar_script("nucleo.transcrever", *(["--analisar"] if longo else []), *videos, projeto=projeto)


def executar(acao: str, dados: dict) -> dict:
    """O botao que a tela apertou. Devolve {ok, tarefa?, aviso?, texto?}; Aviso vira {aviso: "..."}."""
    from interface_web import (
        abertura,
        canal,
        conferencia,
        cortes,
        do_claude,
        efeitos,
        embalagem,
        envio,
        episodio,
        escolha,
        extras,
        jogos,
        legendas,
        lote,
        mesa,
        novo_video,
        paginas,
        programa,
        prontos,
        prontos_serie,
        qualidade,
        som_do_short,
    )

    p = str(dados.get("p") or "")
    try:
        telas = (programa, prontos_serie, paginas, legendas, extras, abertura, qualidade, efeitos, escolha, episodio, canal, envio, embalagem,
                 conferencia, jogos, mesa, lote, cortes, som_do_short, do_claude, prontos, novo_video)  # (programa e prontos_serie antes: as acoes "config_" dele)
        for modulo in telas:  # as que tem arquivo proprio
            r = modulo.executar(acao, dados)
            if r is not None:
                return {"ok": True, **r}
        if acao == "transcrever":
            return {"ok": True, "tarefa": transcrever(p, str(dados.get("video") or "")).id}
        if acao == "transcrever_longo":
            return {"ok": True, "tarefa": transcrever(p, str(dados.get("video") or ""), longo=True).id}
        if acao == "transcrever_tudo":
            return {"ok": True, "tarefa": transcrever().id}
        if acao == "adicionar_live":
            videos = escolher_arquivos("Escolha o vídeo (ou vários)")
            if not videos:
                return {"ok": True}
            if len(videos) >= 2:  # podem ser partes da mesma live: a tela pergunta (1.19.1: no Início tambem)
                return {"ok": True, "partes": videos}
            return {"ok": True, "tarefa": transcrever_videos(videos, bool(dados.get("longo"))).id}
        if acao == "transcrever_videos":
            return {"ok": True, "tarefa": transcrever_videos(dados.get("videos") or [], bool(dados.get("longo"))).id}
        if acao == "escolher_pasta":
            return {"ok": True, "videos": escolher_pasta_de_videos()}
        if acao == "escolher_videos":
            return {"ok": True, "videos": escolher_arquivos("Escolha os vídeos")}
        if acao == "escolher_imagem":
            return {"ok": True, "arquivos": escolher_arquivos("Escolha a thumb (1280x720)", "imagem", False)}
        if acao == "cortes":
            return {"ok": True, "tarefa": pedir_cortes(p).id}
        if acao == "analisar":
            return {"ok": True, "tarefa": rodar_script("autoedit.analisar", _pasta(p), projeto=p).id}
        if acao == "pedido_cortes":
            texto = texto_pedido_cortes(p)
            return {"ok": True, "texto": texto, "copiado": copiar(texto)}
        if acao == "copiar":
            return {"ok": copiar(str(dados.get("texto") or ""))}
        if acao in ("gerar", "renderizar"):
            _cortes_parados(p)
        if acao == "renderizar_do_zero":
            return {"ok": True, "tarefa": refazer_do_zero(p, int(dados.get("n") or 0)).id}
        if acao == "gerar":
            return {"ok": True, "tarefa": gerar_shorts(p, bool(dados.get("refazer"))).id}
        if acao == "renderizar":
            return {"ok": True, "tarefa": gerar_shorts(p, so=int(dados.get("n") or 0)).id}
        if acao in ("gerar_episodio", "previa_episodio"):  # "episodio": so aquele, numa live separada em varios
            so = int(dados.get("episodio") or 0)
            extra = (["--previa", 600] if acao == "previa_episodio" else []) + (["--episodio", so] if so > 0 else [])
            return {"ok": True, "tarefa": gerar_episodio(p, *extra).id}
        if acao == "link":
            definir_link(p, str(dados.get("link") or ""))
            return {"ok": True}
        if acao == "pasta":
            return {"ok": abrir_pasta_do_projeto(p, str(dados.get("sub") or ""))}
        if acao == "assistir":
            arq = _arquivo_permitido(str(dados.get("caminho") or ""))
            if arq is None:
                raise Aviso("Não achei esse vídeo.")
            return {"ok": abrir(arq)}
        if acao == "excluir_opcoes":
            return {"ok": True, **opcoes_de_excluir(p, str(dados.get("tela") or "shorts"))}
        if acao == "excluir":
            return {"ok": True, "texto": excluir(p, str(dados.get("modo") or "shorts"))}
        if acao == "janela_fechar":  # a resposta da pergunta ao fechar com a edicao automatica rodando
            janela, minimizar = JANELA["webview"], dados.get("como") != "fechar"
            if janela is not None and minimizar:
                janela.minimize()
            elif janela is not None:
                JANELA["pode_fechar"] = True
                parar_para_fechar()
                threading.Timer(0.3, janela.destroy).start()
            return {"ok": True}
        if acao == "parar_todas":
            parar_para_fechar()
            return {"ok": True}
        if acao == "parar":
            return {"ok": parar(str(dados.get("id") or ""))}
        if acao == "responder":
            return {"ok": responder(str(dados.get("id") or ""), str(dados.get("texto") or ""))}
        if acao == "dispensar":
            dispensar(str(dados.get("id") or ""))
            return {"ok": True}
        return {"ok": False, "aviso": "Esse botão ainda não existe na tela nova."}
    except Aviso as e:
        return {"ok": False, "aviso": str(e)}
