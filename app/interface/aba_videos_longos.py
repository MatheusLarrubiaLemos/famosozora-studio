# Aba "Videos longos / Lives": juntar as partes, transcrever a live e editar o video longo
# (o Auto-Edit sugere o que sai, voce revisa e o Studio gera o episodio; a "Edicao do Claude" ficou no botao direito). Desde a 1.9.0: "Editar" abre o editor de
# video do Studio (Auto-Edit: sugere sozinho o que cortar), e "Analisar os selecionados" analisa varias lives.
# Fase 6 (retrospectivas): "Nova retrospectiva" no topo; o projeto da retrospectiva (tipo "compilacao") tem a sua
# trilha (lista de clipes -> video gerado -> agendado) e o botao laranja abre a revisao da lista.
from tkinter import messagebox

from interface import tema
from interface.aba_base import AbaProjetos
from interface.janela_edicao import JanelaEdicao
from interface.utilidades import rodar_script
from nucleo.comum import ler_json
from videos_longos.pedido_edicao import tem_edicao_do_claude

STATUS = {"transcrever": "Falta transcrever", "editar": "Falta editar", "revisar": "Revisar e gerar",
          "publicar": "Episódio pronto: publicar", "pronto": "✓ Publicado",
          # retrospectiva (Fase 6) e live antiga baixada (so serve de fonte para as retrospectivas)
          "retro_montar": "Retrospectiva: montando", "retro_revisar": "Retrospectiva: revisar e gerar",
          "serie_analisar": "Série: falta analisar", "serie_revisar": "Série: revisar e gerar",
          "serie_escolher": "Série: escolher a duração",
          "fonte": "Fonte de retrospectiva"}  # fmt: skip


def texto_edicao(pasta) -> str:
    """Coluna "Edição": quem ja editou a live (o Auto-Edit/editor, o Claude, os dois ou ninguem)."""
    dados = ler_json(pasta / "edicao.json", {}) or {}
    editor, claude = bool(dados.get("trechos")), tem_edicao_do_claude(dados)
    return {(True, True): "editor + Claude", (True, False): "editor", (False, True): "Claude"}.get((editor, claude), "-")


