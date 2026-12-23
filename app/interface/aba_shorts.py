# Aba "Shorts": transcrever, marcar camera, pedir os cortes ao Claude, gerar os Shorts,
# revisar as legendas e publicar. Com 2 ou mais videos selecionados, o botao laranja gera os Shorts de todos (lote).
from tkinter import messagebox, simpledialog

from interface import tema
from interface.aba_base import AbaProjetos
from interface.editor_legendas import EditorLegendas
from interface.utilidades import ARQ_DIRETRIZES, rodar_script
from nucleo.comum import carregar_config, gravar_json, ler_json

STATUS = {"transcrever": "Falta transcrever", "cortes": "Falta escolher os cortes", "gerar": "Falta gerar os Shorts",
          "revisar": "Revisar os Shorts", "agendar": "Publicar os Shorts", "pronto": "✓ Tudo publicado"}  # fmt: skip


class AbaShorts(AbaProjetos):
    TITULO = "Shorts"
    SUBTITULO = "da live aos Shorts: transcrever, escolher os cortes, gerar, revisar e publicar"
    # 1.13.0: "Etapa" e "Status" diziam a mesma coisa: ficou uma coluna "Situacao" (o proximo passo)
    COLUNAS = [("shorts", "Shorts", 62), ("postados", "Publicados", 84), ("status", "Situação", 210)]
    PASSOS = {"transcrever": ("Transcrever o vídeo", "transcrever_selecionado"),
              "cortes": ("Gerar cortes com o Claude", "pedir_cortes"),
              "gerar": ("Gerar os Shorts", "gerar"),
              "revisar": ("Revisar os Shorts", "revisar_legendas"),
              "agendar": ("Publicar os Shorts", "publicar"),
              "pronto": ("Abrir a pasta dos Shorts", "abrir_pasta")}  # fmt: skip

    # 1.13.0: clicar numa etapa da trilha faz a acao dela (no lugar dos 5 botoes do "PASSO A PASSO")
    ACOES_ETAPAS = {"transcrito": "transcrever_selecionado", "cortes": "pedir_cortes", "gerados": "gerar",
                    "revisados": "revisar_legendas", "agendados": "publicar"}  # fmt: skip

    def mostra(self, info: dict) -> bool:
        """A retrospectiva (varias lives num video) e as lives antigas baixadas so aparecem em Videos longos."""
        from nucleo.projetos import so_video_longo

        return not so_video_longo(info)

    def detalhes_etapas(self, i: dict) -> dict:
        """Quantos de quantos, do lado das etapas dos Shorts."""
        num, total = i.get("numeros") or {}, i.get("n_cortes", 0)
        if not i.get("n_shorts") and not total:
            return {}
        n = i.get("n_shorts", 0)
        return {"gerados": f"{n}/{total}" if total else "", "revisados": f"{num.get('revisados', 0)}/{n}" if n else "",
                "agendados": f"{num.get('agendados', 0)}/{n}" if n else ""}  # fmt: skip

    def codigo_passo(self, info: dict) -> str:
        """O botao laranja segue a trilha: com tudo revisado, o proximo passo e agendar."""
        codigo = info.get("proximo", "")
        if codigo == "revisar" and dict((c, f) for c, _, f in info.get("etapas", [])).get("revisados"):
            return "agendar"
        return codigo

    def itens_do_menu(self, i: dict) -> list:
        return [
            (tema.com_icone("transcrever", "Transcrever o vídeo"), self.transcrever_selecionado),
            (tema.com_icone("claude", "Gerar cortes com o Claude"), self.pedir_cortes),
            (tema.com_icone("copiar", "Copiar pedido de cortes (colar no Claude)"), self.copiar_pedido_cortes),
            (tema.com_icone("gerar", "Gerar os Shorts"), self.gerar),
            (tema.com_icone("editar", "Revisar os Shorts"), self.revisar_legendas),
            (tema.com_icone("agendar", "Publicar"), self.publicar),
            None,
            (tema.com_icone("link", "Link do vídeo completo..."), self.definir_link),
            (tema.com_icone("pasta", "Abrir pasta dos Shorts"), self.abrir_pasta),
        ]

    def valores(self, i: dict) -> tuple:
        return (
            f"{i['n_shorts']}/{i['n_cortes']}" if i["tem_cortes"] else "-",
            f"{i['postados']}/{i['n_pub']}" if i["n_pub"] else "-",
            STATUS.get(self.codigo_passo(i), ""),
        )

    def acao_especial(self):
        """Com um lote rodando, o botao laranja abre a tela dele (o Studio continua livre para o resto)."""
        if getattr(self.studio, "lote_atual", None) is not None and self.studio.lote_rodando():
            return ("Ver o lote em andamento", self.studio.mostrar_lote)
        return None

    def itens_do_menu_varios(self, selecionados: list) -> list:
        return [(tema.com_icone("agendar", f"Publicar os Shorts dos {len(selecionados)} selecionados"), self.publicar)]

    def acao_varios(self, selecionados: list):
        return (f"Gerar Shorts dos selecionados ({len(selecionados)})", self.gerar_lote)

    def gerar_lote(self):
        """Gerar os Shorts de varios videos de uma vez: abre a janela "Preparar lote"."""
        sel = self.selecionados()
        if len(sel) < 2:
            return
        self.studio.preparar_lote(sel)

    def texto_passo(self, i: dict) -> str:
        """1.13.0: o cartao mostra os numeros de verdade (lidos do cache de projetos, nucleo/etapas.py)."""
        from publicacao.horario import texto_horario

        num, n = i.get("numeros") or {}, i.get("n_shorts", 0)
        if not n:
            return i["passo"]  # ainda sem Shorts: a frase do que falta (ou do problema, ex.: cortes.json com erro)
        linhas = [f"{n} gerado{'s' if n != 1 else ''}  ·  {num.get('revisados', 0)} revisado"
                  f"{'s' if num.get('revisados', 0) != 1 else ''}  ·  {num.get('agendados', 0)} agendado"
                  f"{'s' if num.get('agendados', 0) != 1 else ''}"]  # fmt: skip
        dia = num.get("proximo_dia")
        linhas.append(f"Próximo no ar: {texto_horario(dia)}" if dia else "Nenhum Short agendado para os próximos dias")
        if i.get("proximo") == "pronto":
            linhas.append(i["passo"])
        return "\n".join(linhas)

    def texto_extra(self, i: dict) -> str:
        link = i["projeto"].get("link_video_completo") or "ainda não definido (usa o link do canal)"
        return f"Link do vídeo completo: {link}  (clique para mudar)"

    def clique_extra(self):
        self.definir_link()

    def transcrever_selecionado(self):
        """Transcreve o video do projeto selecionado (ou pede para escolher, se o video sumiu)."""
        from nucleo.miniatura import video_do_projeto

        i = self.selecionado()
        video = video_do_projeto(i["pasta"]) if i else None
        rodar_script("nucleo.transcrever", *([video] if video else []))

    def pasta_para_abrir(self, i: dict):
        return i["pasta"] / "prontos" if (i["pasta"] / "prontos").exists() else i["pasta"]

    # ---------------------------------------------------------- passos
    def transcrever(self):
        rodar_script("nucleo.transcrever")

    def pedir_cortes(self):
        """Gerar cortes com o Claude: com o Claude Code no PC, manda e recebe sozinho; sem ele, copia o pedido."""
        from nucleo import claude_local

        i = self.exigir()
        if not i:
            return
        if not i["transcrito"]:
            messagebox.showinfo("Gerar cortes", "Esse vídeo ainda não foi transcrito. Faça a etapa “Transcrito” antes.")
            return
        if not claude_local.disponivel():
            self.copiar_pedido_cortes(sem_claude_code=True)
            return
        from interface.utilidades import janela_ja_aberta, lembrar_janela

        chave = ("claude", "cortes", str(i["pasta"]))
        if janela_ja_aberta(chave):  # o Claude ja esta escolhendo os cortes deste video: nao pede duas vezes
            self.studio.notificar("O Claude já está escolhendo os cortes desse vídeo. Acompanhe na janela dele.",
                                  "info")  # fmt: skip
            return
        if i["tem_cortes"] and not messagebox.askyesno(
            "Gerar cortes com o Claude",
            "Esse vídeo já tem cortes escolhidos.\n\nPedir de novo ao Claude? Os Shorts que você já gerou, editou ou "
            "agendou ficam no número deles; os outros cortes dão lugar aos novos (a lista de agora vai para "
            "cortes_anterior.json).",
        ):
            return
        from interface.janela_claude import JanelaClaude
        from shorts.biblioteca import categorias_com_arquivos
        from shorts.cortes_com_claude import gerar_cortes

        cfg, categorias = carregar_config(), categorias_com_arquivos("efeito")

        def trabalho(cancelar, progresso, avisar):
            return gerar_cortes(i["pasta"], i["nome"], cfg, categorias, ARQ_DIRETRIZES, cancelar, progresso, avisar)

        lembrar_janela(
            chave,
            JanelaClaude(
                self.studio,
                "Gerar cortes com o Claude",
                f'O Claude está lendo a transcrição de "{i["nome"]}" e escolhendo os trechos que viram Short. '
                "Pode continuar usando o Studio.",
                trabalho,
                lambda dados: self.cortes_chegaram(i, dados),
            ),
        )

    def cortes_chegaram(self, i: dict, dados: dict):
        from shorts.cortes import MENSAGEM_ZERO
        from shorts.cortes_com_claude import salvar_cortes

        salvar_cortes(i["pasta"], dados)
        self.studio.atualizar()
        n = len(dados.get("cortes") or [])
        if n:
            self.studio.notificar(f"O Claude escolheu {n} corte(s) de \"{i['nome']}\".\n"
                                  "Próximo passo: Gerar os Shorts (botão laranja).", "ok", 7)  # fmt: skip
        else:
            self.studio.notificar(f"{MENSAGEM_ZERO} O Claude não achou nenhum corte bom.", "aviso", 7)

    def copiar_pedido_cortes(self, sem_claude_code: bool = False):
        """O jeito antigo: copia o pedido para colar na conversa com o Claude."""
        i = self.exigir()
        if not i:
            return
        from shorts.biblioteca import categorias_com_arquivos
        from shorts.pedido_cortes import texto_pedido

        texto = texto_pedido(i["nome"], i["pasta"], ARQ_DIRETRIZES, carregar_config(),
                             categorias_com_arquivos("efeito"))  # fmt: skip
        self.studio.copiar(texto)
        messagebox.showinfo(
            "Pedir cortes ao Claude",
            ("Não achei o Claude Code neste computador, então fiz do jeito antigo:\n\n" if sem_claude_code else "")
            + "Pedido copiado! Cole (Ctrl+V) na conversa com o Claude e envie.\n"
            "Quando ele avisar que salvou o cortes.json, volte aqui e clique em Gerar os Shorts.",
        )

    def gerar(self):
        i = self.exigir()
        if not i:
            return
        if not i["tem_cortes"]:
            messagebox.showinfo("Gerar Shorts", "Esse vídeo ainda não tem cortes. Faça a etapa “Cortes” antes.")
            return
        if i["n_cortes"] == 0:
            from shorts.cortes import MENSAGEM_ZERO

            messagebox.showinfo(
                "Gerar Shorts",
                f"{MENSAGEM_ZERO}\n\nO Claude não achou nenhum corte chamativo ou engraçado o bastante.\n"
                "Se discordar, peça de novo (etapa “Cortes”) dizendo qual momento você queria.",
            )
            return
        cfg = carregar_config()
        if cfg.get("layout") == "camera" and not cfg.get("camera_area"):
            if not messagebox.askyesno(
                "Câmera não marcada",
                "O formato com câmera em cima ainda não foi marcado.\nQuer gerar assim mesmo (com fundo desfocado)?",
            ):
                return
        prontos = i["pasta"] / "prontos"
        existentes = [f for f in prontos.glob("*.mp4") if not f.name.startswith("_")] if prontos.exists() else []
        if existentes:
            r = messagebox.askyesnocancel(
                "Gerar Shorts",
                f"Já existem {len(existentes)} Shorts desse vídeo.\n\n"
                "SIM = refazer TODOS (os atuais vão para a Lixeira)\n"
                "NÃO = gerar só os que faltam\n"
                "CANCELAR = não fazer nada",
            )
            if r is None:
                return
            if r:
                from nucleo.limpeza import mandar_para_lixeira

                if not mandar_para_lixeira(existentes):
                    messagebox.showerror("Gerar Shorts", "Não consegui mandar os Shorts antigos para a Lixeira.\n"
                                         "Feche o vídeo se ele estiver aberto em outro programa e tente de novo.")  # fmt: skip
                    return
        rodar_script("shorts.gerar_shorts", i["pasta"])

    def revisar_legendas(self):
        i = self.exigir()
        if not i:
            return
        pub = ler_json(i["pasta"] / "prontos" / "publicacao.json", None)
        if not pub or not pub.get("shorts"):
            messagebox.showinfo("Revisar legendas", "Esse vídeo ainda não tem Shorts gerados. Faça a etapa “Shorts gerados” antes.")
            return
        EditorLegendas.abrir(self.studio, i)

    def publicar(self):
        """Publica os Shorts prontos deste projeto (um por dia, as 12:00), depois de voce revisar.
        Com varios videos selecionados, junta os Shorts prontos de todos eles numa revisao so."""
        sel = self.selecionados()
        if len(sel) > 1:
            return self.studio.publicar_shorts_de_varios(sel)
        i = self.exigir()
        if not i:
            return
        pub = ler_json(i["pasta"] / "prontos" / "publicacao.json", None)
        if not pub or not pub.get("shorts"):
            messagebox.showinfo("Publicar", "Esse vídeo ainda não tem Shorts gerados. Faça a etapa “Shorts gerados” antes.")
            return
        self.studio.publicar_shorts(i)

    def definir_link(self):
        i = self.exigir()
        if not i:
            return
        atual = i["projeto"].get("link_video_completo", "")
        link = simpledialog.askstring(
            "Link do vídeo completo",
            "Cole o link do vídeo longo no YouTube\n(vai na descrição dos Shorts):",
            initialvalue=atual,
            parent=self.studio.raiz,
        )
        if link is None:
            return
        link = link.strip()
        if link and not link.startswith("http"):
            link = "https://" + link
        projeto = ler_json(i["pasta"] / "projeto.json", {}) or {}
        projeto["link_video_completo"] = link
        gravar_json(i["pasta"] / "projeto.json", projeto)
        self.studio.atualizar()
