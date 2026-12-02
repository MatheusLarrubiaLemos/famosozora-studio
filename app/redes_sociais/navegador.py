# O navegador do robo: um Chrome (ou Edge) com um perfil SO do Studio, em
# %LOCALAPPDATA%\FamosoZora Studio\redes_sociais\navegador\<chrome|msedge> (o login do Chrome nao serve no Edge, por
# isso uma pasta para cada). Nao usa o seu Chrome do dia a dia e nao baixa navegador nenhum.
# A biblioteca patchright (Playwright "nao detectavel") so e importada aqui dentro: sem ela o Studio abre normal.
# Privacidade: o robo olha so o NOME do cookie de sessao (nunca o valor), o studio.log recebe so o passo
# ("TikTok: legenda ok") e prints/HTML de erro ficam so neste PC (nunca vao no relato de bug).
import os
import random
import re
import shutil
import time
import unicodedata
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from nucleo.registro import registrar
from redes_sociais import estado
from redes_sociais.seletores import COMUM, COOKIE_SESSAO, TODOS, URLS

PASTA_PERFIS = estado.PASTA_ROBO / "navegador"
PASTA_PROVAS = estado.PASTA_ROBO / "provas"
PASTA_ERROS = estado.PASTA_ROBO / "erros"
GUARDAR_ERROS = 20
GUARDAR_PROVAS = 30
FALTA_BIBLIOTECA = "Falta a parte do robô (biblioteca patchright). Atualize o Studio."


class Falha(Exception):
    """Algo deu errado num passo. situacao: erro / conferir / precisa_login."""

    def __init__(self, passo: str, mensagem: str, situacao: str = "erro"):
        super().__init__(mensagem)
        self.passo, self.situacao = passo, situacao


class RoboOcupado(Exception):
    pass


class Resultado:
    """O fim de uma rede: status (postado / erro / conferir / precisa_login / ensaio_ok), passo, erro, link e print."""

    def __init__(self, status: str, passo: str = "", erro: str = "", link: str = "", print_: str = ""):
        self.status, self.passo, self.erro, self.link, self.print = status, passo, erro, link, print_

    def __repr__(self):
        return f"Resultado({self.status!r}, passo={self.passo!r}, erro={self.erro!r})"


def tem_biblioteca() -> bool:
    try:
        import patchright  # noqa: F401
    except ImportError:
        return False
    return True


def achar_exe(canal: str):
    """O chrome.exe / msedge.exe instalado (ou None)."""
    if os.name != "nt":
        if canal == "chrome":
            return shutil.which("google-chrome") or shutil.which("chromium")
        return shutil.which("microsoft-edge")
    rel = {"chrome": r"Google\Chrome\Application\chrome.exe", "msedge": r"Microsoft\Edge\Application\msedge.exe"}[canal]
    for var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        base = os.environ.get(var)
        if base and (Path(base) / rel).is_file():
            return str(Path(base) / rel)
    return None


def canais(escolha: str) -> list:
    """A ordem de navegadores a tentar. auto = Chrome se tiver, senao Edge."""
    if escolha in ("chrome", "msedge"):
        return [escolha]
    tem_chrome = achar_exe("chrome") is not None
    return ["chrome", "msedge"] if tem_chrome or os.name != "nt" else ["msedge", "chrome"]


def pasta_perfil(canal: str) -> Path:
    return PASTA_PERFIS / canal


def normalizar(t: str) -> str:
    """Para comparar a legenda lida de volta: sem espacos/quebras e com os acentos no mesmo formato."""
    t = unicodedata.normalize("NFC", t or "")
    return re.sub(r"[\s​‌﻿ ]+", "", t)


def _limpar_pasta(pasta: Path, manter: int):
    try:
        arquivos = sorted((p for p in pasta.glob("*") if p.is_file()), key=lambda p: p.stat().st_mtime)
        for velho in arquivos[:-manter]:
            velho.unlink(missing_ok=True)
    except OSError:
        pass


def _r(texto):
    return re.compile(texto, re.I)


