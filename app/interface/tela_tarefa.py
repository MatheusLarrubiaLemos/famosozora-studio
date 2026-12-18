# Tela "Tarefa": no lugar da janela preta (console) do Windows. Desde a 1.9.2, transcrever, gerar Shorts, renderizar
# um Short, gerar o episodio etc. rodam ESCONDIDOS e a saida aparece aqui, dentro do Studio. Desde a 1.13.0:
#   - em cima, grande: o que esta fazendo ("Transcrevendo — parte 2 de 3"), a % numa barra e o tempo que falta
#     (nucleo/progresso.py le as linhas "[k/n] etapa xx%" que os scripts ja escrevem); o titulo em "Abertas agora"
#     mostra a % tambem;
#   - o texto do programa (com as linhas "\r ... 45%" atualizando no lugar) fica recolhido em "Ver detalhes ▸"
#     (abre sozinho quando da erro);
#   - quando o script pergunta algo (input), a tela vem para a frente e aparece a caixa para responder;
#   - no fim: ✓ verde e os botoes do que fazer depois (Abrir a pasta, Assistir, Revisar os Shorts...), ou ✗ vermelho
#     com a frase do erro e "Reportar bug". A tarefa que deu certo sai sozinha de "Abertas agora" depois de 10 min.
#   - "Parar" encerra; no fim avisa no canto (pronto ou erro) e a tela pode ser fechada com Voltar.
# A tela abre "por tras": quem estava na frente (o editor, por exemplo) continua na frente.
import os
import re
import subprocess
import threading
import time
import tkinter as tk
from tkinter import ttk

from interface import tema
from interface.telas import TelaInterna
from nucleo.progresso import Andamento
from nucleo.registro import registrar

SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
NOMES = {"nucleo.transcrever": "Transcrever", "shorts.gerar_shorts": "Gerar Shorts",
         "videos_longos.editar_episodio": "Gerar o episódio", "nucleo.ativar_gpu": "Ativar a placa de vídeo",
         "videos_longos.juntar": "Juntar vídeos"}  # fmt: skip
# redes sociais (1.12.0): nomes das tarefas do robo em "Abertas agora"
NOMES.update({"redes_sociais.postar": "Postar no TikTok e Reels", "redes_sociais.conectar": "Robô: conectar conta"})
# retrospectivas (Fase 6)
NOMES.update({"videos_longos.compilacao": "Montar a retrospectiva", "videos_longos.gerar_compilacao": "Gerar a retrospectiva",
              "videos_longos.preparar_fontes": "Preparar as lives"})  # fmt: skip
# o que aparece grande em cima enquanto roda ("Transcrevendo — parte 2 de 3")
GERUNDIO = {"Transcrever": "Transcrevendo", "Gerar Shorts": "Gerando os Shorts", "Gerar o episódio": "Gerando o episódio",
            "Ativar a placa de vídeo": "Ativando a placa de vídeo", "Juntar vídeos": "Juntando os vídeos",
            "Analisar a live": "Analisando a live", "Montar a retrospectiva": "Montando a retrospectiva",
            "Gerar a retrospectiva": "Gerando a retrospectiva", "Preparar as lives": "Preparando as lives"}  # fmt: skip
# tarefas que enchem o disco: quando terminam, o Studio confere o limite de espaco (nucleo/espaco.py)
PESADAS = ("nucleo.transcrever", "shorts.gerar_shorts", "videos_longos.editar_episodio", "autoedit.analisar",
           "videos_longos.juntar", "videos_longos.gerar_compilacao", "videos_longos.compilacao")  # fmt: skip
FECHAR_SOZINHA_MS = 10 * 60 * 1000  # a tarefa que deu certo sai de "Abertas agora" depois de 10 min


def frase_principal(nome: str) -> str:
    if nome.startswith("Renderizar o Short"):
        return nome.replace("Renderizar", "Renderizando", 1)
    return GERUNDIO.get(nome, nome)


def frase_do_erro(texto: str, codigo) -> str:
    """A frase do erro em portugues: a linha "[ERRO] ..." que o programa escreveu, ou a ultima linha que diz algo."""
    linhas = [x.strip() for x in texto.replace("\r", "\n").splitlines() if x.strip()]
    for linha in reversed(linhas):
        if linha.startswith("[ERRO]"):
            return _traduzir(linha[6:].strip())
    ignorar = ("Traceback", "File ", "Tire um print", "(detalhes em", "Pressione ENTER", "^")
    for linha in reversed(linhas):
        if not linha.startswith(ignorar):
            return _traduzir(linha)[:300]
    return f"O programa parou com erro (código {codigo})."


