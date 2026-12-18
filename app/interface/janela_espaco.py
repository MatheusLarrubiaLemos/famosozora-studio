# Tela "Liberar espaco": mostra quanto o Studio esta usando (projetos + lives originais) contra o limite do
# config.json ("limite_espaco_gb") e o espaco livre do disco, e a lista dos projetos do MAIS ANTIGO para o mais novo
# (ultimo uso), cada um com caixinhas por categoria: Copia leve do editor, Episodio, Shorts, Video original e Projeto
# inteiro. Ja vem marcado o que nucleo/espaco.sugerir propoe; o que esta na fila de publicacao (agendado/enviando,
# ainda nao saiu) aparece desmarcado e com aviso; projeto com tarefa rodando fica travado.
# "Mandar para a Lixeira" roda em segundo plano (nucleo/limpeza.py; o Windows pode segurar um arquivo aberto: a
# Lixeira ja tenta de novo, e o que nao foi aparece no fim) e leva junto os pacotes de publicacao (publicar\) dos
# videos daqui que ja estao no ar. Nada e apagado de vez.
# Abre pelo aviso do Inicio, pelas Configuracoes (Espaco em disco) e pelo botao direito da lista de projetos.
import tkinter as tk
from tkinter import messagebox, ttk

from interface import tema
from interface.telas import nova_janela
from interface.utilidades import em_segundo_plano
from nucleo import espaco, limpeza
from nucleo.registro import registrar

ORDEM = ("copia_leve", "episodio", "shorts", "original")  # as caixinhas de cada projeto (+ "Projeto inteiro")
LEMBRETE = "O espaço só volta quando você esvaziar a Lixeira do Windows."


