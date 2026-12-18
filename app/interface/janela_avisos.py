# Lista dos avisos (1.13.0): o que o sino da barra lateral abre. Mostra os ultimos 30 avisos do canto ("Short
# renderizado", "deu erro"...) com a hora e a cor do tipo, o mais novo em cima. Abrir a lista marca tudo como lido.
# Os avisos ficam so na memoria (nucleo nenhum grava nada): fechar o Studio limpa a lista.
import tkinter as tk
from tkinter import ttk

from interface import notificacao, tema
from interface.telas import nova_janela
from interface.utilidades import janela_ja_aberta, lembrar_janela

NOME_DO_TIPO = {"ok": "pronto", "info": "aviso", "aviso": "atenção", "erro": "erro"}


class JanelaAvisos:
    @classmethod
    def abrir(cls, studio):
        return janela_ja_aberta("avisos") or lembrar_janela("avisos", cls(studio))

    def __init__(self, studio):
        self.studio = studio
        self.jan = nova_janela(studio.raiz)
        self.jan.title("Avisos")
        self.jan.configure(bg=tema.FUNDO)
        self.jan.geometry("640x560")
        topo = tk.Frame(self.jan, bg=tema.FUNDO)
        topo.pack(fill="x", padx=tema.ESP_XG, pady=(tema.ESP_G, tema.ESP_M))
        tema.rotulo(topo, "Avisos", "titulo_2").pack(side="left")
        ttk.Button(topo, text="Limpar a lista", style="Extra.TButton", command=self.limpar).pack(side="right")
        tema.rotulo(self.jan, f"Os últimos {notificacao.MAXIMO_GUARDADO} avisos, o mais novo em cima. "
                    "Somem quando o Studio fecha.", "secundario").pack(fill="x", padx=tema.ESP_XG)  # fmt: skip
        self.lista = tk.Frame(self.jan, bg=tema.FUNDO)
        self.lista.pack(fill="both", expand=True, padx=tema.ESP_XG, pady=(tema.ESP_M, tema.ESP_G))
        self.linhas = []  # (os testes leem) [(tipo, texto)]
        self.desenhar()
        notificacao.ao_mudar(self._mudou)

    def _mudou(self):
        if not self.jan.winfo_exists():
            raise tk.TclError("fechada")
        self.jan.after_idle(self.desenhar)

    def desenhar(self):
        if not self.jan.winfo_exists():
            return
        for w in self.lista.winfo_children():
            w.destroy()
        self.linhas = []
        avisos = list(reversed(notificacao.HISTORICO))
        if not avisos:
            tema.rotulo(self.lista, "Nenhum aviso por enquanto.", "secundario").pack(anchor="w", pady=tema.ESP_G)
        for a in avisos:
            cor = notificacao.CORES.get(a["tipo"], tema.DESTAQUE)
            linha = tk.Frame(self.lista, bg=tema.PAINEL)
            linha.pack(fill="x", pady=(0, tema.ESP_P))
            tk.Frame(linha, bg=cor, width=4).pack(side="left", fill="y")
            tk.Label(linha, text=a["hora"].strftime("%H:%M"), bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_PEQUENA,
                     width=6).pack(side="left", padx=(tema.ESP_M, 0), anchor="n", pady=tema.ESP_M)  # fmt: skip
            texto = tk.Label(linha, text=a["texto"], bg=tema.PAINEL, font=tema.F_TEXTO, anchor="w", justify="left",
                             fg=tema.VERMELHO if a["tipo"] == "erro" else tema.TEXTO, wraplength=440)  # fmt: skip
            texto.pack(side="left", fill="x", expand=True, padx=tema.ESP_M, pady=tema.ESP_M)
            tk.Label(linha, text=NOME_DO_TIPO.get(a["tipo"], ""), bg=tema.PAINEL, fg=cor, font=tema.F_PEQUENA).pack(
                side="right", anchor="n", padx=tema.ESP_M, pady=tema.ESP_M)
            self.linhas.append((a["tipo"], a["texto"]))
        if notificacao.nao_lidos():
            notificacao.marcar_lidos()  # abriu = viu (o sino zera)

    def limpar(self):
        notificacao.limpar_historico()
