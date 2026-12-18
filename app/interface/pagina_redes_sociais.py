# Tela "Reels e TikTok" (1.12.0): os Shorts que ja sairam no YouTube aparecem aqui no dia em que saem, e um clique em
# "Postar no TikTok e Reels" manda o robo do Studio postar nas duas redes com o mesmo titulo e descricao do YouTube.
#   - a lista vem de redes_sociais/lista.py (le a fila do YouTube + redes_sociais.json); esta tela so mostra e manda;
#   - o robo roda num processo separado (redes_sociais.postar, pela tela Tarefa); a tela confere o estado sozinha
#     (a cada 5 s com a aba aberta, a cada 60 s escondida) e avisa no canto;
#   - "⚙ Contas" abre a tela Contas do robo (login, testar sem postar, ajustes, apagar o login).
# Atencao: NAO criar metodos "excluir" + "selecionados" aqui (a tecla Delete da janela principal chamaria eles).
import tkinter as tk
import webbrowser
from datetime import datetime
from tkinter import messagebox, ttk

from interface import telas, tema
from interface.dica import dica
from interface.menus import ligar_botao_direito, montar_menu
from interface.utilidades import PASTA_APP, abrir, em_segundo_plano, mostrar_na_pasta, primeiro_existente, rodar_script
from nucleo.comum import carregar_config, salvar_config
from nucleo.registro import registrar
from publicacao import fila
from publicacao.horario import agora, texto_horario
from redes_sociais import estado, legenda, lista
from redes_sociais.estado import NOME_REDE, REDES

ARQ_REDES = primeiro_existente(PASTA_APP / "REDES SOCIAIS.md", PASTA_APP / "docs" / "REDES SOCIAIS.md")
TEXTO_STATUS = {"pendente": "—", "postando": "⏳ postando...", "postado": "✓ postado", "erro": "⚠ erro",
                "conferir": "? conferir", "precisa_login": "entrar de novo", "pulado": "pulado"}  # fmt: skip
ABERTA_MS = 5000
ESCONDIDA_MS = 60000
AVISO_RISCO = ("O robô usa os sites do TikTok e do Instagram como você usaria. Isso pode ir contra as regras deles "
               "sobre automação. Com 1 post por dia o risco é baixo, mas não é zero.")  # fmt: skip


def tem_robo() -> bool:
    from redes_sociais.navegador import tem_biblioteca

    return tem_biblioteca()


