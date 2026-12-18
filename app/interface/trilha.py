# Trilha de etapas (1.13.0): mostra onde o projeto selecionado esta, nas abas Shorts e Videos longos.
#   ✓ verde = feito  ·  ● laranja, em negrito = a etapa de agora  ·  ○ cinza = ainda falta
# Clicar numa etapa feita (ou na de agora) faz a acao dela de novo, com a mesma pergunta de sempre.
# As etapas vem de nucleo/etapas.py; esta tela so desenha.
import tkinter as tk

from interface import tema
from interface.dica import dica

FEITO, AGORA, FALTA = "feito", "agora", "falta"
SIMBOLO = {FEITO: "✓", AGORA: "●", FALTA: "○"}


def situacoes(etapas: list) -> list:
    """[(codigo, nome, situacao)]: feito, agora (a primeira que falta) ou falta."""
    saida, achou = [], False
    for codigo, nome, feito in etapas:
        if feito:
            saida.append((codigo, nome, FEITO))
        elif not achou:
            saida.append((codigo, nome, AGORA))
            achou = True
        else:
            saida.append((codigo, nome, FALTA))
    return saida


class Trilha(tk.Frame):
    def __init__(self, pai, ao_clicar=None, fundo=None):
        """ao_clicar(codigo) e chamado ao clicar numa etapa feita ou na de agora."""
        self.fundo = fundo or tema.PAINEL
        super().__init__(pai, bg=self.fundo)
        self.ao_clicar = ao_clicar
        self.linhas = []  # [(codigo, situacao, quadro, simbolo, texto)] (os testes leem)

    def mostrar(self, etapas: list, detalhes: dict | None = None):
        """etapas = [(codigo, nome, feito)]; detalhes = {codigo: "2/3"} (texto pequeno do lado do nome)."""
        detalhes = detalhes or {}
        novas = [(c, n, s, detalhes.get(c, "")) for c, n, s in situacoes(etapas)]
        if novas == getattr(self, "_atual", None):
            return  # nada mudou: nao redesenha (a lista atualiza a cada 4 s)
        self._atual = novas
        for filho in self.winfo_children():
            filho.destroy()
        self.linhas = []
        for k, (codigo, nome, situacao, detalhe) in enumerate(novas):
            self._linha(codigo, nome, situacao, detalhe, ultima=k == len(novas) - 1)

    def _linha(self, codigo, nome, situacao, detalhe, ultima):
        cor = {FEITO: tema.VERDE, AGORA: tema.DESTAQUE_TEXTO, FALTA: tema.TEXTO_2}[situacao]
        clicavel = situacao in (FEITO, AGORA) and self.ao_clicar is not None
        q = tk.Frame(self, bg=self.fundo, cursor="hand2" if clicavel else "")
        q.pack(fill="x")
        simbolo = tk.Label(q, text=SIMBOLO[situacao], bg=self.fundo, fg=cor, font=tema.F_TEXTO_NEGRITO, width=2)
        simbolo.pack(side="left")
        texto = tk.Label(q, text=nome, bg=self.fundo, fg=tema.TEXTO if situacao == AGORA else cor, anchor="w",
                         font=tema.F_TEXTO_NEGRITO if situacao == AGORA else tema.F_TEXTO)  # fmt: skip
        texto.pack(side="left", padx=(tema.ESP_P, 0), pady=1)
        if detalhe:
            tk.Label(q, text=detalhe, bg=self.fundo, fg=tema.TEXTO_2, font=tema.F_PEQUENA).pack(side="right")
        if not ultima:  # o risquinho que liga uma etapa na outra (linha, nao texto)
            tk.Frame(self, bg=tema.TEXTO_2, width=1, height=6).pack(anchor="w", padx=(9, 0))
        if clicavel:
            for w in (q, simbolo, texto):
                w.configure(cursor="hand2")
                w.bind("<Button-1>", lambda e, c=codigo: self.ao_clicar(c))
            dica(texto, "Clique para fazer de novo" if situacao == FEITO else "Clique para fazer agora")
        self.linhas.append((codigo, situacao, q, simbolo, texto))

    def situacao(self, codigo: str) -> str | None:
        return next((s for c, s, *_ in self.linhas if c == codigo), None)

    def clicar(self, codigo: str):
        """Para os testes: o mesmo que clicar na etapa."""
        for c, s, *_ in self.linhas:
            if c == codigo and s in (FEITO, AGORA) and self.ao_clicar:
                self.ao_clicar(c)
                return True
        return False