class AbaVideosLongos(AbaProjetos):
    TITULO = "Vídeos longos"
    TELA = "longos"
    SUBTITULO = "a live vira episódio: juntar as partes, transcrever, editar e gerar"
    COLUNAS = [("edicao", "Edição", 130), ("status", "Situação", 170)]
    TEXTO_VAZIO = "Nenhuma live ainda.\nJunte as partes da live ou arraste um vídeo para esta janela."
    PASSOS = {"transcrever": ("Transcrever a live", "transcrever_selecionado"),
              "editar": ("Editar (vídeo e cortes)", "editor"),
              "revisar": ("Editar (vídeo e cortes)", "editor"),
              "publicar": ("Publicar o episódio", "publicar"),
              "pronto": ("Abrir a pasta do episódio", "abrir_pasta"),
              "retro_montar": ("Revisar a retrospectiva", "revisar_retrospectiva"),
              "retro_revisar": ("Revisar e gerar a retrospectiva", "revisar_retrospectiva"),
              "serie_analisar": ("Abrir na interface nova", "serie_na_tela_nova"),
              "serie_revisar": ("Abrir na interface nova", "serie_na_tela_nova"),
              "serie_escolher": ("Abrir na interface nova", "serie_na_tela_nova"),
              "fonte": ("Nova retrospectiva", "nova_retrospectiva")}  # fmt: skip

    ETAPAS = "etapas_longo"
    # 1.13.0: clicar numa etapa da trilha faz a acao dela (no lugar dos botoes do "PASSO A PASSO")
    ACOES_ETAPAS = {"transcrito": "transcrever_selecionado", "analisado": "editor", "revisados": "editor",
                    "episodio": "editor", "agendado": "publicar",
                    "aprovados": "editor", "gerados": "editor", "agendados": "publicar",
                    "analisada": "serie_na_tela_nova", "roteiro": "serie_na_tela_nova",
                    "montada": "revisar_retrospectiva", "gerada": "revisar_retrospectiva"}  # fmt: skip

    def botoes_do_topo(self) -> list:
        return [("Nova retrospectiva", self.nova_retrospectiva), ("Juntar vídeos", self.juntar)]

    def botoes_do_projeto(self) -> list:
        return [("▶ Assistir", self.assistir), ("Abrir pasta", self.abrir_pasta), ("Excluir...", self.excluir)]

    def detalhes_etapas(self, i: dict) -> dict:
        from nucleo.etapas import contagem_episodios

        num = i.get("numeros_longo") or {}
        if num.get("compilacao"):
            return {"montada": f"{num['clipes']} clipes"} if num.get("clipes") else {}
        out = {"revisados": f"{num['revisadas']}/{num['sugestoes']}"} if num.get("sugestoes") else {}
        episodios = num.get("episodios") or []
        if len(episodios) > 1:  # live separada em episodios: quantos de cada etapa
            n = len(episodios)
            aprovados, gerados, agendados = contagem_episodios(episodios)
            out.update(aprovados=f"{aprovados}/{n}", gerados=f"{gerados}/{n}", agendados=f"{agendados}/{n}")
        return out

    def transcrever_selecionado(self):
        """Transcreve de novo a live selecionada (e ja analisa)."""
        from nucleo.miniatura import video_do_projeto

        i = self.selecionado()
        video = video_do_projeto(i["pasta"]) if i else None
        rodar_script("nucleo.transcrever", "--analisar", *([video] if video else []))

    def itens_do_menu(self, i: dict) -> list:
        if i.get("tipo") == "melhores_serie":  # a revisao da serie so existe na interface nova (1.20.0)
            return [(tema.com_icone("editar", "Revisar os momentos (na interface nova)"), self.serie_na_tela_nova),
                    None, (tema.com_icone("pasta", "Abrir a pasta"), self.abrir_pasta)]  # fmt: skip
        if i.get("tipo") == "compilacao":
            return [(tema.com_icone("editar", "Revisar a retrospectiva (lista de clipes)"), self.revisar_retrospectiva),
                    (tema.com_icone("de_novo", "Montar de novo (Claude)"), self.montar_de_novo),
                    (tema.com_icone("gerar", "Gerar a retrospectiva"), self.gerar_retrospectiva),
                    (tema.com_icone("assistir", "Assistir a retrospectiva"), self.assistir),
                    (tema.com_icone("agendar", "Publicar a retrospectiva"), self.publicar),
                    None, (tema.com_icone("pasta", "Abrir a pasta"), self.abrir_pasta)]  # fmt: skip
        return [
            (tema.com_icone("transcrever", "Transcrever a live"), self.transcrever),
            (tema.com_icone("editor", "Editar (editor de vídeo + Auto-Edit)"), self.editor),
            (tema.com_icone("editor", "Editar no editor novo (em teste)"), self.editor_novo),
            (tema.com_icone("claude", "Edição do Claude (cortes grandes) / revisar a lista"), self.editar_longo),
            (tema.com_icone("de_novo", "Pedir a edição de novo ao Claude"), self.editar_com_claude),
            (tema.com_icone("copiar", "Copiar pedido de edição (colar no Claude)"), lambda: self.studio.pedir_edicao(self.exigir())),
            (tema.com_icone("copiar", "Colar edicao.json"), lambda: self.studio.colar_edicao(self.exigir())),
            (tema.com_icone("assistir", "Assistir o episódio editado"), self.assistir),
            (tema.com_icone("agendar", "Publicar o episódio"), self.publicar),
            None,
            (tema.com_icone("pasta", "Abrir pasta do episódio"), self.abrir_pasta),
        ]

    def itens_do_menu_varios(self, selecionados: list) -> list:
        return [(tema.com_icone("claude", f"Analisar as {len(selecionados)} lives (Auto-Edit)"), lambda: self.analisar_varios(selecionados)),
                (tema.com_icone("claude", f"Analisar as {len(selecionados)} sem o Claude (mais rápido)"),
                 lambda: self.analisar_varios(selecionados, False))]  # fmt: skip

    def acao_varios(self, selecionados: list):
        return (f"Analisar as {len(selecionados)} lives (Auto-Edit)", lambda: self.analisar_varios(selecionados))

    def codigo_passo(self, info: dict) -> str:
        return info.get("proximo_longo", "")

    def valores(self, i: dict) -> tuple:
        if i.get("tipo") == "compilacao":
            return ("retrospectiva", STATUS.get(i.get("proximo_longo", ""), ""))
        if i.get("tipo") == "melhores_serie":
            from nucleo.etapas import e_do_ano

            situacao = STATUS.get(i.get("proximo_longo", ""), "")
            return ("retrospectiva", situacao.replace("Série:", "Retrospectiva:")) if e_do_ano(i) else ("série", situacao)
        if i.get("fonte_baixada"):
            return ("baixada", STATUS.get(i.get("proximo_longo", ""), "Preparando"))
        quem = (i.get("numeros_longo") or {}).get("quem_editou") or texto_edicao(i["pasta"])
        return (quem, texto_analisando(i["pasta"]) or STATUS.get(i.get("proximo_longo", ""), ""))

    def preencher(self, projetos: dict):
        super().preencher(projetos)
        if not getattr(self, "_vigiando_analises", False):
            self._vigiando_analises = True
            self.after(3000, self._conferir_analises)

    def _conferir_analises(self):
        """1.16.0: a analise roda escondida (depois da transcricao ou aberta pelo editor): a cada 3 s a Situacao mostra
        "Analisando xx%", para voce achar a live (antes ela "sumia" e so dava para ver abrindo o editor)."""
        try:
            if not self.winfo_exists():
                return
            for n, info in self.projetos.items():
                if self.tree.exists(n) and info.get("tipo") != "compilacao" and not info.get("fonte_baixada"):
                    self.tree.set(n, "status", self.valores(info)[1])
            self.after(3000, self._conferir_analises)
        except Exception:  # a tela foi fechada (o Studio fechando): para de conferir
            pass

    def texto_passo(self, i: dict) -> str:
        """1.13.0: o cartao mostra os numeros de verdade (no lugar da mesma frase para toda live)."""
        from datetime import datetime

        from nucleo.comum import tempo_txt
        from publicacao.horario import texto_horario

        num = i.get("numeros_longo") or {}
        if num.get("compilacao"):
            return self.texto_retrospectiva(i, num)
        if not i.get("transcrito"):
            return i["passo_longo"]
        linhas = []
        if num.get("duracao"):
            final = num.get("final")
            linhas.append(f"Duração: {tempo_txt(num['duracao'])}"
                          + (f"  →  {tempo_txt(final)} (prevista)" if final is not None else ""))  # fmt: skip
        if num.get("sugestoes"):
            linhas.append(f"Sugestões de corte revisadas: {num['revisadas']} de {num['sugestoes']}")
        elif not num.get("analisado"):
            linhas.append("Ainda sem análise: o editor analisa sozinho ao abrir")
        linhas.append("Outro no final: encontrado" if num.get("outro") else "Outro no final: não encontrado (pasta outro)")
        episodios = num.get("episodios") or []
        if len(episodios) > 1:  # a live virou varios episodios: um por linha
            from videos_longos.episodios import GERADO, GERAR_DE_NOVO

            linhas.append(f"Separada em {len(episodios)} episódios:")
            for k, e in enumerate(episodios, 1):
                titulo = e.get("titulo") or "(sem título)"
                titulo = titulo if len(titulo) <= 30 else titulo[:29] + "…"
                partes = [f"Ep {k}", tempo_txt(e.get("final") or 0), titulo]
                partes.append("aprovado" if e.get("aprovado") else "falta aprovar")
                partes += {GERADO: ["gerado"], GERAR_DE_NOVO: ["gerar de novo"]}.get(e.get("gerado"), [])
                if e.get("agendado"):
                    partes.append("agendado")
                linhas.append("   " + " · ".join(partes))
        elif num.get("agendado_para"):
            linhas.append(f"Agendado para {texto_horario(num['agendado_para'])}")
        elif num.get("gerado_em"):
            linhas.append(f"Episódio gerado em {datetime.fromtimestamp(num['gerado_em']):%d/%m às %H:%M}")
        return "\n".join(linhas)

    def pasta_para_abrir(self, i: dict):
        return i["pasta"] / "episodio" if (i["pasta"] / "episodio").exists() else i["pasta"]

    def texto_retrospectiva(self, i: dict, num: dict) -> str:
        from datetime import datetime

        from nucleo.comum import tempo_txt
        from publicacao.horario import texto_horario

        linhas = [f"Retrospectiva de {num['fontes']} live(s)"]
        if num.get("clipes"):
            linhas.append(f"{num['clipes']} clipes · {tempo_txt(num['duracao'])}"
                          + (f" (pedido: {tempo_txt(num['alvo'])})" if num.get("alvo") else ""))  # fmt: skip
        if num.get("titulo"):
            linhas.append(f"Título: {num['titulo']}")
        if num.get("agendado_para"):
            linhas.append(f"Agendada para {texto_horario(num['agendado_para'])}")
        elif num.get("gerado_em"):
            linhas.append(f"Gerada em {datetime.fromtimestamp(num['gerado_em']):%d/%m às %H:%M}"
                          + ("" if num.get("gerado_atual") else " (a lista mudou depois)"))  # fmt: skip
        linhas.append(i["passo_longo"])
        return "\n".join(linhas)

    # ---------------------------------------------------------- retrospectiva (Fase 6)
    def serie_na_tela_nova(self):
        """1.20.0: revisar, gerar e publicar os melhores momentos de serie so existe na interface nova."""
        messagebox.showinfo("Melhores momentos de série", "Revisar, gerar e publicar a série fica na interface nova: "
                            "feche este Studio e abra o FamosoZora Studio de novo (Vídeos longos > a série).")  # fmt: skip

    def nova_retrospectiva(self):
        from interface.janela_nova_retrospectiva import JanelaNovaRetrospectiva

        return JanelaNovaRetrospectiva.abrir(self.studio)

    def revisar_retrospectiva(self):
        from interface.janela_retrospectiva import JanelaRetrospectiva

        i = self.exigir()
        if not i:
            return None
        if i.get("tipo") != "compilacao":
            return self.nova_retrospectiva()
        return JanelaRetrospectiva.abrir(self.studio, i["pasta"])

    def montar_de_novo(self):
        from interface.janela_retrospectiva import ja_rodando

        i = self.exigir()
        if i and ja_rodando(i["pasta"]):
            messagebox.showinfo("Retrospectiva", "Esta retrospectiva já está sendo montada ou gerada (veja em "
                                "\"Abertas agora\").")  # fmt: skip
        elif i and messagebox.askyesno("Montar de novo", "O Claude escolhe os momentos de novo e a lista de agora é "
                                     "trocada.\n\nMontar de novo?"):  # fmt: skip
            rodar_script("videos_longos.compilacao", i["pasta"], "--preparar")

    def gerar_retrospectiva(self):
        from interface.janela_retrospectiva import ja_rodando

        i = self.exigir()
        if i and ja_rodando(i["pasta"]):
            messagebox.showinfo("Retrospectiva", "Esta retrospectiva já está sendo montada ou gerada (veja em "
                                "\"Abertas agora\").")  # fmt: skip
        elif i:
            rodar_script("videos_longos.gerar_compilacao", i["pasta"])

    # ---------------------------------------------------------- passos
    def juntar(self):
        """Abre a tela "Juntar vídeos" dentro do Studio (1.13.0). A janela antiga (juntar_videos_gui.ps1) continua no
        app por esta versao, mas nenhum botao abre mais ela: sai na proxima versao."""
        from interface.janela_juntar import JanelaJuntar

        return JanelaJuntar.abrir(self.studio)

    def transcrever(self):
        """Transcreve e ja analisa a live (Auto-Edit): o editor abre com as sugestoes de corte prontas."""
        rodar_script("nucleo.transcrever", "--analisar")

    def editar_longo(self):
        i = self.exigir()
        if not i:
            return
        if not i["transcrito"]:
            messagebox.showinfo("Editar vídeo longo", "Essa live ainda não foi transcrita. Faça a etapa “Transcrito” antes.")
            return
        if not tem_edicao_do_claude(ler_json(i["pasta"] / "edicao.json", {})):
            self.editar_com_claude()  # o edicao.json pode existir so com os cortes do Auto-Edit (tela ficava vazia)
            return
        self.abrir_revisao(i)

    def editor(self):
        """O editor de video do Studio (Auto-Edit): sugere os cortes, voce revisa em ate 4x e gera o episodio."""
        i = self.exigir()
        if not i:
            return
        if i.get("tipo") == "melhores_serie":
            return self.serie_na_tela_nova()
        if i.get("tipo") == "compilacao":  # a retrospectiva nao tem live: a revisao dela e a lista de clipes
            return self.revisar_retrospectiva()
        if not i["transcrito"] and not messagebox.askyesno(
            "Editar", "Essa live ainda não foi transcrita. Sem a transcrição, o Studio não sabe onde você fala e "
            "corta pior.\n\nAbrir o editor assim mesmo?"):  # fmt: skip
            return
        from editor.janela_editor import JanelaEditor

        return JanelaEditor.abrir_longo(self.studio, i)

    def editor_novo(self):
        """1.17.0: o editor de video da interface nova (HTML no pywebview), numa janela a parte. So abre live ja
        analisada (ele ainda nao analisa sozinho como o editor de antes). Plano: docs/INTERFACE_NOVA.md."""
        i = self.exigir()
        if not i:
            return
        analise = i["pasta"] / "analise"
        if not ((analise / "som.json").exists() and (analise / "proxy.mp4").exists()):
            messagebox.showinfo("Editor novo", "Essa live ainda não foi analisada pelo Auto-Edit (ou a cópia leve foi "
                                "para a Lixeira). Abra uma vez no “Editar” de sempre: ele analisa sozinho. Depois "
                                "o editor novo abre.")  # fmt: skip
            return
        rodar_script("interface_web.janela", i["pasta"].name, console=False)

    def analisar_varios(self, selecionados: list, usar_claude: bool = True):
        from editor.janela_analise_lote import JanelaAnaliseLote

        sem = [i["nome"] for i in selecionados if not i["transcrito"]]
        if sem and not messagebox.askyesno("Analisar", f"{len(sem)} live(s) ainda sem transcrição (o corte fica "
                                           "pior):\n" + "\n".join(sem[:5]) + "\n\nAnalisar assim mesmo?"):  # fmt: skip
            return
        JanelaAnaliseLote(self.studio, selecionados, usar_claude)

    def abrir_revisao(self, i: dict):
        """A revisao do video longo (uma por projeto: clicar de novo traz a que ja esta aberta)."""
        from interface.utilidades import janela_ja_aberta, lembrar_janela

        chave = ("edicao", str(i["pasta"]))
        return janela_ja_aberta(chave) or lembrar_janela(chave, JanelaEdicao(self.studio, i))

    def assistir(self):
        """Abre o episodio ja editado (o .mp4 gerado) no player do PC."""
        from interface.utilidades import abrir
        from publicacao.rascunhos import episodio_do_projeto

        i = self.exigir()
        if not i:
            return
        arq = episodio_do_projeto(i["pasta"])
        if not arq:  # live separada em episodios: o primeiro que ja foi gerado
            pastas = sorted((i["pasta"] / "episodio").glob("ep*"), key=lambda p: (len(p.name), p.name))
            arq = next((a for a in (episodio_do_projeto(p, direto=True) for p in pastas) if a), None)
        if not arq:
            messagebox.showinfo("Assistir", "Esse vídeo ainda não tem episódio gerado. Gere o episódio antes.")
            return
        abrir(arq)

    def publicar(self):
        i = self.exigir()
        if i and i.get("tipo") == "melhores_serie":
            self.serie_na_tela_nova()
        elif i:
            self.studio.publicar_longo(i)

    def editar_com_claude(self, parent=None):
        """Editar com o Claude: com o Claude Code no PC, manda a transcricao e recebe o edicao.json sozinho."""
        from nucleo import claude_local

        i = self.exigir()
        if not i:
            return
        if not claude_local.disponivel():
            self.studio.pedir_edicao(i, parent)
            return
        from interface.utilidades import janela_ja_aberta, lembrar_janela

        chave = ("claude", "edicao", str(i["pasta"]))
        if janela_ja_aberta(chave):  # o Claude ja esta editando esta live: nao pede duas vezes
            self.studio.notificar("O Claude já está editando esse vídeo. Acompanhe na janela dele.", "info")
            return
        if tem_edicao_do_claude(ler_json(i["pasta"] / "edicao.json", {})) and not messagebox.askyesno(
            "Editar com o Claude", "Essa live já tem uma edição.\n\nPedir de novo ao Claude? A atual vai para "
            "edicao_anterior.json.", parent=parent or self.studio.raiz):  # fmt: skip
            return
        from interface.janela_claude import JanelaClaude
        from interface.utilidades import ARQ_DIRETRIZES
        from nucleo.comum import carregar_config
        from videos_longos.edicao_com_claude import editar_longo

        cfg = carregar_config()

        def trabalho(cancelar, progresso, avisar):
            return editar_longo(i["pasta"], i["nome"], cfg, ARQ_DIRETRIZES, cancelar, progresso, avisar)

        lembrar_janela(
            chave,
            JanelaClaude(
                self.studio,
                "Editar com o Claude",
                f'O Claude está lendo a transcrição de "{i["nome"]}" e marcando as partes sem jogo, no estilo '
                "programa de TV. Você revisa tudo antes de gerar.",
                trabalho,
                lambda r: self.edicao_chegou(i, r),
                parent,
            ),
        )

    def edicao_chegou(self, i: dict, resultado):
        from videos_longos.edicao_com_claude import salvar_edicao

        dados, avisos = resultado
        mudou = salvar_edicao(i["pasta"], dados)
        self.studio.atualizar()
        self.studio.notificar(f"Edição pronta: {len(dados.get('cortes') or [])} trecho(s) para remover e "
                              f"{len(dados.get('capitulos') or [])} capítulo(s). Revise antes de gerar.", "ok", 7)  # fmt: skip
        if mudou:  # 1.23.0: conversa que o Claude tirou virou sugestao, desfecho ganhou a explicacao de volta...
            messagebox.showinfo("Edição do Claude", "O Studio ajustou a edição:\n\n- " + "\n- ".join(mudou[:10]))
        self.abrir_revisao(i)


def texto_analisando(pasta) -> str:
    """"Analisando 23%" se a analise desta live esta rodando agora (em qualquer processo); senao vazio."""
    from autoedit import analisar
    from nucleo.progresso import ler_linha

    try:
        info = analisar.andamento(pasta)
    except Exception:
        return ""
    if not info:
        return ""
    lido = ler_linha(info.get("linha") or "")
    pct = lido["pct"] if lido and lido.get("pct") is not None else None
    return f"Analisando {pct:.0f}%" if pct is not None else "Analisando..."