class PaginaRedesSociais(tk.Frame):
    def __init__(self, studio, pai):
        super().__init__(pai, bg=tema.FUNDO)
        self.studio = studio
        self.mais_antigos = False
        self.mostrar_escondidos_ = False
        self.linhas = []
        self.tarefa = None  # o processo do robo que esta pagina mandou rodar (para avisar quando termina)
        self.ids_da_tarefa = []
        self.biblioteca = tem_robo()
        topo = tema.quadro(self)
        topo.pack(fill="x", padx=tema.ESPACO * 2, pady=(tema.ESP_XG, tema.ESPACO / 2))
        tema.rotulo(topo, "Reels e TikTok", "titulo").pack(side="left")
        tema.rotulo(topo, "   o mesmo Short do YouTube, com um clique", "secundario").pack(side="left", pady=(8, 0))
        # os botoes ficam numa linha propria (cabe num notebook de 1366x768 com o titulo do Short no botao)
        botoes = tema.quadro(self)
        botoes.pack(fill="x", padx=tema.ESPACO * 2, pady=(0, tema.ESPACO / 2))
        self.btn_postar = ttk.Button(botoes, text="▶ Postar no TikTok e Reels", style="Passo.TButton",
                                     command=self.postar)  # fmt: skip
        self.btn_postar.pack(side="left")
        self.dica_postar = dica(self.btn_postar, "")
        ttk.Button(botoes, text="⚙ Contas", command=self.abrir_contas).pack(side="left", padx=8)
        self.btn_antigos = ttk.Button(botoes, text="Mostrar mais antigos", command=self.alternar_antigos)
        self.btn_antigos.pack(side="left")
        self.lbl_contas = tema.rotulo(self, "", "texto")
        self.lbl_contas.pack(fill="x", padx=tema.ESPACO * 2)
        tema.rotulo(self, "Os Shorts aparecem aqui no dia em que saem no YouTube. Clique em Postar: o Studio posta no "
                    "TikTok e no Reels com o mesmo título e descrição.   Botão direito num Short: mais opções.",
                    "secundario", wraplength=860).pack(fill="x", padx=tema.ESPACO * 2)  # fmt: skip
        self.lbl_falta = tema.rotulo(self, "", "texto", cor=tema.VERMELHO)
        if not self.biblioteca:
            self.lbl_falta.configure(text="Falta a parte do robô. Atualize o Studio.")
            self.lbl_falta.pack(fill="x", padx=tema.ESPACO * 2, pady=(4, 0))

        # 1.18.1 (desenho "Grafite + Foco"): a lista fica num cartao com borda fina
        quadro = tema.cartao(self, padx=tema.ESP_M, pady=tema.ESP_M)
        quadro.pack(fill="both", expand=True, padx=tema.ESPACO * 2, pady=tema.ESPACO)
        colunas = (("quando", "No YouTube", 140), ("short", "Short", 320), ("tiktok", "TikTok", 110),
                   ("reels", "Reels", 110), ("situacao", "Situação", 180))  # fmt: skip
        self.tree = ttk.Treeview(quadro, columns=[c[0] for c in colunas], show="headings", selectmode="extended")
        for col, titulo, largura in colunas:
            self.tree.heading(col, text=titulo, anchor="w")
            self.tree.column(col, width=largura, anchor="w", stretch=(col == "short"))
        self.tree.tag_configure("liberado", foreground=tema.TEXTO)
        self.tree.tag_configure("espera", foreground=tema.TEXTO_2)
        self.tree.tag_configure("feito", foreground=tema.VERDE)
        self.tree.tag_configure("atencao", foreground=tema.LARANJA)
        self.tree.tag_configure("erro", foreground=tema.VERMELHO)
        barra = ttk.Scrollbar(quadro, command=self.tree.yview)
        self.tree.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.mostrar_detalhe())
        self.tree.bind("<Double-1>", lambda e: self.ver_legenda())
        ligar_botao_direito(self.tree, self.menu_do_item)
        self.lbl_vazio = tk.Label(quadro, bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_GRANDE, justify="center")

        baixo = tema.quadro(self)
        baixo.pack(fill="x", padx=tema.ESPACO * 2, pady=(0, tema.ESPACO))
        self.lbl_detalhe = tema.rotulo(baixo, "", "texto", wraplength=760)
        self.lbl_detalhe.pack(side="left", fill="x", expand=True)
        self.btn_print = ttk.Button(baixo, text="🖼 Ver o print", command=self.ver_print)
        self.atualizar_lista()
        self.after(1500, self._tique)

    # ---------------------------------------------------------- dados
    def cfg(self) -> dict:
        return carregar_config()

    def ativas(self) -> list:
        return [r for r in (self.cfg().get("redes_sociais_redes") or list(REDES)) if r in REDES] or list(REDES)

    def linha(self, id_: str):
        return next((linha for linha in self.linhas if linha["id"] == id_), None)

    def selecionadas(self) -> list:
        return [linha for linha in (self.linha(i) for i in self.tree.selection()) if linha]

    def robo_rodando(self) -> bool:
        if self.tarefa is not None and self.tarefa.poll() is None:
            return True
        return estado.robo_rodando()

    # ---------------------------------------------------------- lista
    def preencher(self, _projetos=None):
        self.atualizar_lista()

    def ao_mostrar(self):
        self.conferir()
        self.atualizar_lista()

    def alternar_antigos(self):
        self.mais_antigos = not self.mais_antigos
        self.btn_antigos.configure(text="Só os recentes" if self.mais_antigos else "Mostrar mais antigos")
        self.atualizar_lista()

    def atualizar_lista(self):
        try:
            dados = estado.ler()
            self.linhas = lista.linhas(fila.itens(), dados, agora(), self.cfg(), self.mais_antigos,
                                       self.mostrar_escondidos_)  # fmt: skip
        except Exception as e:
            registrar("redes sociais: nao consegui montar a lista", e)
            dados, self.linhas = estado.vazio(), []
        self._contas(dados)
        sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for linha in self.linhas:
            est = linha["estado"]
            self.tree.insert("", "end", iid=linha["id"], tags=(self._cor(linha),), values=(
                texto_horario(linha["horario"]), linha["fila"].get("titulo", ""),
                TEXTO_STATUS.get(est["tiktok"]["status"], est["tiktok"]["status"]),
                TEXTO_STATUS.get(est["instagram"]["status"], est["instagram"]["status"]), self._situacao(linha)))  # fmt: skip
        manter = [i for i in sel if self.tree.exists(i)]
        if manter:
            self.tree.selection_set(manter)
        if self.linhas:
            self.lbl_vazio.place_forget()
        else:
            dias = int(self.cfg().get("redes_sociais_dias_na_lista") or 7)
            self.lbl_vazio.configure(text=f"Nenhum Short saiu no YouTube nos últimos {dias} dias.\n"
                                     "Eles aparecem aqui sozinhos no dia em que saem.")  # fmt: skip
            self.lbl_vazio.place(relx=0.5, rely=0.4, anchor="center")
        self.mostrar_detalhe()
        self._botao()

    def _contas(self, dados):
        partes = []
        for r in REDES:
            nome = "TikTok" if r == "tiktok" else "Instagram"
            ok = dados["contas"][r].get("conectado")
            partes.append(f"{nome}: ✓ conectado" if ok else f"{nome}: ✗ não conectado")
        faltam = not all(dados["contas"][r].get("conectado") for r in REDES)
        self.lbl_contas.configure(text="  ·  ".join(partes) + ("   (clique em ⚙ Contas)" if faltam else ""),
                                  fg=tema.AMARELO if faltam else tema.VERDE)  # fmt: skip

    def _situacao(self, linha) -> str:
        if linha["video"] is None:
            return "vídeo não encontrado"
        if linha["nao_confirmado"]:
            return "⚠ YouTube não confirmou"
        if not linha["liberado"]:
            return f"libera às {linha['horario'].strftime('%H:%M')}"
        return "concluído" if linha["concluido"] else "liberado"

    def _cor(self, linha) -> str:
        status = [linha["estado"][r]["status"] for r in REDES]
        if any(s == "erro" for s in status):
            return "erro"
        if any(s in ("conferir", "precisa_login", "postando") for s in status) or linha["nao_confirmado"]:
            return "atencao"
        if linha["concluido"]:
            return "feito"
        return "liberado" if linha["liberado"] else "espera"

    def mostrar_detalhe(self):
        sel = self.selecionadas()
        self.btn_print.pack_forget()
        if not sel:
            self.lbl_detalhe.configure(text="")
            self._botao()
            return
        linha = sel[0]
        texto = legenda.base(linha["fila"], linha["estado"].get("legenda_editada"))
        primeiras = " / ".join(t for t in texto.split("\n") if t.strip())[:160]
        contas = "  ·  ".join(f"{NOME_REDE[r]} {legenda.tamanho(legenda.para_rede(texto, r)[0])}/{legenda.LIMITE}"
                              for r in REDES)  # fmt: skip
        erros = [f"{NOME_REDE[r]}: {linha['estado'][r]['erro']}" for r in REDES if linha["estado"][r].get("erro")]
        self.lbl_detalhe.configure(text=f"{primeiras}\n{contas}" + ("\n" + "\n".join(erros) if erros else ""),
                                   fg=tema.VERMELHO if erros else tema.TEXTO)  # fmt: skip
        if self._print_de(linha):
            self.btn_print.pack(side="right")
        self._botao()

    @staticmethod
    def _print_de(linha) -> str:
        from pathlib import Path

        for r in REDES:
            p = linha["estado"][r].get("print")
            if p and Path(p).is_file():
                return p
        return ""

    # ---------------------------------------------------------- o botao (o unico clique)
    def alvos(self) -> list:
        """As linhas que o botao vai postar: as selecionadas, ou (sem selecao) a unica liberada e pendente."""
        sel = self.selecionadas()
        if sel:
            return sel
        prontas = [linha for linha in self.linhas if not lista.motivo_desligado(linha, self.ativas())]
        return prontas if len(prontas) == 1 else []

    def _botao(self):
        ativas = self.ativas()
        alvos = self.alvos()
        motivo = ""
        if not self.biblioteca:
            motivo = "Falta a parte do robô. Atualize o Studio."
        elif self.robo_rodando():
            motivo = "O robô já está rodando. Espere ele terminar."
        elif not alvos:
            prontas = [linha for linha in self.linhas if not lista.motivo_desligado(linha, ativas)]
            motivo = ("Selecione os Shorts que quer postar." if len(prontas) > 1 else
                      "Nenhum Short liberado e pendente agora.")  # fmt: skip
        else:
            motivos = [lista.motivo_desligado(linha, ativas) for linha in alvos]
            if all(motivos):
                motivo = motivos[0][:1].upper() + motivos[0][1:] + "."
        nomes = " e ".join(NOME_REDE[r] for r in ativas)
        if len(alvos) == 1 and not motivo:
            titulo = alvos[0]["fila"].get("titulo", "")
            titulo = titulo if len(titulo) <= 28 else titulo[:27] + "…"
            texto = f'▶ Postar "{titulo}" no {nomes}'
        elif len(alvos) > 1 and not motivo:
            texto = f"▶ Postar {len(alvos)} Shorts no {nomes}"
        else:
            texto = f"▶ Postar no {nomes}"
        self.btn_postar.configure(text=texto, state="disabled" if motivo else "normal")
        self.dica_postar.texto = motivo

    def postar(self, so=None, linhas_=None):
        """O clique. so = ["tiktok"] ou ["instagram"] (botao direito); linhas_ = estas linhas (senao, os alvos)."""
        if not self.biblioteca:
            messagebox.showinfo("Reels e TikTok", "Falta a parte do robô. Atualize o Studio.", parent=self)
            return
        if self.robo_rodando():
            self.studio.notificar("O robô já está rodando. Espere ele terminar.", "aviso")
            return
        ativas = self.ativas()
        alvos = linhas_ if linhas_ is not None else self.alvos()
        redes = [r for r in (so or ativas) if r in REDES]
        alvos = [linha for linha in alvos if linha["liberado"] and linha["video"] is not None
                 and lista.redes_para_postar(linha, ativas, redes)]  # fmt: skip
        if not alvos:
            self.studio.notificar("Nada para postar: selecione um Short liberado que ainda não foi postado.", "aviso")
            return
        dados = estado.ler()
        faltam = [r for r in redes if not dados["contas"][r].get("conectado")]
        if faltam:
            nomes = " e ".join("TikTok" if r == "tiktok" else "Instagram" for r in faltam)
            if messagebox.askyesno("Reels e TikTok", f"O robô ainda não está conectado no {nomes}.\n\n"
                                   "Conectar agora?", parent=self):  # fmt: skip
                self.abrir_contas()
            return
        if any(linha["nao_confirmado"] for linha in alvos) and not messagebox.askyesno(
                "Reels e TikTok", "⚠ O YouTube ainda não confirmou algum desses Shorts (está \"com o Claude\" ou deu "
                "erro na tela Publicação).\n\nPostar no TikTok e no Reels mesmo assim?", parent=self):  # fmt: skip
            return
        maximo = int(self.cfg().get("redes_sociais_maximo_por_dia") or 3)
        cheias = [NOME_REDE[r] for r in redes if estado.postados_hoje(dados, r) >= maximo]
        if cheias:
            messagebox.showinfo("Reels e TikTok", f"Hoje já foram {maximo} no {' e '.join(cheias)} (o limite do dia, "
                                "para não parecer spam). Poste amanhã, ou mude o limite em ⚙ Contas.", parent=self)  # fmt: skip
            return
        if len(alvos) > 1 and not messagebox.askyesno(
                "Reels e TikTok", f"Postar {len(alvos)} Shorts, um depois do outro?\n\n(Entre um e outro o robô espera "
                "1 a 3 minutos.)", parent=self):  # fmt: skip
            return
        ids = [linha["id"] for linha in alvos]
        args = [*ids] + (["--redes", ",".join(redes)] if so else [])
        self.tarefa = rodar_script("redes_sociais.postar", *args)
        self.ids_da_tarefa = ids
        for i in ids:
            if self.tree.exists(i):
                self.tree.set(i, "situacao", "⏳ começando...")
        self.studio.notificar("O robô começou. Acompanhe em \"Abertas agora\", à esquerda.", "info", 5)
        self._botao()

    # ---------------------------------------------------------- conferir sozinha + avisos
    def _tique(self):
        try:
            if self.winfo_exists():
                self.conferir()
                if self.winfo_ismapped():
                    self.atualizar_lista()
        except Exception as e:
            registrar("redes sociais: erro ao conferir", e)
        finally:
            try:
                self.after(ABERTA_MS if self.winfo_ismapped() else ESCONDIDA_MS, self._tique)
            except tk.TclError:
                pass

    def conferir(self):
        """Robo que morreu, robo que terminou (avisa) e Short que acabou de liberar (avisa uma vez)."""
        try:
            for _id, rede, status in estado.consertar_robos_mortos(self.robo_rodando()):
                registrar(f"redes sociais: robo parou no meio ({rede} -> {status})")
        except Exception as e:
            registrar("redes sociais: conferir robo parado", e)
        if self.tarefa is not None and self.tarefa.poll() is not None:
            self._avisar_fim(self.ids_da_tarefa)
            self.tarefa, self.ids_da_tarefa = None, []
        try:
            linhas = lista.linhas(fila.itens(), estado.ler(), agora(), self.cfg())
        except Exception:
            return
        novos = [linha for linha in linhas if linha["liberado"] and not linha["concluido"]
                 and not linha["estado"].get("avisado") and linha["video"] is not None]  # fmt: skip
        for linha in novos:
            self.studio.notificar(f"🎬 Liberado para TikTok e Reels: {linha['fila'].get('titulo', '')[:60]}", "info", 8)
        if novos:
            def marcar(dados):
                for linha in novos:
                    estado.garantir_item(dados, linha["fila"])["avisado"] = True

            estado.alterar(marcar)

    def _avisar_fim(self, ids):
        dados = estado.ler()
        for id_ in ids:
            item = dados["itens"].get(id_)
            if not item:
                continue
            titulo = item.get("titulo", "")[:50]
            status = {r: item[r]["status"] for r in REDES}
            if all(s == "postado" for s in status.values()):
                self.studio.notificar(f"✓ Postado no TikTok e no Reels: {titulo}", "ok", 8)
                continue
            for r, s in status.items():
                if s == "postado":
                    self.studio.notificar(f"✓ Postado no {NOME_REDE[r]}: {titulo}", "ok", 8)
                elif s == "precisa_login":
                    nome = "TikTok" if r == "tiktok" else "Instagram"
                    self.studio.notificar(f"Entre de novo no {nome} (aba Reels e TikTok → ⚙ Contas)", "aviso", 10)
                elif s in ("erro", "conferir"):
                    self.studio.notificar(f"⚠ {NOME_REDE[r]}: {item[r].get('erro', '')[:90]} (veja na aba Reels e "
                                          "TikTok)", "erro", 10)  # fmt: skip
        self.atualizar_lista()

    # ---------------------------------------------------------- botao direito
    def menu_do_item(self, evento):
        id_ = self.tree.identify_row(evento.y)
        if not id_:
            return montar_menu(self, [("Mostrar os escondidos", self.mostrar_escondidos)])
        if id_ not in self.tree.selection():
            self.tree.selection_set(id_)
        linha = self.linha(id_)
        if not linha:
            return None
        est = linha["estado"]
        pode = lambda r: (lista.redes_para_postar(linha, [r]) and linha["liberado"]  # noqa: E731
                          and linha["video"] is not None and not self.robo_rodando())  # fmt: skip
        itens = [
            ("▶  Postar no TikTok e Reels", (lambda: self.postar(linhas_=[linha])) if any(pode(r) for r in REDES) else None),
            ("▶  Postar só no TikTok", (lambda: self.postar(["tiktok"], [linha])) if pode("tiktok") else None),
            ("▶  Postar só no Reels", (lambda: self.postar(["instagram"], [linha])) if pode("instagram") else None),
            None,
            ("👁  Ver a legenda que vai", self.ver_legenda),
            ("✎  Mudar a legenda (só TikTok e Reels)", self.mudar_legenda),
            ("↺  Voltar para a legenda do YouTube", self.voltar_legenda if est.get("legenda_editada") else None),
            None,
            ("🔗  Abrir no YouTube", (lambda: webbrowser.open(linha["fila"]["link"])) if linha["fila"].get("link") else None),
            ("▶  Assistir o vídeo", (lambda: abrir(linha["video"])) if linha["video"] else None),
            ("📁  Mostrar o vídeo na pasta", (lambda: mostrar_na_pasta(linha["video"])) if linha["video"] else None),
            ("🖼  Ver o print do post / do erro", self.ver_print if self._print_de(linha) else None),
            None,
        ]  # fmt: skip
        for r in REDES:
            s = est[r]["status"]
            if s != "postado":
                itens.append((f"✓  Já está no {NOME_REDE[r]} (marcar como postado)", lambda r=r: self.ja_esta(r)))
        for r in REDES:
            if est[r]["status"] == "conferir":
                itens.append((f"↻  Não está no {NOME_REDE[r]}: postar de novo", lambda r=r: self.postar_de_novo(r)))
            elif est[r]["status"] == "postado":
                itens.append((f"↻  Postar de novo no {NOME_REDE[r]} mesmo assim", lambda r=r: self.postar_de_novo(r)))
        itens.append(None)
        for r in REDES:
            if est[r]["status"] == "pulado":
                itens.append((f"↺  Voltar a postar no {NOME_REDE[r]}", lambda r=r: self.mudar_status(r, "pendente")))
            elif est[r]["status"] in ("pendente", "erro", "precisa_login"):
                itens.append((f"⤫  Não postar no {NOME_REDE[r]}", lambda r=r: self.mudar_status(r, "pulado")))
        itens += [None, ("⤫  Esconder este Short", self.esconder),
                  ("Mostrar os escondidos" if not self.mostrar_escondidos_ else "Esconder os escondidos",
                   self.mostrar_escondidos)]  # fmt: skip
        return montar_menu(self, itens)

    def _uma(self):
        sel = self.selecionadas()
        return sel[0] if sel else None

    def ver_legenda(self):
        linha = self._uma()
        if not linha:
            return
        texto = legenda.base(linha["fila"], linha["estado"].get("legenda_editada"))
        partes = []
        for r in REDES:
            final, avisos = legenda.para_rede(texto, r)
            partes.append(f"{NOME_REDE[r]}: {legenda.tamanho(final)}/{legenda.LIMITE} caracteres"
                          + (" — " + "; ".join(avisos) if avisos else ""))  # fmt: skip
        origem = "(mudada por você)" if linha["estado"].get("legenda_editada") else "(a mesma do YouTube)"
        messagebox.showinfo("A legenda que vai", f"{origem}\n\n{texto}\n\n" + "\n".join(partes), parent=self)

    def mudar_legenda(self):
        linha = self._uma()
        if not linha:
            return
        jan = telas.nova_janela(self)
        jan.title("Mudar a legenda (só TikTok e Reels)")
        jan.geometry("760x520")
        tema.rotulo(jan, "Esta legenda vale só para o TikTok e o Reels (o YouTube não muda).", "secundario").pack(
            fill="x", padx=16, pady=(12, 6))
        caixa = tk.Text(jan, wrap="word", bg=tema.CAMPO, fg=tema.TEXTO, insertbackground=tema.TEXTO, font=tema.F_TEXTO,
                        relief="flat", height=14)  # fmt: skip
        caixa.pack(fill="both", expand=True, padx=16)
        caixa.insert("1.0", legenda.base(linha["fila"], linha["estado"].get("legenda_editada")))
        contador = tema.rotulo(jan, "", "secundario")
        contador.pack(fill="x", padx=16)

        def contar(_e=None):
            n = legenda.tamanho(caixa.get("1.0", "end-1c"))
            contador.configure(text=f"{n}/{legenda.LIMITE} caracteres", fg=tema.VERMELHO if n > legenda.LIMITE else
                               tema.TEXTO_2)  # fmt: skip

        caixa.bind("<KeyRelease>", contar)
        contar()

        def salvar():
            texto = caixa.get("1.0", "end-1c").strip()
            if not texto:
                messagebox.showinfo("Mudar a legenda", "A legenda não pode ficar vazia.", parent=jan)
                return
            novo = None if texto == legenda.base(linha["fila"]) else texto
            estado.alterar(lambda d: estado.garantir_item(d, linha["fila"]).update(legenda_editada=novo))
            jan.destroy()
            self.atualizar_lista()

        botoes = tema.quadro(jan)
        botoes.pack(fill="x", padx=16, pady=12)
        ttk.Button(botoes, text="Salvar", style="Passo.TButton", command=salvar).pack(side="right")
        ttk.Button(botoes, text="Cancelar", command=jan.destroy).pack(side="right", padx=8)

    def voltar_legenda(self):
        linha = self._uma()
        if linha:
            estado.alterar(lambda d: estado.garantir_item(d, linha["fila"]).update(legenda_editada=None))
            self.atualizar_lista()

    def ver_print(self):
        linha = self._uma()
        p = self._print_de(linha) if linha else ""
        if p:
            abrir(p)

    def ja_esta(self, rede):
        linha = self._uma()
        if not linha:
            return

        def mudar(dados):
            estado.garantir_item(dados, linha["fila"])
            estado.rede(dados, linha["id"], rede).update(status="postado", erro="", postado_em=estado.agora_txt())

        estado.alterar(mudar)
        self.atualizar_lista()

    def postar_de_novo(self, rede):
        linha = self._uma()
        if not linha:
            return
        if not messagebox.askyesno("Postar de novo", f"Tem CERTEZA que o Short NÃO está no {NOME_REDE[rede]}?\n\n"
                                   "Confira no celular antes: se ele estiver lá, vai ficar duplicado.\n\n"
                                   "Postar de novo?", parent=self):  # fmt: skip
            return
        self.mudar_status(rede, "pendente")
        linha = self.linha(linha["id"])
        if linha:
            self.postar([rede], [linha])

    def mudar_status(self, rede, status):
        linha = self._uma()
        if not linha:
            return

        def mudar(dados):
            estado.garantir_item(dados, linha["fila"])
            estado.rede(dados, linha["id"], rede).update(status=status, erro="", passo="")

        estado.alterar(mudar)
        self.atualizar_lista()

    def esconder(self):
        for linha in self.selecionadas():
            estado.alterar(lambda d, linha=linha: estado.garantir_item(d, linha["fila"]).update(escondido=True))
        self.atualizar_lista()

    def mostrar_escondidos(self):
        self.mostrar_escondidos_ = not self.mostrar_escondidos_
        if not self.mostrar_escondidos_:
            self.atualizar_lista()
            return
        dados = estado.ler()
        n = sum(1 for i in dados["itens"].values() if i.get("escondido"))
        if n:
            def mostrar(d):
                for i in d["itens"].values():
                    i["escondido"] = False

            estado.alterar(mostrar)
        self.mostrar_escondidos_ = False
        self.studio.notificar(f"{n} Short(s) voltaram para a lista." if n else "Nenhum Short escondido.", "info")
        self.atualizar_lista()

    def abrir_contas(self):
        from interface.utilidades import janela_ja_aberta, lembrar_janela

        if janela_ja_aberta("contas_robo") is None:
            lembrar_janela("contas_robo", JanelaContas(self))


