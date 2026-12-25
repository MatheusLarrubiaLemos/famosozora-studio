# Janela "Publicar": revisar o titulo, a descricao, as tags, a playlist e o horario de cada video ANTES de
# publicar. Nada vai para o YouTube sem o clique em "Confirmar e publicar".
# Depois do clique: o video entra na fila, o Studio monta o pacote (video, thumb, dados) e manda o pedido para
# o Claude no seu computador (Claude Code + Chrome, ou Cowork), que agenda pelo YouTube Studio.
# Desde a 1.13.0: a miniatura do video (um quadro dele) ao lado do titulo, com o botao "Assistir"; o dia e a hora de
# cada video na lista da esquerda (o titulo grande demais fica vermelho la tambem); o contador do titulo fica em
# destaque quando passa de 100 letras (o limite do YouTube).
# Video longo de serie: a linha SERIE (nome, numero do episodio e dia fixo da semana); "Aplicar" poe o "#N" no titulo,
# agenda no proximo dia fixo e usa a playlist da serie (publicacao/series.py). Short com o video longo junto: o aviso
# diz que o link do longo entra sozinho na descricao.
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from aprendizado import sinais
from interface import tema
from interface.telas import nova_janela
from interface.utilidades import abrir, em_segundo_plano, imagem_do_video
from nucleo.comum import salvar_ajustes
from publicacao import claude_pc, fila, series
from publicacao.horario import agora, iso, ler_caixa, para_caixa, texto_horario
from publicacao.pacote import LIMITE_TITULO, problemas_do_item
from publicacao.rascunhos import ligar_links_dos_shorts, longo_junto, tem_marca

MINI_SHORT = (90, 160)  # a miniatura do Short (em pe)
MINI_LONGO = (192, 108)  # a do video longo (deitada)