class JanelaEspaco:
    def __init__(self, studio, projeto: str | None = None):
        """projeto = nome do projeto para mostrar primeiro (veio do botao direito da lista)."""
        self.studio = studio
        self.projeto_inicial = projeto
        self.retrato = None
        self.marcados = {}  # (str(pasta), categoria) -> BooleanVar
        self.caixas = []
        self.cartoes = {}
        self.trabalhando = False
        self.jan = nova_janela(studio.raiz)
        self.jan.title("Liberar espaço")
        self.jan.configure(bg=tema.FUNDO)
        estilo = ttk.Style(self.jan)
        estilo.configure("Cartao.TCheckbutton", background=tema.PAINEL, foreground=tema.TEXTO)
        estilo.map("Cartao.TCheckbutton", background=[("active", tema.PAINEL)])
        self._montar()
        self.jan.bind("<Escape>", lambda e: self.fechar())
        self.carregar()

    # ---------------------------------------------------------- tela
    def _montar(self):
        q = tema.quadro(self.jan, padx=tema.ESP_XG, pady=tema.ESP_G)
        q.pack(fill="both", expand=True)
        tema.rotulo(q, "Liberar espaço", "titulo").pack(fill="x")
        self.lbl_uso = tema.rotulo(q, "Medindo o espaço dos projetos...", "subtitulo")
        self.lbl_uso.pack(fill="x", pady=(tema.ESP_M, tema.ESP_P))
        self.barra = ttk.Progressbar(q, mode="determinate", maximum=100)
        self.barra.pack(fill="x")
        self.lbl_disco = tema.rotulo(q, "", "secundario")
        self.lbl_disco.pack(fill="x", pady=(tema.ESP_P, 0))
        tema.rotulo(q, "Do projeto mais antigo para o mais novo. Já vem marcado o que o Studio sugere: a cópia leve "
                    "do editor (ele refaz sozinho), o que já foi publicado e, por último, a live original de projeto "
                    "todo publicado. O que está na fila de publicação nunca vem marcado.", "secundario",
                    wraplength=900).pack(fill="x", pady=(tema.ESP_M, tema.ESP_M))  # fmt: skip

        # rodape primeiro (fica sempre embaixo, mesmo com a lista comprida)
        rodape = tema.quadro(q)
        rodape.pack(side="bottom", fill="x", pady=(tema.ESP_M, 0))
        self.lbl_total = tema.rotulo(rodape, "", "negrito")
        self.lbl_total.pack(side="left", fill="x", expand=True)
        self.btn = ttk.Button(rodape, text="Mandar para a Lixeira", style="Passo.TButton", command=self.confirmar)
        self.btn.pack(side="right")
        self.btn.state(["disabled"])
        ttk.Button(rodape, text="Fechar", style="Extra.TButton", command=self.fechar).pack(side="right",
                                                                                          padx=tema.ESP_M)  # fmt: skip
        tema.rotulo(q, LEMBRETE, "secundario").pack(side="bottom", fill="x")

        lista = tema.quadro(q)
        lista.pack(fill="both", expand=True)
        self.fundo = tk.Canvas(lista, bg=tema.FUNDO, highlightthickness=0)
        rolar = ttk.Scrollbar(lista, command=self.fundo.yview)
        self.fundo.configure(yscrollcommand=rolar.set)
        rolar.pack(side="right", fill="y")
        self.fundo.pack(side="left", fill="both", expand=True)
        self.corpo = tema.quadro(self.fundo)
        janela = self.fundo.create_window(0, 0, window=self.corpo, anchor="nw")
        self.corpo.bind("<Configure>", lambda e: self.fundo.configure(scrollregion=self.fundo.bbox("all")))
        self.fundo.bind("<Configure>", lambda e: self.fundo.itemconfigure(janela, width=e.width - tema.ESP_M))
        self.fundo.bind("<Enter>", lambda e: self.fundo.bind_all("<MouseWheel>", lambda ev: self.fundo.yview_scroll(
            int(-ev.delta / 120), "units")))  # fmt: skip
        self.fundo.bind("<Leave>", lambda e: self.fundo.unbind_all("<MouseWheel>"))

    def carregar(self):
        """Mede tudo em segundo plano (varre as pastas) e monta a lista."""
        self.lbl_uso.config(text="Medindo o espaço dos projetos...")
        pastas = [i["pasta"] for i in self.studio.projetos.values()]
        try:
            rodando = self.studio.projetos_rodando()
        except Exception as e:
            registrar("liberar espaço: tarefas rodando", e)
            rodando = set()
        em_segundo_plano(self.jan, lambda: espaco.retrato(pastas, rodando=rodando), self._carregou)

    def _viva(self) -> bool:
        try:
            return bool(self.jan.winfo_exists())
        except tk.TclError:
            return False

    def _carregou(self, r):
        if not self._viva():
            return
        if isinstance(r, Exception):
            registrar("liberar espaço: não consegui medir", r)
            self.lbl_uso.config(text=f"Não consegui medir o espaço: {r}", fg=tema.VERMELHO)
            return
        self.retrato = r
        for w in self.corpo.winfo_children():
            w.destroy()
        self.marcados.clear()
        self.caixas.clear()
        self.cartoes.clear()
        limite = r["limite"]
        if limite:
            self.lbl_uso.config(text=f"Usando {espaco.gb_txt(r['total'])} de {espaco.gb_txt(limite)}",
                                fg=tema.AMARELO if r["passou"] else tema.TEXTO)  # fmt: skip
            self.barra.configure(value=min(100.0, 100.0 * r["total"] / limite))
        else:
            self.lbl_uso.config(text=f"Usando {espaco.gb_txt(r['total'])} (sem limite)", fg=tema.TEXTO)
            self.barra.configure(value=0)
        disco = f"Disco: {espaco.gb_txt(r['livre'])} livres"
        if r["pouco_livre"]:
            disco += f" (menos que os {espaco.gb_txt(r['minimo'])} do aviso: gerar um episódio longo pode não caber)"
        self.lbl_disco.config(text=disco, fg=tema.AMARELO if r["pouco_livre"] else tema.TEXTO_2)
        sugeridos = {(str(pasta), cat) for pasta, cat, _ in r["sugestao"]}
        if not r["projetos"]:
            tema.rotulo(self.corpo, "Nenhum projeto na pasta de trabalho.", "secundario").pack(fill="x")
        for p in r["projetos"]:
            self._cartao(p, sugeridos)
        self.atualizar_total()
        if self.projeto_inicial in self.cartoes:
            self.jan.after(100, lambda: self._mostrar_projeto(self.projeto_inicial))

    def _cartao(self, p: dict, sugeridos: set):
        uso, sit, chave = p["uso"], p["situacao"], str(p["pasta"])
        destaque = p["nome"] == self.projeto_inicial
        c = tk.Frame(self.corpo, bg=tema.PAINEL, highlightbackground=tema.DESTAQUE if destaque else tema.BORDA,
                     highlightthickness=1, padx=tema.ESP_G, pady=tema.ESP_M)  # fmt: skip
        c.pack(fill="x", pady=(0, tema.ESP_M))
        self.cartoes[p["nome"]] = c
        topo = tema.quadro(c, fundo=tema.PAINEL)
        topo.pack(fill="x")
        tema.rotulo(topo, p["nome"], "negrito", fundo=tema.PAINEL).pack(side="left")
        cor = {"publicado": tema.VERDE, "agendado": tema.AMARELO}.get(sit["codigo"], tema.TEXTO_2)
        tema.rotulo(topo, f"   {sit['texto']}", "texto", cor=cor, fundo=tema.PAINEL).pack(side="left")
        resto = f"  ·  resto do projeto {limpeza.tamanho_txt(uso['resto'])}" if uso["resto"] else ""
        tema.rotulo(topo, f"último uso: {espaco.ha_quanto_tempo(p['ultimo_uso'])}{resto}", "secundario",
                    fundo=tema.PAINEL).pack(side="right")  # fmt: skip
        travado = bool(p.get("rodando"))
        aviso = ""
        if travado:
            aviso = "Tem uma tarefa rodando neste projeto: espere ela terminar para liberar espaço aqui."
        elif sit["pendentes"]:
            aviso = self.studio.aviso_da_fila([p["pasta"]]) or "⚠ Tem vídeo daqui na fila de publicação."
        if aviso:
            tk.Label(c, text=aviso, bg=tema.PAINEL, fg=tema.AMARELO, font=tema.F_PEQUENA, justify="left", anchor="w",
                     wraplength=860).pack(fill="x", pady=(tema.ESP_P, 0))  # fmt: skip
        caixas = tema.quadro(c, fundo=tema.PAINEL)
        caixas.pack(fill="x", pady=(tema.ESP_P, 0))
        categorias = [cat for cat in ORDEM if uso.get(cat)]
        if uso["projeto"]:
            categorias.append("projeto")
        for cat in categorias:
            tamanho = uso["projeto"] if cat == "projeto" else uso[cat]
            nome = "Projeto inteiro" if cat == "projeto" else espaco.NOMES[cat]
            var = tk.BooleanVar(master=self.jan, value=(chave, cat) in sugeridos and not travado)
            caixa = ttk.Checkbutton(caixas, text=f"{nome} ({limpeza.tamanho_txt(tamanho)})", variable=var,
                                    style="Cartao.TCheckbutton", command=self.atualizar_total)  # fmt: skip
            caixa.pack(side="left", padx=(0, tema.ESP_G))
            if travado:
                caixa.state(["disabled"])
            self.marcados[(chave, cat)] = var
            self.caixas.append(caixa)

    def _mostrar_projeto(self, nome: str):
        """Rola a lista ate o projeto que veio do botao direito."""
        c = self.cartoes.get(nome)
        if c is None or not self._viva():
            return
        self.corpo.update_idletasks()
        altura = max(1, self.corpo.winfo_height())
        self.fundo.yview_moveto(max(0.0, c.winfo_y() / altura))

    # ---------------------------------------------------------- escolha
    def escolha(self) -> set:
        return {k for k, var in self.marcados.items() if var.get()}

    def liberado(self) -> int:
        if not self.retrato:
            return 0
        return espaco.liberado_pela_escolha(self.retrato["projetos"], self.escolha())

    def atualizar_total(self):
        """'Vai liberar 48 GB -> fica 114 GB de 150 GB' (muda a cada caixinha marcada)."""
        if not self.retrato:
            return
        r = self.retrato
        livre = self.liberado()
        fica = max(0, r["total"] - livre)
        texto = f"Vai liberar {espaco.gb_txt(livre)} → fica {espaco.gb_txt(fica)}"
        if r["limite"]:
            texto += f" de {espaco.gb_txt(r['limite'])}"
        self.lbl_total.config(text=texto if livre else "Marque o que mandar para a Lixeira.")
        if not self.trabalhando:
            self.btn.state(["!disabled"] if livre else ["disabled"])

    # ---------------------------------------------------------- mandar para a Lixeira
    def confirmar(self):
        escolha = self.escolha()
        if not escolha or self.trabalhando or not self.retrato:
            return
        projetos = {str(p["pasta"]): p for p in self.retrato["projetos"]}
        perigosos = [projetos[ch]["nome"] for ch, cat in escolha if cat in ("original", "projeto") and ch in projetos]
        if perigosos and not messagebox.askyesno(
            "Liberar espaço",
            "Vão para a Lixeira lives originais ou projetos inteiros de:\n"
            + "\n".join(f"• {n}" for n in sorted(set(perigosos))[:8])
            + "\n\nDá para restaurar pela Lixeira, mas só até ela ser esvaziada. Continuar?",
            icon="warning", parent=self.jan,
        ):  # fmt: skip
            return
        pedidos = []  # (projeto, [categorias]) na ordem da lista
        for p in self.retrato["projetos"]:
            cats = [cat for cat in (*ORDEM, "projeto") if (str(p["pasta"]), cat) in escolha]
            if cats:
                pedidos.append((p, cats))
        self.trabalhando = True
        self.btn.state(["disabled"])
        self.lbl_total.config(text="Mandando para a Lixeira...")
        em_segundo_plano(self.jan, lambda: mandar(pedidos), self._terminou)

    def _terminou(self, r):
        from publicacao.pacote import marcar_pacotes_limpos

        self.trabalhando = False
        if isinstance(r, Exception):
            registrar("liberar espaço", r)
            r = (0, [f"Deu erro: {r}"], [])
        liberado, erros, pacotes = r
        marcar_pacotes_limpos([id_ for id_, ok, _ in pacotes if ok])  # (a fila e anotada aqui, na linha da tela)
        espaco.limpar_cache()
        self.studio.atualizar()
        if liberado:
            self.studio.notificar(f"{espaco.gb_txt(liberado)} foram para a Lixeira. {LEMBRETE}", "ok", 8)
        if erros:
            messagebox.showerror("Liberar espaço", "Não consegui mandar tudo para a Lixeira (algum vídeo aberto no "
                                 "player?):\n\n" + "\n".join(erros[:8]), parent=self.jan)  # fmt: skip
        self.studio.conferir_espaco()
        if self._viva():
            self.carregar()

    def fechar(self):
        try:
            self.fundo.unbind_all("<MouseWheel>")
        except tk.TclError:
            pass
        self.jan.destroy()