class Robo:
    """O que os passos do TikTok e do Instagram usam. Os passos so falam com o Robo (nunca direto com a pagina):
    assim os testes trocam o Robo por um falso, sem navegador."""

    def __init__(self, contexto, canal: str, avisar=print):
        self.ctx = contexto
        self.canal = canal
        self.avisar = avisar

    # ---------------------------------------------- paginas
    def nova_pagina(self):
        paginas = [p for p in self.ctx.pages if p.url in ("about:blank", "")]
        return paginas[0] if paginas else self.ctx.new_page()

    def ir(self, pagina, url: str):
        pagina.goto(url, wait_until="domcontentloaded", timeout=90000)
        time.sleep(3)

    def url(self, pagina) -> str:
        try:
            return pagina.url or ""
        except Exception:
            return ""

    def minimizar(self, pagina):
        try:
            cdp = self.ctx.new_cdp_session(pagina)
            janela = cdp.send("Browser.getWindowForTarget")
            cdp.send("Browser.setWindowBounds", {"windowId": janela["windowId"], "bounds": {"windowState": "minimized"}})
        except Exception as e:
            registrar(f"redes sociais: nao consegui minimizar a janela ({type(e).__name__})")

    def logado(self, rede: str) -> bool:
        """So o NOME do cookie de sessao (o valor nunca e lido nem gravado)."""
        try:
            nomes = {c["name"] for c in self.ctx.cookies([URLS[rede]["dominio"]])}
        except Exception:
            return False
        return any(n in nomes for n in COOKIE_SESSAO[rede])

    @staticmethod
    def pausa(minimo=0.6, maximo=1.6):
        time.sleep(random.uniform(minimo, maximo))

    # ---------------------------------------------- achar e mexer
    def _localizar(self, quadro, alt):
        tipo = alt[0]
        if tipo == "css":
            return quadro.locator(alt[1])
        if tipo == "papel":
            return quadro.get_by_role(alt[1], name=_r(alt[2]))
        return quadro.get_by_text(_r(alt[1]))

    def achar(self, pagina, alternativas, tempo: float = 20.0, visivel: bool = True, nome: str = ""):
        """Tenta as alternativas na ordem, em todos os quadros da pagina, ate 'tempo' segundos. Devolve o elemento
        ou None. O log anota so qual alternativa funcionou."""
        fim = time.monotonic() + tempo
        while True:
            for k, alt in enumerate(alternativas, 1):
                for quadro in list(pagina.frames):
                    try:
                        loc = self._localizar(quadro, alt)
                        for j in range(min(loc.count(), 6)):
                            item = loc.nth(j)
                            if not visivel or item.is_visible():
                                if nome:
                                    registrar(f"redes sociais: {nome}: alternativa {k}")
                                return item
                    except Exception:
                        continue
            if time.monotonic() >= fim:
                return None
            time.sleep(0.4)

    def tem(self, pagina, alternativas) -> bool:
        return self.achar(pagina, alternativas, 0) is not None

    def clicar(self, elemento, tempo: float = 10.0):
        elemento.click(timeout=tempo * 1000)

    def enviar_arquivo(self, campo, caminho: Path):
        campo.set_input_files(str(caminho))  # nunca clicar no campo: abriria a janela de arquivos do Windows

    def texto_de(self, elemento) -> str:
        try:
            return " ".join((elemento.inner_text(timeout=3000) or "").split())
        except Exception:
            return ""

    def habilitado(self, elemento) -> bool:
        try:
            return elemento.is_enabled() and elemento.get_attribute("aria-disabled") != "true"
        except Exception:
            return False

    def fechar_avisos(self, pagina, rede: str):
        """Cookies: recusa os opcionais. TikTok: fecha avisos pequenos com um botao seguro. Instagram: "Agora nao"."""
        for _ in range(4):
            botao = self.achar(pagina, COMUM["recusar_cookies"], 0)
            if botao is not None:
                try:
                    self.clicar(botao, 5)
                    registrar(f"redes sociais: {rede}: aviso de cookies recusado")
                    time.sleep(1)
                    continue
                except Exception:
                    pass
            if rede == "instagram":
                botao = self.achar(pagina, TODOS["instagram"]["agora_nao"], 0)
                if botao is None:
                    return
                try:
                    self.clicar(botao, 5)
                    time.sleep(1)
                    continue
                except Exception:
                    return
            if not self._fechar_aviso_pequeno(pagina, rede):
                return

    def _fechar_aviso_pequeno(self, pagina, rede) -> bool:
        dialogos = pagina.locator('[role="dialog"], [role="alertdialog"], [class*="modal" i]')
        try:
            for j in range(min(dialogos.count(), 5)):
                d = dialogos.nth(j)
                if not d.is_visible():
                    continue
                if len(" ".join((d.inner_text(timeout=2000) or "").split())) > 400:
                    continue  # nao e um aviso pequeno (pode ser o formulario inteiro): nao mexe
                b = d.get_by_role("button", name=_r(COMUM["fechar_aviso"]))
                if b.count() and b.first.is_visible():
                    b.first.click(timeout=5000)
                    registrar(f"redes sociais: {rede}: aviso fechado")
                    time.sleep(1)
                    return True
        except Exception:
            pass
        return False

    def esperar_verificacao(self, pagina, rede: str, tempo: float = 180) -> bool:
        """Captcha ou "confirme que e voce" no caminho: o robo NUNCA tenta resolver. Pede para voce resolver na
        janela e espera ate 3 min. True = nao tinha ou sumiu; False = continuou la."""
        if not self.tem(pagina, COMUM["verificacao"]):
            return True
        self.avisar(f"{rede}: Resolva a verificação na janela do robô (espero até 3 min).")
        registrar(f"redes sociais: {rede}: verificacao na tela, esperando")
        fim = time.monotonic() + tempo
        while time.monotonic() < fim:
            time.sleep(3)
            if not self.tem(pagina, COMUM["verificacao"]):
                return True
        return False

    # ---------------------------------------------- legenda
    def ler_editor(self, editor) -> str:
        try:
            return editor.inner_text(timeout=3000)
        except Exception:
            return ""

    def _clicar_editor(self, pagina, editor, rede):
        try:
            editor.click(timeout=8000)
        except Exception:  # um aviso por cima segura o clique: fecha e tenta de novo
            self.fechar_avisos(pagina, rede)
            editor.click(timeout=10000)

    def limpar_editor(self, pagina, editor, rede) -> bool:
        self._clicar_editor(pagina, editor, rede)
        time.sleep(0.2)
        pagina.keyboard.press("Control+A")
        pagina.keyboard.press("Backspace")
        time.sleep(0.5)
        return normalizar(self.ler_editor(editor)) == ""

    def _sugestao_aberta(self, pagina, rede) -> bool:
        return self.tem(pagina, TODOS[rede]["sugestoes"])

    def _escrever(self, pagina, editor, rede, metodo, texto):
        self._clicar_editor(pagina, editor, rede)
        time.sleep(0.3)
        if metodo == "colar":  # um "colar" com o texto, sem mexer na area de transferencia do PC
            js = """(el, t) => { const alvo = (document.activeElement && el.contains(document.activeElement))
                       ? document.activeElement : el;
                     const dt = new DataTransfer(); dt.setData('text/plain', t);
                     alvo.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true})); }"""
            editor.evaluate(js, texto)
            time.sleep(0.8)
            if normalizar(self.ler_editor(editor)) == "":
                try:
                    editor.evaluate(js, texto, isolated_context=False)
                except TypeError:
                    pass
        elif metodo == "inserir":
            pagina.keyboard.insert_text(texto)
        else:  # digitar letra por letra; a lista de # e @ aberta fecha com um espaco antes do Enter
            linhas = texto.split("\n")
            for k, linha in enumerate(linhas):
                if linha:
                    pagina.keyboard.type(linha, delay=random.randint(20, 45))
                time.sleep(0.5)
                if self._sugestao_aberta(pagina, rede):
                    pagina.keyboard.type(" ")
                    time.sleep(0.3)
                if k < len(linhas) - 1:
                    pagina.keyboard.press("Enter")
        time.sleep(0.8)
        if self._sugestao_aberta(pagina, rede):
            pagina.keyboard.type(" ")
            time.sleep(0.3)

    def escrever_legenda(self, pagina, editor, rede: str, texto: str) -> bool:
        """Apaga o que tiver na caixa, escreve a legenda e LE DE VOLTA. Tenta 3 jeitos (colar, inserir, digitar);
        True = ficou igual (sem contar espacos). False = nenhum jeito deu certo (nao publica)."""
        for metodo in ("colar", "inserir", "digitar"):
            self.limpar_editor(pagina, editor, rede)
            self._escrever(pagina, editor, rede, metodo, texto)
            if normalizar(self.ler_editor(editor)) == normalizar(texto):
                registrar(f"redes sociais: {rede}: legenda ok ({metodo})")
                return True
            registrar(f"redes sociais: {rede}: legenda diferente com '{metodo}', tentando outro jeito")
        return False

    # ---------------------------------------------- TikTok: quem pode ver
    def visibilidade_todos(self, pagina) -> bool | None:
        """"Quem pode ver este video" = Todos. None = nao achei (segue: o padrao do TikTok ja e Todos)."""
        sel = TODOS["tiktok"]
        rotulo = self.achar(pagina, sel["quem_pode_ver"], 10)
        if rotulo is None:
            return None
        caixa = self._perto_de(pagina, rotulo, sel["caixa_quem_pode_ver"])
        if caixa is None:
            return None
        if _r(sel["todos"]).search(self.texto_de(caixa)):
            return True
        caixa.click(timeout=5000)
        time.sleep(1)
        opcoes = pagina.locator(sel["opcoes"])
        for j in range(min(opcoes.count(), 12)):
            o = opcoes.nth(j)
            try:
                if o.is_visible() and _r(sel["todos"]).search(self.texto_de(o)):
                    o.click(timeout=5000)
                    time.sleep(0.8)
                    return bool(_r(sel["todos"]).search(self.texto_de(caixa)))
            except Exception:
                continue
        return False

    @staticmethod
    def _perto_de(pagina, rotulo, seletor):
        try:
            r = rotulo.bounding_box()
            cands = pagina.locator(seletor)
            melhor, dist = None, 1e9
            for j in range(min(cands.count(), 40)):
                c = cands.nth(j)
                if not c.is_visible():
                    continue
                b = c.bounding_box()
                if not b or not r or b["y"] < r["y"] - 10:
                    continue
                d = abs(b["y"] - r["y"]) + abs(b["x"] - r["x"]) * 0.3
                if d < dist and d < 250:
                    melhor, dist = c, d
            return melhor
        except Exception:
            return None

    # ---------------------------------------------- provas e erros (so neste PC)
    def guardar_print(self, pagina, rede: str, titulo: str) -> str:
        PASTA_PROVAS.mkdir(parents=True, exist_ok=True)
        nome = re.sub(r"[^\w-]+", "_", titulo)[:40]
        arq = PASTA_PROVAS / f"{datetime.now():%Y-%m-%d_%H%M%S}_{rede}_{nome}.png"
        try:
            pagina.screenshot(path=str(arq))
        except Exception:
            return ""
        _limpar_pasta(PASTA_PROVAS, GUARDAR_PROVAS)
        return str(arq)

    def guardar_erro(self, pagina, rede: str, passo: str) -> str:
        """Print + HTML da pagina (sem cookies). So neste PC: podem mostrar a sua conta."""
        PASTA_ERROS.mkdir(parents=True, exist_ok=True)
        base = PASTA_ERROS / f"{datetime.now():%Y-%m-%d_%H%M%S}_{rede}_{passo}"
        try:
            pagina.screenshot(path=str(base) + ".png")
            Path(str(base) + ".html").write_text(pagina.content(), encoding="utf-8")
        except Exception:
            pass
        _limpar_pasta(PASTA_ERROS, GUARDAR_ERROS * 2)
        return str(base) + ".png"

    def pegar_link(self, pagina, seletor: str) -> str:
        try:
            link = pagina.locator(seletor).first.get_attribute("href", timeout=5000) or ""
        except Exception:
            return ""
        inicio = re.match(r"https?://[^/]+", self.url(pagina))
        if link.startswith("/") and inicio:
            link = inicio.group(0) + link
        return link

    def aberto(self) -> bool:
        """A janela do robo ainda esta aberta? (voce pode fechar no X a qualquer hora)"""
        try:
            return bool(self.ctx.pages)
        except Exception:
            return False

    def esperar_fechar(self):
        """Modo assistido / abrir: espera voce fechar a janela do robo."""
        try:
            self.ctx.wait_for_event("close", timeout=0)
        except Exception:
            pass