class JanelaPublicar:
    def __init__(self, studio, itens: list, parent=None):
        """itens: rascunhos (publicacao.rascunhos) ainda nao gravados na fila."""
        self.studio = studio
        self.itens = itens
        self.atual = None
        self.enviando = False
        pai = parent or studio.raiz
        self.jan = nova_janela(pai)
        self.jan.title("Publicar no YouTube")
        self.jan.configure(bg=tema.FUNDO)
        largura, altura = self.jan.winfo_screenwidth(), self.jan.winfo_screenheight()
        self.jan.geometry(f"{min(1100, largura - 60)}x{min(700, altura - 90)}+30+20")
        self.jan.protocol("WM_DELETE_WINDOW", self.cancelar)

        topo = tk.Frame(self.jan, bg=tema.FUNDO)
        topo.pack(fill="x", padx=20, pady=(16, 4))
        n = len(itens)
        tema.rotulo(topo, "Revisar antes de publicar" + (f"  ({n} vídeos)" if n > 1 else ""), "titulo").pack(
            side="left"
        )
        modo = claude_pc.modo_efetivo()
        tema.rotulo(
            self.jan,
            "Nada vai para o YouTube antes de você clicar em Confirmar.   Vai por: "
            + ("Claude Code + Claude in Chrome (agenda sozinho)" if modo == "claude_code"
               else "Cowork / app do Claude (você cola o pedido)")
            + "  (mude em Configurações > Claude)",
            "secundario", wraplength=1000,
        ).pack(fill="x", padx=20)  # fmt: skip

        corpo = tema.virar_cartao(tk.Frame(self.jan, bg=tema.FUNDO), pady=2)  # 1.18.1: num cartao (baixo: cabe em 768)
        corpo.pack(fill="both", expand=True, padx=20, pady=8)
        self.lista = tk.Listbox(corpo, width=42, activestyle="none", bg=tema.PAINEL_2, fg=tema.TEXTO,
                                selectbackground=tema.SELECAO, selectforeground=tema.TEXTO,
                                highlightthickness=0, borderwidth=0, exportselection=False, font=tema.F_TEXTO)  # fmt: skip
        if n > 1:
            self.lista.pack(side="left", fill="y", padx=(0, 16))
        self.lista.bind("<<ListboxSelect>>", lambda e: self.escolher())
        self._montar_formulario(corpo)

        baixo = tk.Frame(self.jan, bg=tema.FUNDO)
        baixo.pack(fill="x", padx=20, pady=(0, 16))
        self.progresso = ttk.Progressbar(baixo, mode="determinate", maximum=1.0, length=260)
        self.lbl_progresso = tema.rotulo(baixo, "", "secundario")
        self.btn_ok = ttk.Button(baixo, text="Confirmar e publicar", style="Passo.TButton", command=self.confirmar)
        self.btn_ok.pack(side="right")
        ttk.Button(baixo, text="Cancelar", style="Extra.TButton", command=self.cancelar).pack(side="right", padx=8)
        self.jan.bind("<Escape>", lambda e: self.cancelar())
        self.preencher_lista()
        self.lista.selection_set(0)
        self.escolher()

    # ---------------------------------------------------------- formulario
    def _montar_formulario(self, pai):
        f = tk.Frame(pai, bg=tema.FUNDO)
        f.pack(side="left", fill="both", expand=True)
        # em cima: a miniatura (com "Assistir") e, do lado, o tipo, o titulo e a data
        cabeca = tk.Frame(f, bg=tema.FUNDO)
        cabeca.pack(fill="x")
        coluna_mini = tk.Frame(cabeca, bg=tema.FUNDO)
        coluna_mini.pack(side="left", anchor="n", padx=(0, tema.ESP_G))
        self.mini = tk.Label(coluna_mini, bg=tema.CAMPO, width=MINI_SHORT[0] // 8, height=MINI_SHORT[1] // 17)
        self.mini.pack()
        self.btn_assistir = ttk.Button(coluna_mini, text="▶ Assistir", style="Extra.TButton", command=self.assistir)
        self.btn_assistir.pack(fill="x", pady=(tema.ESP_M, 0))
        f = tk.Frame(cabeca, bg=tema.FUNDO)
        f.pack(side="left", fill="both", expand=True, anchor="n")
        self.lbl_tipo = tema.rotulo(f, "", "secao", cor=tema.DESTAQUE_TEXTO)
        self.lbl_tipo.pack(fill="x")

        def campo(titulo):
            tema.rotulo(f, titulo, "secao").pack(fill="x", pady=(10, 2))

        campo("TÍTULO")
        linha = tk.Frame(f, bg=tema.FUNDO)
        linha.pack(fill="x")
        self.titulo = ttk.Entry(linha, font=tema.F_GRANDE)
        self.titulo.pack(side="left", fill="x", expand=True)
        self.lbl_conta = tema.rotulo(linha, "", "pequeno", width=8, anchor="e")
        self.lbl_conta.pack(side="left", padx=(8, 0))
        self.lbl_grande_demais = tk.Label(f, text="", bg=tema.FUNDO, fg=tema.VERMELHO, font=tema.F_TEXTO_NEGRITO,
                                          anchor="w")  # fmt: skip
        self.titulo.bind("<KeyRelease>", lambda e: self.contar())

        campo("DATA E HORA  (horário de Brasília)")
        linha = tk.Frame(f, bg=tema.FUNDO)
        linha.pack(fill="x")
        self.horario = ttk.Entry(linha, width=18, font=tema.F_GRANDE)
        self.horario.pack(side="left")
        self.lbl_dia = tema.rotulo(linha, "", "secundario")
        self.lbl_dia.pack(side="left", padx=10)
        self.horario.bind("<KeyRelease>", lambda e: self.mostrar_dia())
        f = cabeca.master  # o resto (descricao, tags...) ocupa a largura toda

        campo("DESCRIÇÃO")
        self.descricao = tk.Text(f, height=9, wrap="word", font=tema.F_TEXTO, bg=tema.CAMPO, fg=tema.TEXTO,
                                 insertbackground=tema.TEXTO, relief="flat", padx=8, pady=6)  # fmt: skip
        self.descricao.pack(fill="both", expand=True)

        duas = tk.Frame(f, bg=tema.FUNDO)
        duas.pack(fill="x")
        esq, dir_ = tk.Frame(duas, bg=tema.FUNDO), tk.Frame(duas, bg=tema.FUNDO)
        esq.pack(side="left", fill="x", expand=True, padx=(0, 10))
        dir_.pack(side="left", fill="x", expand=True)
        tema.rotulo(esq, "TAGS  (separadas por vírgula)", "secao").pack(fill="x", pady=(10, 2))
        self.tags = ttk.Entry(esq)
        self.tags.pack(fill="x")
        tema.rotulo(dir_, "PLAYLIST  (opcional)", "secao").pack(fill="x", pady=(10, 2))
        self.playlist = ttk.Entry(dir_)
        self.playlist.pack(fill="x")

        self.linha_serie = tk.Frame(f, bg=tema.FUNDO)  # so no video longo
        tema.rotulo(self.linha_serie, "SÉRIE  (opcional: o próximo episódio já vem com o número e o dia certos)",
                    "secao").pack(fill="x", pady=(10, 2))  # fmt: skip
        linha = tk.Frame(self.linha_serie, bg=tema.FUNDO)
        linha.pack(fill="x")
        tema.rotulo(linha, "Nome", "secundario").pack(side="left")
        self.serie_nome = ttk.Combobox(linha, width=22)
        self.serie_nome.pack(side="left", padx=(6, 12))
        self.serie_nome.bind("<<ComboboxSelected>>", lambda e: self.escolheu_serie())
        tema.rotulo(linha, "Episódio nº", "secundario").pack(side="left")
        self.serie_numero = ttk.Spinbox(linha, from_=1, to=9999, width=6)
        self.serie_numero.pack(side="left", padx=(6, 12))
        tema.rotulo(linha, "Dia fixo", "secundario").pack(side="left")
        self.serie_dia = ttk.Combobox(linha, width=14, state="readonly",
                                      values=(series.SEM_DIA,) + series.NOMES_DOS_DIAS)  # fmt: skip
        self.serie_dia.pack(side="left", padx=(6, 12))
        ttk.Button(linha, text="Aplicar no título e na data", style="Extra.TButton",
                   command=self.aplicar_serie).pack(side="left")  # fmt: skip

        self.linha_thumb = tk.Frame(f, bg=tema.FUNDO)
        self.linha_thumb.pack(fill="x", pady=(10, 0))
        self.lbl_thumb = tema.rotulo(self.linha_thumb, "", "secundario")
        self.lbl_thumb.pack(side="left")
        self.btn_thumb = ttk.Button(self.linha_thumb, text="Escolher thumb...", style="Extra.TButton",
                                    command=self.escolher_thumb)  # fmt: skip
        self.lbl_aviso = tk.Label(f, text="", bg=tema.FUNDO, fg=tema.AMARELO, font=tema.F_PEQUENA, anchor="w",
                                  justify="left", wraplength=640)  # fmt: skip
        self.lbl_aviso.pack(fill="x", pady=(6, 0))

    def preencher_lista(self):
        sel = self.lista.curselection()
        self.lista.delete(0, "end")
        for k, item in enumerate(self.itens):
            self.lista.insert("end", f"{texto_horario(item['horario'])}  ·  {fila.titulo_na_lista(item)[:46]}")
            if len(item["titulo"]) > LIMITE_TITULO:  # titulo grande demais: vermelho na lista tambem
                self.lista.itemconfig(k, fg=tema.VERMELHO)
        if sel:
            self.lista.selection_set(sel[0])

    def escolher(self):
        sel = self.lista.curselection()
        if not sel:
            return
        if self.atual is not None and not self.guardar():
            self.lista.selection_clear(0, "end")
            self.lista.selection_set(self.itens.index(self.atual))
            return
        self.atual = self.itens[sel[0]]
        it = self.atual
        self.lbl_tipo.config(text=("SHORT" if it["tipo"] == "short" else "VÍDEO LONGO") + f"  ·  {it['projeto']}")
        for caixa, valor in ((self.titulo, it["titulo"]), (self.horario, para_caixa(it["horario"])),
                             (self.tags, ", ".join(it.get("tags") or [])), (self.playlist, it.get("playlist", ""))):  # fmt: skip
            caixa.delete(0, "end")
            caixa.insert(0, valor)
        self.descricao.delete("1.0", "end")
        self.descricao.insert("1.0", it.get("descricao") or "")
        self.mostrar_serie()
        if it["tipo"] == "short":
            self.lbl_thumb.config(text="Thumb: o YouTube não deixa trocar a thumb de Short pelo computador "
                                  "(fica um quadro do vídeo).")  # fmt: skip
            self.btn_thumb.pack_forget()
        else:
            self.lbl_thumb.config(text=f"Thumb: {it.get('thumb') or 'um quadro do vídeo (thumb.png)'}")
            self.btn_thumb.pack(side="left", padx=10)
        self.contar()
        self.mostrar_dia()
        self.mostrar_miniatura()
        self.mostrar_aviso()

    # ---------------------------------------------------------- serie e link do video longo
    def mostrar_serie(self):
        it = self.atual
        self.descricao.configure(height=9 if it["tipo"] == "short" else 7)  # a linha SERIE ocupa o resto
        if it["tipo"] != "longo":
            self.linha_serie.pack_forget()
            return
        if not self.linha_serie.winfo_manager():
            self.linha_serie.pack(fill="x", before=self.linha_thumb)
        serie = it.get("serie") or {}
        self.serie_nome.configure(values=sorted(series.todas()))
        self.serie_nome.set(serie.get("nome", ""))
        self.serie_numero.set(serie.get("episodio", "") or "")
        self.serie_dia.set(series.nome_do_dia(serie.get("dia")))

    def escolheu_serie(self):
        """Escolheu uma serie que o Studio ja conhece: preenche o proximo numero e o dia fixo dela."""
        conhecida = series.da_serie(self.serie_nome.get())
        if conhecida:
            self.serie_numero.set(int(conhecida.get("episodio") or 0) + 1)
            self.serie_dia.set(series.nome_do_dia(conhecida.get("dia")))

    def serie_das_caixas(self) -> dict | None:
        """A serie que esta nas caixas: {} sem nome; None se o numero do episodio estiver errado."""
        nome = " ".join(self.serie_nome.get().split())
        if not nome:
            return {}
        try:
            numero = int(self.serie_numero.get())
        except ValueError:
            return None
        if numero < 1:
            return None
        return {"nome": nome, "episodio": numero, "dia": series.dia_do_nome(self.serie_dia.get())}

    def aplicar_serie(self):
        it = self.atual
        if it is None or it["tipo"] != "longo" or not self.guardar():
            return
        serie = self.serie_das_caixas()
        if serie is None:
            messagebox.showinfo("Série", "O número do episódio precisa ser 1, 2, 3...", parent=self.jan)
            return
        if serie:
            serie["playlist"] = series.da_serie(serie["nome"]).get("playlist", "")
        series.aplicar(it, serie)
        self.atual = None  # mostra de novo o item (titulo, data e playlist mudaram)
        self.preencher_lista()
        self.lista.selection_clear(0, "end")
        self.lista.selection_set(self.itens.index(it))
        self.escolher()

    def mostrar_aviso(self):
        it = self.atual
        avisos = []
        if it["tipo"] == "short" and tem_marca(it):
            longo = longo_junto(it, self.itens)
            if longo:
                avisos.append("O link do vídeo longo entra sozinho na descrição: o Claude troca "
                              "[link do vídeo longo] pelo link dele quando agendar.")  # fmt: skip
                if it["horario"] < longo["horario"]:
                    avisos.append("Este Short sai antes do vídeo longo: o link só abre quando o longo ficar público.")
            else:
                avisos.append("O vídeo longo deste projeto ainda não tem link, então o Short vai com o link do canal. "
                              "Para ir com o link do longo, publique o episódio junto (Publicar o episódio).")  # fmt: skip
        serie = it.get("serie") if it["tipo"] == "longo" else None
        if serie and f"#{serie.get('episodio')}" not in it["titulo"]:
            avisos.append(f"Clique em 'Aplicar no título e na data' para pôr o #{serie.get('episodio')} no título.")
        self.lbl_aviso.config(text="\n".join(avisos))

    def contar(self):
        n = len(self.titulo.get())
        passou = n > LIMITE_TITULO
        self.lbl_conta.config(text=f"{n}/{LIMITE_TITULO}", fg=tema.VERMELHO if passou else tema.TEXTO_2,
                              font=tema.F_TEXTO_NEGRITO if passou else tema.F_PEQUENA)  # fmt: skip
        if passou:
            self.lbl_grande_demais.config(text=f"O título passou {n - LIMITE_TITULO} letra(s) do limite do YouTube "
                                          f"({LIMITE_TITULO}). Encurte antes de confirmar.")  # fmt: skip
            if not self.lbl_grande_demais.winfo_manager():
                self.lbl_grande_demais.pack(fill="x", pady=(tema.ESP_P, 0), after=self.titulo.master)
        else:
            self.lbl_grande_demais.pack_forget()

    def mostrar_miniatura(self):
        """Um quadro do video ao lado do titulo (feito em segundo plano na primeira vez)."""
        it = self.atual
        if it is None:
            return
        largura, altura = MINI_SHORT if it["tipo"] == "short" else MINI_LONGO
        video = it.get("video")
        existe = bool(video) and Path(video).exists()
        self.btn_assistir.configure(state="normal" if existe else "disabled")
        imagem = imagem_do_video(self.jan, video, largura, altura, self.mostrar_miniatura) if existe else ""
        if imagem:
            self.mini.configure(image=imagem, width=largura, height=altura, text="")
        else:  # sem imagem o Label conta em letras: um quadro vazio do mesmo tamanho
            self.mini.configure(image="", text="sem imagem" if not existe else "", fg=tema.TEXTO_2,
                                font=tema.F_PEQUENA, width=largura // 8, height=altura // 17)  # fmt: skip
        self.mini.imagem = imagem

    def assistir(self):
        if self.atual and self.atual.get("video"):
            abrir(self.atual["video"])

    def mostrar_dia(self):
        try:
            quando = ler_caixa(self.horario.get())
        except ValueError:
            self.lbl_dia.config(text="use dia/mês/ano hora:minuto", fg=tema.AMARELO)
            return
        passou = quando <= agora()
        self.lbl_dia.config(text=texto_horario(quando) + ("  ⚠ já passou" if passou else ""),
                            fg=tema.AMARELO if passou else tema.TEXTO_2)  # fmt: skip

    def escolher_thumb(self):
        arq = filedialog.askopenfilename(title="Escolha a thumb (1280x720)", parent=self.jan,
                                         filetypes=[("Imagens", "*.png *.jpg *.jpeg"), ("Todos", "*.*")])  # fmt: skip
        if arq and self.atual:
            self.atual["thumb"] = arq
            self.lbl_thumb.config(text=f"Thumb: {arq}")

    def guardar(self) -> bool:
        """Passa o que esta nas caixas para o item atual. False se a data estiver errada."""
        it = self.atual
        if it is None:
            return True
        try:
            quando = ler_caixa(self.horario.get())
        except ValueError as e:
            messagebox.showinfo("Data e hora", str(e), parent=self.jan)
            return False
        if it["tipo"] == "longo":
            serie = self.serie_das_caixas()
            if serie is None:
                messagebox.showinfo("Série", "O número do episódio precisa ser 1, 2, 3...", parent=self.jan)
                return False
            if serie:
                it["serie"] = serie
            else:
                it.pop("serie", None)
        it.update(titulo=" ".join(self.titulo.get().split()), horario=iso(quando),
                  descricao=self.descricao.get("1.0", "end-1c").strip(), playlist=self.playlist.get().strip(),
                  tags=[t.strip().lstrip("#") for t in self.tags.get().split(",") if t.strip()])  # fmt: skip
        self.preencher_lista()
        return True

    # ---------------------------------------------------------- confirmar
    def problemas(self) -> list:
        erros = []
        horarios = {}
        for it in self.itens:
            nome = it["titulo"][:40] or it["video"]
            erros += [f"{nome}: {p}" for p in problemas_do_item(it)]
            if fila.na_fila(Path(it["video"])):  # outra revisao (ou o lote) ja mandou este video para a fila
                erros.append(f"{nome}: já está na fila de publicação (veja a tela Publicação)")
            if it["horario"] <= iso(agora()):
                erros.append(f"{nome}: a data e hora já passou")
            if it["tipo"] == "short":
                dia = it["horario"][:10]
                if dia in horarios:
                    erros.append(f"{nome}: dois Shorts no mesmo dia ({dia[8:10]}/{dia[5:7]}). Um por dia.")
                horarios[dia] = True
        return erros

    def confirmar(self):
        if self.enviando or not self.guardar():
            return
        erros = self.problemas()
        if erros:
            messagebox.showinfo("Antes de publicar, arrume:", "\n".join(f"• {e}" for e in erros[:12]), parent=self.jan)
            return
        for it in self.itens:  # lembra a ultima playlist usada (de Short e de video longo) e a serie
            if it.get("playlist"):
                salvar_ajustes({f"ultima_playlist_{it['tipo']}": it["playlist"]})
            series.lembrar(it)
        ligar_links_dos_shorts(self.itens)  # Short + video longo juntos: o Claude poe o link do longo no Short
        self.enviando = True
        self.btn_ok.config(state="disabled", text="Preparando...")
        self.progresso.pack(side="left")
        self.lbl_progresso.pack(side="left", padx=10)
        fila.adicionar(self.itens)
        sinais.ao_postar(self.itens)
        estado = {"k": 0, "f": 0.0}

        def progresso(k, total, fracao):
            estado.update(k=k, f=fracao, total=total)

        def trabalho():
            return claude_pc.preparar(self.itens, progresso)

        def mostrar_progresso():
            if not self.enviando or not self.jan.winfo_exists():
                return
            total = max(1, len(self.itens))
            self.progresso["value"] = (estado["k"] + estado["f"]) / total
            self.lbl_progresso.config(text=f"Montando o pacote {estado['k'] + 1} de {total}...")
            self.jan.after(200, mostrar_progresso)

        mostrar_progresso()
        em_segundo_plano(self.jan, trabalho, self.pacotes_prontos)

    def pacotes_prontos(self, resultado):
        if isinstance(resultado, Exception):
            for it in self.itens:
                fila.atualizar(it["id"], status="erro", erro=f"não consegui montar o pacote: {resultado}")
            self.terminar()
            messagebox.showerror("Publicar", f"Não consegui montar o pacote de postagem:\n{resultado}\n\n"
                                 "Os vídeos ficaram na fila com erro. Confira o espaço no disco e tente de novo pela "
                                 "tela Publicação.", parent=self.studio.raiz)  # fmt: skip
            return
        try:
            r = claude_pc.enviar(self.itens, copiar=self.studio.copiar)
        except (RuntimeError, OSError) as e:
            for it in self.itens:
                fila.atualizar(it["id"], status="erro", erro=str(e))
            self.terminar()
            messagebox.showerror("Publicar", str(e), parent=self.studio.raiz)
            return
        self.terminar()
        if r["modo"] == "cowork":
            messagebox.showinfo("Publicar", r["aviso"], parent=self.studio.raiz)
        else:
            self.studio.notificar(r["aviso"], "info", 9)

    def terminar(self):
        self.enviando = False
        if self.jan.winfo_exists():
            self.jan.destroy()
        self.studio.atualizar()
        self.studio.mostrar("publicacao")

    def cancelar(self):
        if self.enviando:
            return  # ja confirmou: deixa terminar de montar os pacotes
        self.jan.destroy()