TRADUCOES = [("No such file or directory", "arquivo ou pasta não encontrado"),
             ("Permission denied", "o Windows não deixou mexer no arquivo (ele está aberto em outro programa?)"),
             ("No space left on device", "o disco está cheio"),
             ("MemoryError", "faltou memória no PC"),
             ("CUDA out of memory", "faltou memória na placa de vídeo"),
             ("Invalid data found when processing input", "o vídeo parece estragado (o ffmpeg não conseguiu ler)")]  # fmt: skip


def _traduzir(frase: str) -> str:
    for ingles, portugues in TRADUCOES:
        if ingles in frase:
            return f"{portugues.capitalize()}.  ({frase[:160]})"
    return frase
_RODANDO = []  # tarefas que ainda nao terminaram (o Studio pergunta antes de fechar e para todas)


def rodando() -> list:
    """As tarefas que ainda estao rodando agora."""
    return [t for t in _RODANDO if t.fim is None and t.proc.poll() is None]


def nome_da_tarefa(modulo: str, args) -> str:
    nome = NOMES.get(modulo, modulo.split(".")[-1].replace("_", " ").capitalize())
    if modulo == "shorts.gerar_shorts" and "--so" in args:
        k = list(args).index("--so")
        if k + 1 < len(args):
            nome = f"Renderizar o Short {args[k + 1]}"
    return nome