def mandar(pedidos: list) -> tuple:
    """Em segundo plano: manda cada escolha para a Lixeira. pedidos = [(projeto de espaco.ler_projetos,
    [categorias])]. Devolve (bytes liberados, [erros], [(id, ok, bytes)] dos pacotes de publicacao)."""
    from publicacao import fila
    from publicacao.pacote import mandar_pacotes_para_lixeira, pacotes_dos_videos

    liberado, erros, levados = 0, [], []
    for p, cats in pedidos:
        pasta, uso = p["pasta"], p["uso"]
        if "projeto" in cats:
            modo = "tudo" if "original" in cats else "projeto"
            itens = limpeza.itens_para_excluir(pasta, modo)
            try:
                liberado += limpeza.excluir_projeto(pasta, modo)
                levados += itens
            except OSError as e:
                erros.append(str(e))
            continue
        for cat in cats:
            itens = espaco.itens_da_categoria(pasta, cat)
            if not itens:
                continue
            if limpeza.mandar_para_lixeira(itens):
                liberado += uso.get(cat) or 0
                levados += itens
            else:
                erros.append(f"“{p['nome']}”: {espaco.NOMES[cat].lower()} não foi.")
    pacotes = []
    if levados:  # os pacotes de publicacao dos videos daqui que ja estao no ar (o video do pacote e o mesmo arquivo)
        try:
            pares = pacotes_dos_videos(fila.itens(), levados)
            pacotes = mandar_pacotes_para_lixeira(pares) if pares else []
        except Exception as e:
            registrar("liberar espaço: pacotes de publicação", e)
        liberado += sum(b for _, ok, b in pacotes if ok)
        erros += ["Um pacote de publicação não foi para a Lixeira (algum arquivo aberto?)."
                  for _, ok, _ in pacotes if not ok]  # fmt: skip
    return liberado, erros, pacotes