class JanelaContas:
    """Tela "Contas do robô": login de cada rede, testar sem postar, ajustes e apagar o login."""

    def __init__(self, pagina: PaginaRedesSociais):
        self.pagina = pagina
        self.jan = telas.nova_janela(pagina)
        self.jan.title("Contas do robô")
        self.jan.geometry("980x680")
        self.lbls = {}
        self.montar()
        self.atualizar()

    def montar(self):
        j = self.jan
        corpo = tema.quadro(j)
        corpo.pack(fill="both", expand=True, padx=16, pady=12)
        tema.rotulo(corpo, "Contas do robô", "subtitulo").pack(fill="x")
        tema.rotulo(corpo, "O robô é um navegador só do Studio (não é o seu Chrome do dia a dia). Você entra no TikTok "
                    "e no Instagram nele UMA vez por PC. O Studio nunca vê a sua senha.", "secundario",
                    wraplength=900).pack(fill="x", pady=(2, 8))  # fmt: skip
        if not tem_robo():
            tema.rotulo(corpo, "Falta a parte do robô. Atualize o Studio.", "texto", cor=tema.VERMELHO).pack(fill="x")
        for r in REDES:
            nome = "TikTok" if r == "tiktok" else "Instagram"
            c = tema.cartao(corpo, padx=12, pady=10)
            c.pack(fill="x", pady=4)
            tema.rotulo(c, nome, "texto", fundo=tema.PAINEL).pack(side="left")
            self.lbls[r] = tema.rotulo(c, "", "secundario", fundo=tema.PAINEL)
            self.lbls[r].pack(side="left", padx=12)
            ttk.Button(c, text="Testar sem postar", command=lambda r=r: self.testar(r)).pack(side="right")
            ttk.Button(c, text="Conectar / Entrar de novo", style="Passo.TButton",
                       command=lambda r=r: self.conectar(r)).pack(side="right", padx=8)  # fmt: skip
        linha = tema.quadro(corpo)
        linha.pack(fill="x", pady=(6, 0))
        ttk.Button(linha, text="Abrir o navegador do robô", command=self.abrir_navegador).pack(side="left")
        ttk.Button(linha, text="Apagar o login do robô", command=self.apagar_login).pack(side="left", padx=8)
        ttk.Button(linha, text="Como remover esta aba", command=lambda: abrir(ARQ_REDES)).pack(side="left")

        cfg = carregar_config()
        aj = tema.cartao(corpo, padx=12, pady=10)
        aj.pack(fill="x", pady=(12, 4))
        tema.rotulo(aj, "Ajustes", "texto", fundo=tema.PAINEL).grid(row=0, column=0, sticky="w")
        self.var_nav = tk.StringVar(value={"chrome": "Chrome", "msedge": "Edge"}.get(cfg.get("redes_sociais_navegador"),
                                                                                       "Automático"))  # fmt: skip
        self.var_jan = tk.StringVar(value="Minimizada" if cfg.get("redes_sociais_janela") == "minimizada" else "Normal")
        self.var_modo = tk.StringVar(value="Assistido" if cfg.get("redes_sociais_modo") == "assistido" else "Automático")
        ativas = cfg.get("redes_sociais_redes") or list(REDES)
        self.var_tt = tk.BooleanVar(value="tiktok" in ativas)
        self.var_ig = tk.BooleanVar(value="instagram" in ativas)
        self.var_lim = tk.StringVar(value=str(cfg.get("redes_sociais_maximo_por_dia") or 3))
        campos = [("Navegador", ttk.Combobox(aj, textvariable=self.var_nav, values=["Automático", "Chrome", "Edge"],
                                             state="readonly", width=14)),
                  ("Janela do robô", ttk.Combobox(aj, textvariable=self.var_jan, values=["Normal", "Minimizada"],
                                                  state="readonly", width=14)),
                  ("Modo", ttk.Combobox(aj, textvariable=self.var_modo, values=["Automático", "Assistido"],
                                        state="readonly", width=14)),
                  ("Limite por dia (cada rede)", ttk.Spinbox(aj, from_=1, to=10, textvariable=self.var_lim, width=6))]  # fmt: skip
        for k, (rotulo, w) in enumerate(campos, 1):
            tema.rotulo(aj, rotulo, "secundario", fundo=tema.PAINEL).grid(row=k, column=0, sticky="w", pady=2)
            w.grid(row=k, column=1, sticky="w", padx=8)
        tema.rotulo(aj, "Assistido = o robô preenche tudo e você clica em Publicar. Minimizada = a janela do robô não "
                    "aparece (bom durante a live).", "secundario", fundo=tema.PAINEL, wraplength=420).grid(
            row=1, column=2, rowspan=3, sticky="w", padx=12)  # fmt: skip
        tema.rotulo(aj, "O botão posta em", "secundario", fundo=tema.PAINEL).grid(row=5, column=0, sticky="w", pady=2)
        caixas = tema.quadro(aj, fundo=tema.PAINEL)
        caixas.grid(row=5, column=1, columnspan=2, sticky="w", padx=8)
        ttk.Checkbutton(caixas, text="TikTok", variable=self.var_tt).pack(side="left")
        ttk.Checkbutton(caixas, text="Instagram (Reels)", variable=self.var_ig).pack(side="left", padx=8)
        ttk.Button(aj, text="Salvar os ajustes", command=self.salvar).grid(row=6, column=0, sticky="w", pady=(8, 0))
        tema.rotulo(corpo, "⚠ " + AVISO_RISCO, "texto", cor=tema.AMARELO, wraplength=900).pack(fill="x", pady=(10, 0))
        ttk.Button(corpo, text="Fechar", command=self.jan.destroy).pack(anchor="e", pady=(10, 0))

    def atualizar(self):
        try:
            dados = estado.ler()
        except Exception:
            return
        for r, lbl in self.lbls.items():
            conta = dados["contas"][r]
            quando = conta.get("conferido_em") or ""
            try:
                dt = datetime.fromisoformat(quando)
                quando = f"hoje às {dt:%H:%M}" if dt.date() == datetime.now().date() else f"em {dt:%d/%m às %H:%M}"
            except ValueError:
                quando = ""
            lbl.configure(text=(f"✓ conectado, conferido {quando}" if conta.get("conectado") else "✗ não conectado"),
                          fg=tema.VERDE if conta.get("conectado") else tema.TEXTO_2)  # fmt: skip
        try:
            if self.jan.winfo_exists():
                self.jan.after(3000, self.atualizar)
        except tk.TclError:
            pass

    def _livre(self) -> bool:
        if not tem_robo():
            messagebox.showinfo("Contas do robô", "Falta a parte do robô. Atualize o Studio.", parent=self.jan)
            return False
        if self.pagina.robo_rodando():
            messagebox.showinfo("Contas do robô", "O robô está rodando agora. Espere ele terminar.", parent=self.jan)
            return False
        return True

    def conectar(self, rede):
        if self._livre():
            self.pagina.tarefa = rodar_script("redes_sociais.conectar", rede)

    def testar(self, rede):
        if self._livre():
            self.pagina.tarefa = rodar_script("redes_sociais.postar", "--teste", rede)

    def abrir_navegador(self):
        if self._livre():
            self.pagina.tarefa = rodar_script("redes_sociais.conectar", "--abrir")

    def salvar(self):
        redes = [r for r, v in (("tiktok", self.var_tt), ("instagram", self.var_ig)) if v.get()]
        if not redes:
            messagebox.showinfo("Ajustes", "Escolha pelo menos uma rede.", parent=self.jan)
            return
        try:
            limite = max(1, min(10, int(self.var_lim.get())))
        except ValueError:
            limite = 3
        salvar_config({"redes_sociais_navegador": {"Chrome": "chrome", "Edge": "msedge"}.get(self.var_nav.get(), "auto"),
                       "redes_sociais_janela": "minimizada" if self.var_jan.get() == "Minimizada" else "normal",
                       "redes_sociais_modo": "assistido" if self.var_modo.get() == "Assistido" else "automatico",
                       "redes_sociais_redes": redes, "redes_sociais_maximo_por_dia": limite})  # fmt: skip
        self.pagina.studio.notificar("Ajustes do robô salvos.", "ok")
        self.pagina.atualizar_lista()

    def apagar_login(self):
        from nucleo.limpeza import mandar_para_lixeira
        from redes_sociais.navegador import PASTA_PERFIS

        if self.pagina.robo_rodando():
            messagebox.showinfo("Apagar o login", "O robô está rodando agora. Espere ele terminar.", parent=self.jan)
            return
        if not messagebox.askyesno("Apagar o login do robô", "Apagar o login do robô no TikTok e no Instagram?\n\n"
                                   "A pasta do navegador do robô vai para a Lixeira e as duas contas ficam "
                                   "desconectadas (depois é só conectar de novo).", parent=self.jan):  # fmt: skip
            return

        def feito(resultado):
            if isinstance(resultado, Exception) or not resultado:
                messagebox.showerror("Apagar o login", "Não consegui mandar para a Lixeira. Feche a janela do robô e "
                                     "tente de novo.", parent=self.jan)  # fmt: skip
                return
            for r in REDES:
                estado.marcar_conta(r, False)
            self.pagina.studio.notificar("Login do robô apagado (foi para a Lixeira).", "ok")
            self.pagina.atualizar_lista()

        if not PASTA_PERFIS.exists():
            feito(True)
            return
        em_segundo_plano(self.pagina.studio.raiz, lambda: mandar_para_lixeira([PASTA_PERFIS]), feito)