class TelaTarefa:
    def __init__(self, studio, cmd: list, nome: str, env: dict, cwd: str):
        self.studio = studio
        self.nome = nome
        self.cmd = list(cmd)
        self.fim = None  # codigo de saida quando terminar
        self.parado = False  # voce clicou em Parar (1.15.2: nao e erro, nao pede para reportar bug)
        self._chegou = time.monotonic()  # quando chegou texto pela ultima vez
        self._resto = ""
        self._pedacos = []  # texto que chegou do processo (a linha de leitura poe aqui; a tela tira)
        self._trava = threading.Lock()
        self.andamento = Andamento(nome)  # 1.13.0: etapa, % e tempo que falta (nucleo/progresso.py)
        nav = studio.navegacao
        antes = nav.visivel
        self.jan = TelaInterna(studio)
        self.jan.title(f"⏳ {nome}")
        self.jan.protocol("WM_DELETE_WINDOW", self.fechar)
        self._montar()
        if antes is not None:  # abre por tras: quem estava na frente continua
            nav.mostrar(antes)
        elif studio.navegacao.visivel is self.jan:
            nav.esconder(self.jan)
            studio.mostrar(studio.tela_atual or "inicio")
        env = dict(env, PYTHONUNBUFFERED="1")
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     env=env, cwd=cwd, creationflags=SEM_JANELA)  # fmt: skip
        _RODANDO.append(self)
        threading.Thread(target=self._ler, daemon=True).start()
        studio.notificar(f"{nome}: rodando (andamento em \"Abertas agora\", à esquerda).", "info", 4)
        self.jan.after(150, self._atualizar)

    # ------------------------------------------------ tela
    def _montar(self):
        j = self.jan
        topo = tk.Frame(j, bg=tema.FUNDO)
        topo.pack(fill="x", padx=tema.ESP_XG, pady=(tema.ESP_G + tema.ESP_P, tema.ESP_M))
        linha = tk.Frame(topo, bg=tema.FUNDO)
        linha.pack(fill="x")
        self.lbl = tk.Label(linha, text=f"{frase_principal(self.nome)}...", bg=tema.FUNDO, fg=tema.TEXTO,
                            font=tema.F_TITULO_2, anchor="w", justify="left")  # fmt: skip
        self.lbl.pack(side="left", fill="x", expand=True)
        self.btn_parar = ttk.Button(linha, text="Parar", style="Extra.TButton", command=self.parar)
        self.btn_parar.pack(side="right")
        numeros = tk.Frame(topo, bg=tema.FUNDO)
        numeros.pack(fill="x", pady=(tema.ESP_M, 0))
        self.lbl_pct = tk.Label(numeros, text="", bg=tema.FUNDO, fg=tema.DESTAQUE_TEXTO, font=tema.F_NUMERO)
        self.lbl_pct.pack(side="left")
        self.lbl_falta = tk.Label(numeros, text="", bg=tema.FUNDO, fg=tema.TEXTO_2, font=tema.F_GRANDE)
        self.lbl_falta.pack(side="left", padx=(tema.ESP_G, 0), pady=(tema.ESP_M, 0))
        self.barra = ttk.Progressbar(topo, mode="indeterminate", maximum=100)
        self.barra.pack(fill="x", pady=(tema.ESP_M, 0), ipady=3)
        self.barra.start(30)
        # o que fazer quando terminar (botoes) ou a frase do erro
        self.area_fim = tk.Frame(topo, bg=tema.FUNDO)
        self.lbl_erro = tk.Label(self.area_fim, text="", bg=tema.FUNDO, fg=tema.VERMELHO, font=tema.F_TEXTO,
                                 anchor="w", justify="left", wraplength=900)  # fmt: skip
        self.botoes_fim = tk.Frame(self.area_fim, bg=tema.FUNDO)
        self.caixa_resposta = tk.Frame(j, bg=tema.FUNDO)
        self.lbl_pergunta = tk.Label(self.caixa_resposta, text="O programa perguntou algo. Resposta:", bg=tema.FUNDO,
                                     fg=tema.AMARELO, font=tema.F_TEXTO_NEGRITO)  # fmt: skip
        self.lbl_pergunta.pack(side="left")
        self.resposta = ttk.Entry(self.caixa_resposta, width=30)
        self.resposta.pack(side="left", padx=tema.ESP_M)
        self.resposta.bind("<Return>", lambda e: self.responder())
        ttk.Button(self.caixa_resposta, text="Enviar", command=self.responder).pack(side="left")
        # o texto do programa: recolhido em "Ver detalhes"
        self.btn_detalhes = tk.Label(j, text="Ver detalhes ▸", bg=tema.FUNDO, fg=tema.TEXTO_2, font=tema.F_TEXTO,
                                     anchor="w", cursor="hand2")  # fmt: skip
        self.btn_detalhes.pack(fill="x", padx=tema.ESP_XG, pady=(tema.ESP_M, 0))
        self.btn_detalhes.bind("<Button-1>", lambda e: self.ver_detalhes(not self.detalhes_abertos))
        self.detalhes_abertos = False
        self.quadro_detalhes = tk.Frame(j, bg=tema.FUNDO)
        self.texto = tk.Text(self.quadro_detalhes, bg=tema.TERMINAL_FUNDO, fg=tema.TERMINAL_TEXTO,
                             insertbackground=tema.TERMINAL_TEXTO, font=tema.F_MONO, relief="flat", wrap="word",
                             state="disabled")  # fmt: skip
        rolagem = ttk.Scrollbar(self.quadro_detalhes, command=self.texto.yview)
        self.texto.configure(yscrollcommand=rolagem.set)
        rolagem.pack(side="right", fill="y")
        self.texto.pack(side="left", fill="both", expand=True)

    def ver_detalhes(self, abrir: bool = True):
        """Mostra (ou recolhe) o texto que o programa escreveu."""
        self.detalhes_abertos = abrir
        self.btn_detalhes.configure(text="Esconder detalhes ▾" if abrir else "Ver detalhes ▸")
        if abrir:
            self.quadro_detalhes.pack(fill="both", expand=True, padx=tema.ESP_XG, pady=(tema.ESP_P, tema.ESP_G))
            self.texto.see("end")
        else:
            self.quadro_detalhes.pack_forget()

    # ------------------------------------------------ processo
    def _ler(self):
        """Linha separada: le a saida do processo aos pedacos (a pergunta do input nao termina com Enter)."""
        try:
            leitor = self.proc.stdout
            while True:
                bloco = leitor.read1(4096) if hasattr(leitor, "read1") else os.read(leitor.fileno(), 4096)
                if not bloco:
                    break
                with self._trava:
                    self._pedacos.append(bloco)
        except Exception as e:
            registrar(f"tarefa {self.nome}: lendo a saída", e)
        self.proc.wait()
        self.fim = self.proc.returncode

    def _atualizar(self):
        try:
            if not self.jan.winfo_exists():
                return
        except tk.TclError:
            return
        with self._trava:
            dados = b"".join(self._pedacos)
            self._pedacos.clear()
        if dados:
            self._escrever(dados.decode("utf-8", errors="replace"))
        if self.fim is not None and not self._pedacos:
            self._terminou()
            return
        if not dados and time.monotonic() - self._chegou > 0.8 and self._parece_pergunta():
            self._perguntou()
        self.jan.after(150, self._atualizar)

    def _escrever(self, texto: str):
        texto = self._resto + texto
        self._resto = ""
        if texto.endswith("\r"):  # pode ser metade de um "\r\n" (Windows): espera o proximo pedaco
            self._resto, texto = "\r", texto[:-1]
        t = self.texto
        t.configure(state="normal")
        for parte in re.split(r"(\r\n|\n|\r)", texto):
            if parte == "\r":  # volta ao comeco da linha: a proxima parte escreve por cima
                t.delete("end-1c linestart", "end-1c")
            elif parte in ("\n", "\r\n"):
                t.insert("end", "\n")
            elif parte:
                t.insert("end", parte)
        linhas = int(t.index("end-1c").split(".")[0])
        if linhas > 3000:  # nao deixa crescer sem fim
            t.delete("1.0", f"{linhas - 3000}.0")
        t.configure(state="disabled")
        t.see("end")
        self._ler_andamento()
        self._chegou = time.monotonic()

    def _ler_andamento(self):
        self.andamento.ler_ultima(self.texto.get("end-4l", "end"))
        r = self.andamento.retrato()
        sub = r["frase"] if r["frase"] != "Trabalhando..." else ""
        self.lbl.configure(text=frase_principal(self.nome) + (f" — {sub}" if sub else "..."))
        pct = self.andamento.pct
        if pct is not None and 0 <= pct <= 100:
            if str(self.barra.cget("mode")) != "determinate":
                self.barra.stop()
                self.barra.configure(mode="determinate")
            self.barra["value"] = pct
            self.lbl_pct.configure(text=f"{pct:.0f}%")
            self.lbl_falta.configure(text=r["texto_falta"])
            self.jan.title(f"⏳ {self.nome} {pct:.0f}%")

    def _parece_pergunta(self) -> bool:
        """input() esperando: a ultima linha termina em ": " ou "? " e nada mais chegou faz quase 1 s."""
        ultima = self.texto.get("end-1c linestart", "end-1c")
        return ultima.endswith(" ") and ultima.rstrip().endswith((":", "?"))

    def _perguntou(self):
        if not self.caixa_resposta.winfo_ismapped():
            pergunta = self.texto.get("end-1c linestart", "end-1c").strip()
            self.lbl_pergunta.configure(text=f"O programa perguntou: {pergunta[-120:]}" if pergunta
                                        else "O programa perguntou algo. Resposta:")  # fmt: skip
            self.caixa_resposta.pack(fill="x", padx=tema.ESP_XG, pady=(tema.ESP_P, tema.ESP_M),
                                     before=self.btn_detalhes)  # fmt: skip
            self.studio.navegacao.mostrar(self.jan)
            self.studio.notificar(f"{self.nome}: o programa está perguntando algo.", "aviso", 6)
        self.resposta.focus_set()

    def responder(self):
        texto = self.resposta.get()
        self.resposta.delete(0, "end")
        self.caixa_resposta.pack_forget()
        try:
            self.proc.stdin.write((texto + "\n").encode("utf-8"))
            self.proc.stdin.flush()
        except OSError:
            pass
        self._escrever(texto + "\n")

    def _terminou(self):
        if self in _RODANDO:
            _RODANDO.remove(self)
        self.barra.stop()
        self.btn_parar.configure(state="disabled")
        self.btn_parar.pack_forget()  # terminou: nao tem o que parar
        self.caixa_resposta.pack_forget()
        self.area_fim.pack(fill="x", pady=(tema.ESP_G, 0))
        if self.fim == 0:
            self.barra.configure(mode="determinate")
            self.barra["value"] = 100
            self.lbl.configure(text=f"✓ {self.nome}: pronto", fg=tema.VERDE)
            self.lbl_pct.configure(text="100%", fg=tema.VERDE)
            self.lbl_falta.configure(text="")
            self.jan.title(f"✔ {self.nome}")
            self.studio.notificar(f"{self.nome}: pronto.", "ok", 5)
            self._botoes_depois()
            if "videos_longos.juntar" in self.cmd and "--transcrever" in self.cmd:  # "Juntar e transcrever"
                for _rotulo, comando in self.acoes_depois()[:1]:
                    comando()
            self.jan.after(FECHAR_SOZINHA_MS, self._fechar_sozinha)
        elif self.parado:  # voce parou: so avisa (antes aparecia "deu erro" e o botao de reportar bug)
            self.lbl.configure(text=f"■ {self.nome}: parado", fg=tema.TEXTO_2)
            self.lbl_pct.master.pack_forget()
            self.barra.pack_forget()
            self.lbl_falta.configure(text="")
            self.jan.title(f"■ {self.nome}")
            self.studio.notificar(f"{self.nome}: parado. O que já tinha terminado fica salvo; dá para começar de novo.",
                                  "info", 6)  # fmt: skip
        else:
            frase = frase_do_erro(self.texto.get("1.0", "end"), self.fim)
            self.erro = frase
            self.lbl.configure(text=f"✗ {self.nome}: deu erro", fg=tema.VERMELHO)
            self.lbl_pct.master.pack_forget()  # a % e a barra nao dizem mais nada
            self.barra.pack_forget()
            self.lbl_erro.configure(text=frase)
            self.lbl_erro.pack(fill="x", pady=(0, tema.ESP_M))
            self.jan.title(f"✖ {self.nome}")
            self.studio.notificar(f"{self.nome}: deu erro. Abra em \"Abertas agora\" para ver.", "erro", 8)
            from interface import reportar_bug

            self._botao_fim("Reportar bug", lambda: reportar_bug.abrir(self.jan), principal=True)
            self.ver_detalhes(True)  # com erro, o texto do programa abre sozinho
        self.botoes_fim.pack(fill="x")
        try:
            self.studio.pedir_atualizacao()
        except Exception:
            pass
        if any(m in self.cmd for m in PESADAS) and hasattr(self.studio, "conferir_espaco"):
            self.studio.conferir_espaco()  # o disco pode ter enchido: confere o limite de espaco (em segundo plano)

    def _botao_fim(self, texto, comando, principal=False):
        ttk.Button(self.botoes_fim, text=texto, style="Passo.TButton" if principal else "Extra.TButton",
                   command=comando).pack(side="left", padx=(0, tema.ESP_M))  # fmt: skip

    def acoes_depois(self) -> list:
        """[(rotulo, comando)] do que da para fazer depois que a tarefa deu certo (o primeiro e o principal)."""
        from pathlib import Path

        from interface.utilidades import abrir
        from nucleo.comum import PASTA_SHORTS, nome_seguro

        modulo = next((self.cmd[k + 1] for k, a in enumerate(self.cmd[:-1]) if a == "-m"), "")
        args = self.cmd[self.cmd.index(modulo) + 1 :] if modulo in self.cmd else []
        arqs = [a for a in args if not str(a).startswith("--")]
        acoes = []
        if modulo == "videos_longos.editar_episodio":
            arq = self.episodio_gerado()
            if arq:
                acoes.append(("▶ Assistir o episódio", lambda: abrir(arq)))
            if arqs:
                pasta = Path(arqs[0])
                acoes.append(("Abrir a pasta", lambda: abrir(pasta / "episodio" if (pasta / "episodio").exists()
                                                             else pasta)))  # fmt: skip
        elif modulo == "shorts.gerar_shorts" and arqs:
            pasta = Path(arqs[0])
            if "--so" in args:
                k = args.index("--so")
                n = int(args[k + 1]) if k + 1 < len(args) and str(args[k + 1]).isdigit() else 0
                feito = next(iter(sorted((pasta / "prontos").glob(f"{n:02d} - *.mp4"))), None) if n else None
                if feito:
                    acoes.append(("▶ Assistir", lambda: abrir(feito)))
            else:
                acoes.append(("Revisar os Shorts", lambda: self._revisar_shorts(pasta)))
            acoes.append(("Abrir a pasta", lambda: abrir(pasta / "prontos" if (pasta / "prontos").exists() else pasta)))
        elif modulo == "videos_longos.compilacao" and arqs:
            pasta = Path(arqs[0])
            acoes.append(("Revisar a retrospectiva", lambda: self._revisar_retrospectiva(pasta)))
        elif modulo == "videos_longos.gerar_compilacao" and arqs:
            from publicacao.rascunhos import episodio_do_projeto

            pasta = Path(arqs[0])
            arq = episodio_do_projeto(pasta)
            if arq:
                acoes.append(("▶ Assistir a retrospectiva", lambda: abrir(arq)))
            acoes.append(("Abrir a pasta", lambda: abrir(pasta / "episodio" if (pasta / "episodio").exists()
                                                         else pasta)))  # fmt: skip
        elif modulo == "videos_longos.juntar" and arqs:
            saida = Path(arqs[0])
            acoes.append(("Transcrever e analisar agora", lambda: self._transcrever_juntado(saida)))
            acoes.append(("Abrir a pasta", lambda: abrir(saida.parent)))
        elif modulo == "nucleo.transcrever":
            videos = [Path(a) for a in arqs]
            if len(videos) == 1:
                pasta = PASTA_SHORTS / nome_seguro(videos[0].stem)
                acoes.append(("Ver na aba Shorts", lambda: self.studio.mostrar("shorts", pasta.name)))
                if "--analisar" in args:
                    acoes.insert(0, ("Ver em Vídeos longos", lambda: self.studio.mostrar("longos", pasta.name)))
                acoes.append(("Abrir a pasta", lambda: abrir(pasta)))
            else:
                acoes.append(("Ver na aba Shorts", lambda: self.studio.mostrar("shorts")))
        return acoes

    def _transcrever_juntado(self, saida):
        """Depois de juntar: transcreve e analisa o video novo (uma vez so, mesmo clicando de novo)."""
        if getattr(self, "_ja_transcreveu", False):
            return
        self._ja_transcreveu = True
        from interface.utilidades import rodar_script

        rodar_script("nucleo.transcrever", "--analisar", saida)

    def _revisar_retrospectiva(self, pasta):
        from interface.janela_retrospectiva import JanelaRetrospectiva

        JanelaRetrospectiva.abrir(self.studio, pasta)

    def _revisar_shorts(self, pasta):
        from interface.editor_legendas import EditorLegendas

        info = (getattr(self.studio, "projetos", {}) or {}).get(pasta.name)
        if info:
            EditorLegendas.abrir(self.studio, info)
        else:
            self.studio.mostrar("shorts")

    def _botoes_depois(self):
        for k, (texto, comando) in enumerate(self.acoes_depois()):
            self._botao_fim(texto, comando, principal=k == 0)

    def _fechar_sozinha(self):
        """Deu certo ha 10 min: sai de "Abertas agora". Se ela estiver na frente agora, espera mais 1 min."""
        try:
            if not self.jan.winfo_exists():
                return
        except tk.TclError:
            return
        if self.studio.navegacao.visivel is self.jan:
            self.jan.after(60 * 1000, self._fechar_sozinha)
            return
        self.jan.destroy()

    def episodio_gerado(self):
        """Se esta tarefa gerou o episodio inteiro (nao a previa nem a emenda): o arquivo dele. Senao None."""
        from pathlib import Path

        from publicacao.rascunhos import episodio_do_projeto

        if "videos_longos.editar_episodio" not in self.cmd:
            return None
        args = [str(a) for a in self.cmd[self.cmd.index("videos_longos.editar_episodio") + 1 :]]
        if not args:
            return None
        if "--episodio" in args:  # live separada em episodios: o primeiro que esta tarefa gerou (episodio\epK)
            k = args.index("--episodio")
            numero = (args[k + 1] if k + 1 < len(args) else "").split(",")[0]
            if not numero.isdigit() or any(a.startswith("--") for a in args[1:k] + args[k + 2 :]):
                return None
            return episodio_do_projeto(Path(args[0]) / "episodio" / f"ep{numero}", direto=True)
        if any(a.startswith("--") for a in args[1:]):
            return None  # previa ou emenda
        # live separada em episodios e gerada inteira: o primeiro episodio
        return episodio_do_projeto(Path(args[0])) or episodio_do_projeto(Path(args[0]) / "episodio" / "ep1", True)

    def parar(self):
        """Encerra a tarefa E os programas que ela abriu (o ffmpeg do episodio, por exemplo). So o terminate()
        deixava o ffmpeg rodando escondido no Windows, segurando o arquivo do pedaco que estava fazendo."""
        if self.fim is None:
            self.parado = True
            if os.name == "nt":
                try:
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)], capture_output=True,
                                   timeout=15, creationflags=SEM_JANELA)  # fmt: skip
                except (OSError, subprocess.SubprocessError):
                    pass
            try:
                self.proc.terminate()
            except OSError:
                pass

    def fechar(self):
        if self.fim is None:
            from tkinter import messagebox

            if not messagebox.askyesno("Tarefa", f"\"{self.nome}\" ainda está rodando.\n\nParar e fechar?",
                                       parent=self.jan):  # fmt: skip
                return
            self.parar()
        self.jan.destroy()