def _mensagem_ao_abrir(e: Exception) -> str:
    texto = str(e).lower()
    if "user data directory is already in use" in texto or "existing browser session" in texto or "lock" in texto:
        return "A janela do robô já está aberta (ou o navegador ficou preso). Feche a janela do robô e tente de novo."
    if "executable doesn't exist" in texto or "is not found" in texto or "chromium distribution" in texto:
        return "Não achei esse navegador instalado neste PC."
    return f"Não consegui abrir o navegador do robô ({type(e).__name__})."


@contextmanager
def abrir(escolha: str = "auto", minimizada: bool = False, avisar=print, segurar_trava: bool = True):
    """Abre o navegador do robo (perfil proprio) e devolve um Robo. Fecha direito no fim (os cookies sao gravados no
    fechamento). Erros: RuntimeError com a mensagem para mostrar; RoboOcupado se outro robo estiver rodando."""
    try:
        from patchright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError(FALTA_BIBLIOTECA) from None
    if segurar_trava and not estado.pegar_trava_robo():
        raise RoboOcupado("O robô já está rodando. Espere ele terminar.")
    pw = None
    ctx = None
    try:
        pw = sync_playwright().start()
        ultimo = None
        for canal in canais(escolha):
            perfil = pasta_perfil(canal)
            perfil.mkdir(parents=True, exist_ok=True)
            try:
                # o que os autores do patchright recomendam: Chrome de verdade, com janela, sem user_agent proprio
                ctx = pw.chromium.launch_persistent_context(str(perfil), channel=canal, headless=False, no_viewport=True)
                registrar(f"redes sociais: navegador do robo aberto ({canal})")
                robo = Robo(ctx, canal, avisar)
                if minimizada:
                    robo.minimizar(robo.nova_pagina())
                break
            except Exception as e:
                ultimo = e
                registrar(f"redes sociais: nao abriu o {canal}", e)
                ctx = None
        if ctx is None:
            raise RuntimeError(_mensagem_ao_abrir(ultimo) if ultimo else "Não achei o Chrome nem o Edge neste PC.")
        yield robo
    finally:
        for fechar in ((lambda: ctx.close()) if ctx else None, (lambda: pw.stop()) if pw else None):
            if fechar:
                try:
                    fechar()
                except Exception:
                    pass
        if segurar_trava:
            estado.soltar_trava_robo()
