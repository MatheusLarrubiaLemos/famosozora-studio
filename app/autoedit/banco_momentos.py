# O BANCO DE MOMENTOS: tudo de bom que ja foi achado em cada live, num arquivo so (momentos.db, na pasta de trabalho).
# Responde "os melhores momentos de 2026", "as risadas de Hytale" ou "este momento ja saiu em qual video?" sem abrir
# centenas de projetos. E o que faz a retrospectiva do ano que vem virar uma consulta.
#
# A VERDADE continua nos JSON de cada projeto (analise\momentos_v2.json, analise\melhores.json, cortes.json,
# edicao.json, roteiro.json...). O banco e um indice deles: pode apagar o momentos.db, que a proxima consulta le tudo
# de novo. So duas coisas nao dao para refazer, e por isso o refazer nunca as apaga: os numeros dos videos publicados
# (tabela desempenho, preenchida na Fase 5) e as lives cujo projeto voce ja tirou do PC.
#
# Banco estragado, travado por outro programa ou pasta sem permissao NUNCA param uma analise: vai para o studio.log e a
# vida segue. Nada de WAL: a pasta de trabalho pode estar no OneDrive, e ele separaria os arquivos extras do WAL.
#
# Tabelas: lives (um video) · momentos (de uma live; "lista" = de qual JSON veio) · usos (trecho de uma live que foi
# para um video) · desempenho (numeros de um video publicado por dia) · meta (quando o banco foi refeito).
#
# Uso: python -m autoedit.banco_momentos --refazer | --resumo
import json
import re
import sqlite3
import sys
import unicodedata
from bisect import bisect_left, bisect_right
from collections import Counter
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

from autoedit.base import assinatura
from nucleo import comum
from nucleo.comum import ler_json, ler_tempo, rodar
from nucleo.registro import registrar

ARQUIVO = "momentos.db"
ESPERA = 10.0  # segundos esperando outro processo soltar o banco
DESISTIR = 3  # projetos seguidos sem conseguir gravar: o refazer para (e tenta de novo na proxima consulta)
PASTA_LEVES = (
    "_fontes"  # <retrospectiva>\_fontes\<live>\: a pasta leve que a triagem do ano cria (videos_longos/triagem.py)
)
TIPOS_DE_USO = ("short", "episodio", "serie", "top10", "retrospectiva")
NOTA_DO_DONO = 8.0  # o dono marcou e ninguem deu nota: vale como "material bom" (a nota minima da serie e 7)
MESMO = 0.5  # dois trechos sao o mesmo momento quando metade do menor esta dentro do outro

# de qual lista fica o momento quando duas listas acharam a mesma coisa (a mais completa primeiro)
LISTAS = ("momentos_v2", "momentos_janelas", "melhores", "cortes", "editor", "marcas")
# de onde veio a data da live, da mais certa para a mais incerta
ORIGENS_DA_DATA = ("anotada", "nome do vídeo", "publicação", "arquivo", "transcrição", "")

# Cada item leva o banco de uma versao para a proxima (PRAGMA user_version). Mudou uma tabela: ACRESCENTE um item.
PASSOS = (
    """
    CREATE TABLE lives (
        id INTEGER PRIMARY KEY,
        projeto TEXT NOT NULL UNIQUE,
        pasta TEXT NOT NULL,
        video TEXT, tamanho INTEGER, duracao REAL,
        jogo TEXT, serie TEXT, ep INTEGER,
        data TEXT, data_origem TEXT,
        baixada INTEGER,
        eventos TEXT,
        analisada_em TEXT
    );
    CREATE TABLE momentos (
        id INTEGER PRIMARY KEY,
        live INTEGER NOT NULL REFERENCES lives(id) ON DELETE CASCADE,
        origem TEXT NOT NULL,
        lista TEXT NOT NULL,
        id_no_projeto TEXT NOT NULL,
        fonte TEXT NOT NULL,
        inicio REAL NOT NULL, pico REAL, fim REAL NOT NULL,
        nota REAL, tipo TEXT, clima TEXT, titulo TEXT, por_que TEXT,
        pessoas TEXT, marcador INTEGER, eventos TEXT,
        UNIQUE (live, origem, lista, id_no_projeto)
    );
    CREATE TABLE usos (
        id INTEGER PRIMARY KEY,
        live INTEGER NOT NULL REFERENCES lives(id) ON DELETE CASCADE,
        origem TEXT NOT NULL,
        inicio REAL NOT NULL, fim REAL NOT NULL,
        tipo TEXT NOT NULL,
        video TEXT NOT NULL,
        titulo TEXT, quando TEXT, link TEXT,
        codigo TEXT,
        UNIQUE (live, tipo, video, inicio)
    );
    CREATE INDEX usos_codigo ON usos (codigo);
    CREATE TABLE desempenho (
        codigo TEXT NOT NULL,
        dia TEXT NOT NULL,
        views INTEGER,
        assistiu REAL,  -- % de quem viu o Short em vez de passar
        retencao REAL,  -- % do video que as pessoas viram, na media
        minutos REAL,   -- tempo de exibicao somado
        curtidas INTEGER,
        PRIMARY KEY (codigo, dia)
    );
    CREATE TABLE meta (chave TEXT PRIMARY KEY, valor TEXT)
    """,
)


class BancoNovo(sqlite3.Error):
    """O banco foi feito por uma versao mais nova do Studio: esta nao mexe nele."""


# --------------------------------------------------------------------------- abrir (e o que pode dar errado)


def arquivo() -> Path:
    return comum.PASTA_CANAL / ARQUIVO


@contextmanager
def _aberto(gravar: bool = False):
    """A conexao pronta para usar, sempre fechada no fim (no Windows, arquivo aberto nao pode ser movido). gravar=True:
    tudo o que for feito dentro entra de uma vez so, ou nada entra."""
    arq = arquivo()
    arq.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(arq, timeout=ESPERA, isolation_level=None)) as con:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        if con.execute("PRAGMA user_version").fetchone()[0] != len(PASSOS):
            _preparar(con)
        if gravar:
            con.execute("BEGIN IMMEDIATE")
        try:
            yield con
        except BaseException:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        if con.in_transaction:
            con.execute("COMMIT")


def _preparar(con):
    """Cria as tabelas ou traz um banco antigo para esta versao."""
    con.execute("BEGIN IMMEDIATE")  # outro processo pode estar criando agora: espera e confere de novo
    try:
        versao = con.execute("PRAGMA user_version").fetchone()[0]
        if versao > len(PASSOS):
            raise BancoNovo(f"o {ARQUIVO} é de uma versão mais nova do Studio ({versao})")
        for passo in PASSOS[versao:]:
            for comando in passo.split(";"):
                con.execute(comando)
        con.execute(f"PRAGMA user_version = {len(PASSOS)}")
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise


def _deixar_de_lado():
    """O arquivo esta estragado: vira momentos.estragado.db (nada e apagado) e o banco comeca vazio. Como ele fica sem
    a data do refeito_em, a proxima consulta le todos os projetos de novo."""
    arq = arquivo()
    arq.replace(arq.with_name("momentos.estragado.db"))
    diario = arq.with_name(ARQUIVO + "-journal")  # sobra de uma gravacao cortada: nao pode valer para o banco novo
    if diario.exists():
        diario.replace(arq.with_name("momentos.estragado.db-journal"))
    registrar("banco de momentos: o arquivo estava estragado; guardei como momentos.estragado.db e comecei outro")


def _tentar(o_que: str, funcao, se_falhar):
    """Roda funcao(). Qualquer problema com o banco vai para o log e devolve se_falhar: nunca derruba quem chamou."""
    for tentativa in (1, 2):
        try:
            return funcao()
        except Exception as e:  # noqa: BLE001 - o banco e so um indice: a analise do dono vale mais que ele
            # DatabaseError puro = arquivo estragado. As filhas dele (travado, sem permissao, disco cheio) nao sao isso.
            if type(e) is sqlite3.DatabaseError and tentativa == 1:
                try:
                    _deixar_de_lado()
                    continue
                except OSError as erro:
                    e = erro
            registrar(f"banco de momentos: {o_que}", e)
            return se_falhar


# --------------------------------------------------------------------------- ler os JSON de um projeto


def _relativo(pasta: Path) -> str:
    """A pasta a partir de shorts\\ (a pasta de trabalho pode mudar de lugar), com "/"."""
    try:
        return Path(pasta).resolve().relative_to(comum.PASTA_SHORTS.resolve()).as_posix()
    except ValueError:
        return str(Path(pasta).resolve())


def _pasta(relativo: str) -> Path:
    return comum.PASTA_SHORTS / relativo


def _nome_da_live(projeto: str) -> str:
    """O nome da live no banco. A pasta leve da triagem ("Retrospectiva\\_fontes\\Live") fala da live de shorts\\."""
    projeto = str(projeto).replace("\\", "/")
    if "/" not in projeto:
        return projeto
    return str((ler_json(_pasta(projeto) / "projeto.json") or {}).get("projeto_original") or projeto.split("/")[-1])


def chave_do_nome(texto) -> str:
    """ "Hytale", "hytale " e "HYTALE!" sao o mesmo jogo. Vale para qualquer alfabeto (so com as letras de A a Z, dois jogos
    com o nome em japones viravam um); nome so de emoji conta como ele e."""
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", str(texto or "")) if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", " ", sem_acento.casefold()).strip() or str(texto or "").strip()


def _trecho(a, b) -> tuple | None:
    """(inicio, fim) em segundos, ou None se nao der para entender."""
    try:
        a, b = ler_tempo(a), ler_tempo(b)
    except (TypeError, ValueError):
        return None
    return (round(a, 3), round(b, 3)) if b > a >= 0 else None


def _pico(virada, trecho: tuple) -> float | None:
    """O segundo em que a graca acontece ("virada" do corte), se ele cai dentro do trecho."""
    try:
        t = ler_tempo(virada)
    except (TypeError, ValueError):
        return None
    return round(t, 3) if trecho[0] <= t <= trecho[1] else None


def _numero(valor, padrao=None):
    try:
        return float(valor)
    except (TypeError, ValueError):
        return padrao


def _lista(valor) -> list:
    return [x for x in valor if isinstance(x, dict)] if isinstance(valor, list) else []


def _origem_da_data(projeto: dict, info: dict) -> str:
    """De onde compilacao.info_fonte tirou a data desta live (a ordem e a de la). "arquivo" e "transcrição" sao
    palpites: o video pode ter sido copiado ou baixado muito depois da live."""
    from videos_longos.compilacao import data_do_nome

    publicado = projeto.get("episodio_publicado")
    if not info["data"]:
        return ""
    if projeto.get("data"):
        return "anotada"
    if data_do_nome(info["video"].stem):
        return "nome do vídeo"
    if isinstance(publicado, dict) and publicado.get("horario"):
        return "publicação"
    return "arquivo" if info["video_existe"] else "transcrição"


def _jogo(projeto: dict, serie: str) -> str:
    """O jogo da live: o anotado no projeto, o do perfil da serie ou o proprio nome da serie."""
    if projeto.get("jogo"):
        return str(projeto["jogo"]).strip()
    if not serie:
        return ""
    from videos_longos import perfil_serie

    return str(perfil_serie.carregar(serie).get("jogo") or serie).strip()


def _da_analise(pasta: Path) -> list:
    """Os momentos do Claude ou dos sinais: momentos_v2.json, o das janelas (triagem) e o melhores.json antigo."""
    out = []
    for lista in ("momentos_v2", "momentos_janelas", "melhores"):
        dados = ler_json(pasta / "analise" / f"{lista}.json")
        if not isinstance(dados, dict):
            continue
        for k, m in enumerate(_lista(dados.get("momentos")), 1):
            trecho = _trecho(m.get("inicio"), m.get("fim"))
            if trecho is None:
                continue
            out.append({"lista": lista, "id_no_projeto": str(m.get("id") or f"{lista}_{k:02d}"),
                        "fonte": str(m.get("fonte") or dados.get("fonte") or "claude"), "inicio": trecho[0],
                        "pico": _numero(m.get("pico")), "fim": trecho[1], "nota": _numero(m.get("nota")),
                        "tipo": str(m.get("tipo") or ""), "clima": str(m.get("clima") or ""),
                        "titulo": str(m.get("titulo") or "").strip(), "por_que": str(m.get("por_que") or "").strip(),
                        "pessoas": m.get("pessoas") if isinstance(m.get("pessoas"), list) else []})  # fmt: skip
    return out


def _dos_cortes(pasta: Path) -> list:
    """Os cortes dos Shorts (menos os que voce excluiu, os que a nota reprovou e as sugestoes da serie que ainda esperam
    por ela). Criado por voce no editor = manual."""
    from shorts.cortes import clima_do, descartado, esperando, ler_cortes, nota_do
    from shorts.pessoas import ler_ligacoes

    out = []
    dados = ler_cortes(pasta, gravar_migracao=False) or {}
    for n, c in enumerate(dados.get("cortes") if isinstance(dados.get("cortes"), list) else [], 1):
        vale = isinstance(c, dict) and not descartado(c) and not esperando(c)
        trecho = _trecho(c.get("inicio"), c.get("fim")) if vale else None
        if trecho is None:
            continue
        manual = c.get("origem") == "editor"
        nota = NOTA_DO_DONO if manual and c.get("nota") is None else nota_do(c)
        out.append({"lista": "cortes", "id_no_projeto": f"corte_{n:02d}", "fonte": "manual" if manual else "short",
                    "inicio": trecho[0], "pico": _pico(c.get("virada"), trecho), "fim": trecho[1], "nota": nota, "tipo": "",
                    "clima": clima_do(c), "titulo": str(c.get("titulo") or "").strip(),
                    "por_que": str(c.get("motivo") or "").strip(),
                    "pessoas": sorted(set(ler_ligacoes(pasta, n, *trecho).values()))})  # fmt: skip
    return out


def _do_editor(edicao: dict, duracao: float) -> list:
    """Os marcadores de Short (⭐) que voce pos no editor do video longo."""
    from editor.arquivos import SHORT_ANTES, SHORT_DEPOIS

    out = []
    for k, m in enumerate(_lista(edicao.get("marcadores")), 1):
        t = _numero(m.get("tempo"))
        if m.get("tipo") != "short" or t is None:
            continue
        fim = min(duracao or t + SHORT_DEPOIS, t + SHORT_DEPOIS)
        out.append(_do_dono("editor", f"marcador_{k:02d}", max(0.0, t - SHORT_ANTES), t, fim, m.get("texto"), "",
                            "marcado no editor do vídeo longo"))  # fmt: skip
    return out


def _do_dono(lista: str, ident: str, inicio: float, pico: float, fim: float, titulo, tipo: str, por_que: str) -> dict:
    return {"lista": lista, "id_no_projeto": ident, "fonte": "manual", "inicio": round(inicio, 3),
            "pico": round(pico, 3), "fim": round(fim, 3), "nota": NOTA_DO_DONO, "tipo": tipo, "clima": "",
            "titulo": str(titulo or "").strip(), "por_que": por_que, "pessoas": []}  # fmt: skip


def _marcas_da_live(pasta: Path) -> list:
    """As marcas que o dono fez durante a live (analise\\marcas.json, gravado pelo leitor de marcas), como momentos."""
    try:
        from autoedit.marcador import janela
    except ImportError:  # sem o leitor de marcas nesta versao, tambem nao ha marcas.json
        return []
    marcas = _lista((ler_json(pasta / "analise" / "marcas.json") or {}).get("marcas"))
    marcas = sorted((m for m in marcas if _numero(m.get("t")) is not None), key=lambda m: float(m["t"]))
    from autoedit.momentos_v2 import TIPOS

    out = []
    for k, m in enumerate(marcas, 1):
        a, pico, b = janela(m)
        tipo = {"falha": "fail"}.get(str(m.get("tipo")), str(m.get("tipo") or ""))
        motivo = "o dono marcou durante a live" + (f": {m['tipo']}" if tipo and tipo != "marca" else "")
        out.append(_do_dono("marcas", f"marca_{k:02d}", a, pico, max(b, a + 1), m.get("texto"),
                            tipo if tipo in TIPOS else "", motivo))  # fmt: skip
    return out


def momentos_do_projeto(pasta: Path, duracao: float = 0.0) -> list:
    """Tudo o que ja foi escolhido desta live, lista por lista ("lista" = de qual JSON veio; a mesma cena pode vir de mais
    de uma): {"lista", "id_no_projeto", "fonte", "inicio", "pico" (ou None), "fim", "nota" (ou None), "tipo", "clima",
    "titulo", "por_que", "pessoas"}. A triagem do ano tambem usa (videos_longos/triagem.py)."""
    edicao = ler_json(pasta / "edicao.json")
    do_editor = _do_editor(edicao if isinstance(edicao, dict) else {}, duracao)
    return _da_analise(pasta) + _dos_cortes(pasta) + do_editor + _marcas_da_live(pasta)


def _com_sinais(momentos: list, pasta: Path, marcas: list) -> dict | None:
    """Completa cada momento com o que o detector de sons ouviu dentro dele (e o pico, se a lista nao diz) e se o dono
    marcou aquele ponto. Devolve quantos sons de cada tipo a live tem."""
    from autoedit import eventos

    ouvido = eventos.guardados(pasta)
    inicios = [m["inicio"] for m in marcas]  # todas as marcas tem o mesmo tamanho: os fins tambem ficam em ordem
    fins = [m["fim"] for m in marcas]
    for m in momentos:
        dentro = eventos.na_janela(ouvido, m["inicio"], m["fim"])
        m["eventos"] = dict(Counter(e["tipo"] for e in dentro if e["tipo"] != "silencio"))
        reacoes = [e for e in dentro if e["tipo"] in eventos.REACOES]
        if m["pico"] is None and reacoes:
            m["pico"] = max(reacoes, key=lambda e: e["forca"])["inicio"]
        m["marcador"] = bisect_right(inicios, m["fim"]) > bisect_left(fins, m["inicio"])
    return dict(Counter(e["tipo"] for e in ouvido["eventos"])) if ouvido else None


# --------------------------------------------------------------------------- em que videos cada trecho foi parar


def _uso(projeto: str, inicio: float, fim: float, tipo: str, video: str, titulo="", quando="", link="") -> dict:
    return {"projeto": projeto, "inicio": round(float(inicio), 3), "fim": round(float(fim), 3), "tipo": tipo,
            "video": video, "titulo": str(titulo or ""), "quando": str(quando or ""), "link": str(link or "")}  # fmt: skip


def _usos_da_live(pasta: Path, projeto: dict, cortes: list) -> list:
    """Os Shorts gerados desta live e os episodios dela (gerados ou publicados)."""
    from publicacao import rascunhos

    out = []
    por_n = {m["id_no_projeto"]: m for m in cortes}
    prontos = ler_json(pasta / "prontos" / "publicacao.json") or {}
    for s in _lista(prontos.get("shorts") if isinstance(prontos, dict) else None):
        corte = por_n.get(f"corte_{int(_numero(s.get('n'), 0)):02d}")
        if corte is None:
            continue
        textos = s.get("textos") if isinstance(s.get("textos"), dict) else {}
        youtube = textos.get("youtube") if isinstance(textos.get("youtube"), dict) else {}
        out.append(_uso(pasta.name, corte["inicio"], corte["fim"], "short", f"{pasta.name}/{s.get('arquivo')}",
                        youtube.get("titulo") or corte["titulo"], s.get("agendado_para"),
                        s.get("link_youtube")))  # fmt: skip
    episodios = rascunhos.episodios_da_live(pasta)
    publicados = rascunhos.publicados(projeto, episodios)
    for k, ep in enumerate(episodios, 1):
        no_ar = publicados.get(str(ep["id"])) or {}
        feito = ler_json(rascunhos.pasta_do_episodio(pasta, k, len(episodios)) / "episodio.json") or {}
        if not (no_ar or feito.get("arquivo")):
            continue
        nome = Path(str(feito.get("arquivo") or "")).stem
        out.append(_uso(pasta.name, ep["inicio"], ep["fim"], "episodio", f"{pasta.name}/episodio {k}",
                        ep.get("titulo") or nome, no_ar.get("horario") or feito.get("gerado_em"),
                        no_ar.get("link")))  # fmt: skip
    return out


def _usos_da_serie(pasta: Path, projeto: dict) -> tuple:
    """(usos, projetos das fontes) dos videos gerados por um projeto de melhores momentos (serie ou retrospectiva)."""
    pastas = {
        int(_numero(f.get("ep"), 0)): str(f["projeto"]) for f in _lista(projeto.get("fontes")) if f.get("projeto")
    }
    dono = {ep: _nome_da_live(nome) for ep, nome in pastas.items()}
    roteiro = ler_json(pasta / "roteiro.json") or {}
    por_id = {str(m.get("id")): m for m in _lista(roteiro.get("candidatos"))}
    modo = roteiro.get("modo") or projeto.get("modo")
    publicados = projeto.get("episodios_publicados") if isinstance(projeto.get("episodios_publicados"), dict) else {}
    final = ler_json(pasta / "melhores.json") or {}
    out = []
    for v in _lista(final.get("videos")):
        ident = str(v.get("id") or "")
        tipo = "top10" if ident == "top10" else "retrospectiva" if modo == "retrospectiva" else "serie"
        no_ar = publicados.get(ident) if isinstance(publicados.get(ident), dict) else {}
        for m in _lista(v.get("momentos")):
            trecho = por_id.get(str(m.get("id"))) or {}
            certo = _trecho(trecho.get("inicio"), trecho.get("fim"))
            fonte = dono.get(int(_numero(trecho.get("ep"), 0)))
            if certo and fonte:
                out.append(_uso(fonte, *certo, tipo, f"{pasta.name}/{ident}", v.get("titulo"),
                                no_ar.get("horario") or final.get("gerado_em"), no_ar.get("link")))  # fmt: skip
    return out, list(pastas.values())


def _usos_da_compilacao(pasta: Path, projeto: dict) -> tuple:
    """(usos, projetos das fontes) de uma retrospectiva do jeito antigo (compilacao.json), se o video ja foi feito."""
    dados = ler_json(pasta / "compilacao.json") or {}
    feito = ler_json(pasta / "episodio" / "episodio.json") or {}
    no_ar = projeto.get("episodio_publicado") if isinstance(projeto.get("episodio_publicado"), dict) else {}
    out = []
    for c in _lista(dados.get("clipes")) if feito.get("arquivo") or no_ar else []:
        certo = _trecho(c.get("inicio"), c.get("fim"))
        if certo and c.get("projeto"):
            out.append(_uso(str(c["projeto"]), *certo, "retrospectiva", f"{pasta.name}/completo", dados.get("titulo"),
                            no_ar.get("horario") or feito.get("gerado_em"), no_ar.get("link")))  # fmt: skip
    return out, list(dict.fromkeys(u["projeto"] for u in out))


# --------------------------------------------------------------------------- gravar


def _ler_projeto(pasta: Path) -> dict | None:
    """Tudo que os JSON desta pasta dizem: {"live" (None = nao e uma live), "momentos", "usos", "fontes"}."""
    from videos_longos import compilacao

    projeto = ler_json(pasta / "projeto.json")
    if not isinstance(projeto, dict):
        return None
    if projeto.get("tipo") in ("melhores_serie", compilacao.TIPO):
        ler = _usos_da_compilacao if projeto["tipo"] == compilacao.TIPO else _usos_da_serie
        usos, fontes = ler(pasta, projeto)
        return {"live": None, "momentos": [], "usos": usos, "fontes": fontes}
    info = compilacao.info_fonte(pasta)
    leve = str(projeto.get("projeto_original") or "")  # a pasta leve da triagem fala da live que esta em shorts\
    momentos = momentos_do_projeto(pasta, info["duracao"])
    ouvido = _com_sinais(momentos, pasta, [m for m in momentos if m["lista"] == "marcas"])
    analises = [pasta / "analise" / f"{n}.json" for n in ("momentos_v2", "momentos_janelas", "melhores", "analise")]
    feitas = [a.stat().st_mtime for a in analises if a.exists()]
    tamanho = assinatura(info["video"])["tamanho"] if projeto.get("video") else 0
    for a in analises[:3] if not tamanho else []:  # o video ja saiu do PC: a analise lembra o tamanho dele
        guardada = (ler_json(a) or {}).get("assinatura")
        tamanho = tamanho or int((guardada or {}).get("tamanho") or 0)
    live = {"projeto": leve or pasta.name, "pasta": _relativo(pasta), "video": str(projeto.get("video") or ""),
            "tamanho": tamanho, "duracao": info["duracao"], "jogo": _jogo(projeto, info["serie"]),
            "serie": info["serie"], "ep": info["ep"] if info["serie"] else None, "data": info["data"],
            "data_origem": _origem_da_data(projeto, info), "baixada": int(bool(projeto.get("fonte_baixada"))),
            "eventos": json.dumps(ouvido) if ouvido is not None else "",
            "analisada_em": datetime.fromtimestamp(max(feitas)).isoformat(timespec="seconds")
            if feitas else ""}  # fmt: skip
    return {"live": live, "leve": bool(leve), "momentos": momentos, "fontes": [],
            "usos": [] if leve else _usos_da_live(pasta, projeto, [m for m in momentos if m["lista"] == "cortes"])}  # fmt: skip


def _live_no_banco(con, live: dict):
    """A linha desta live. Pasta com nome novo, mas o mesmo video de um projeto que nao existe mais: e a mesma live."""
    achada = con.execute("SELECT * FROM lives WHERE projeto = ?", (live["projeto"],)).fetchone()
    if achada or not live["tamanho"]:
        return achada
    nome = Path(live["video"]).name.lower()
    for outra in con.execute("SELECT * FROM lives WHERE tamanho = ?", (live["tamanho"],)).fetchall():
        if Path(outra["video"] or "").name.lower() == nome and not _pasta(outra["pasta"]).exists():
            return outra
    return None


def _gravar_live(con, live: dict, leve: bool) -> int:
    antes = _live_no_banco(con, live)
    if antes:
        completo = _pasta(antes["pasta"])
        # a pasta leve da triagem sabe menos que o projeto de verdade: so preenche o que falta
        manda_o_antigo = leve and PASTA_LEVES not in completo.parts and (completo / "projeto.json").exists()
        if manda_o_antigo:
            live = {c: antes[c] or v for c, v in live.items()}
        else:  # o JSON manda; o que ele nao sabe mais (o video saiu do PC) fica como estava
            live |= {c: live[c] or antes[c] for c in ("video", "tamanho", "duracao", "jogo")}
            if ORIGENS_DA_DATA.index(antes["data_origem"]) < ORIGENS_DA_DATA.index(live["data_origem"]):
                live |= {"data": antes["data"], "data_origem": antes["data_origem"]}
    campos = list(live)
    if antes:
        con.execute(f"UPDATE lives SET {', '.join(f'{c} = ?' for c in campos)} WHERE id = ?",
                    [*live.values(), antes["id"]])  # fmt: skip
        return antes["id"]
    return con.execute(f"INSERT INTO lives ({', '.join(campos)}) VALUES ({', '.join('?' * len(campos))})",
                       list(live.values())).lastrowid  # fmt: skip


def _gravar_uso(con, uso: dict, origem: str) -> bool:
    """Um uso (o mesmo trecho no mesmo video e uma linha so). False = a live nao esta no banco."""
    from publicacao.relacionado import codigo_do_video

    live = con.execute("SELECT id FROM lives WHERE projeto = ?", (uso["projeto"],)).fetchone()
    if live is None:
        return False
    con.execute(
        """INSERT INTO usos (live, origem, inicio, fim, tipo, video, titulo, quando, link, codigo)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT (live, tipo, video, inicio) DO UPDATE SET fim = excluded.fim,
             titulo = COALESCE(NULLIF(excluded.titulo, ''), titulo),
             quando = COALESCE(NULLIF(excluded.quando, ''), quando),
             codigo = CASE WHEN excluded.link <> '' THEN excluded.codigo ELSE codigo END,
             link = COALESCE(NULLIF(excluded.link, ''), link),
             origem = CASE WHEN excluded.origem = '' THEN '' ELSE origem END""",
        (live["id"], origem, uso["inicio"], uso["fim"], uso["tipo"], uso["video"], uso["titulo"], uso["quando"],
         uso["link"], codigo_do_video(uso["link"])),
    )  # fmt: skip
    return True


def _guardar(pasta: Path) -> bool:
    lido = _ler_projeto(pasta)  # le tudo ANTES de abrir o banco: ele fica preso so o tempo de gravar
    if lido is None:
        return False
    if lido["fontes"]:  # os usos apontam para as lives: as que ainda nao estao no banco entram antes
        with _aberto() as con:
            tem = {x["projeto"] for x in con.execute("SELECT projeto FROM lives")}
        for nome in dict.fromkeys(lido["fontes"]):
            if _nome_da_live(nome) not in tem:
                _guardar(_pasta(nome))
    origem = _relativo(pasta)
    with _aberto(gravar=True) as con:
        if lido["live"]:
            k = _gravar_live(con, lido["live"], lido["leve"])
            con.execute("DELETE FROM momentos WHERE live = ? AND origem = ?", (k, origem))
            con.executemany(
                """INSERT OR REPLACE INTO momentos (live, origem, lista, id_no_projeto, fonte, inicio, pico, fim, nota,
                   tipo, clima, titulo, por_que, pessoas, marcador, eventos)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [(k, origem, m["lista"], m["id_no_projeto"], m["fonte"], m["inicio"], m["pico"], m["fim"], m["nota"],
                  m["tipo"], m["clima"], m["titulo"], m["por_que"], json.dumps(m["pessoas"], ensure_ascii=False),
                  int(m["marcador"]), json.dumps(m["eventos"])) for m in lido["momentos"]],
            )  # fmt: skip
        con.execute("DELETE FROM usos WHERE origem = ?", (origem,))
        for uso in lido["usos"]:
            _gravar_uso(con, uso, origem)
    return True


def guardar_projeto(pasta: Path) -> bool:
    """Le os JSON do projeto (live, serie, retrospectiva ou a pasta leve da triagem) e atualiza tudo dele no banco.
    Pode chamar quantas vezes quiser: nunca duplica. Nunca da erro: False = nao gravou (o motivo vai para o log)."""
    pasta = Path(pasta)
    return _tentar(f"guardar {pasta.name}", lambda: _guardar(pasta), False)


def registrar_uso(projeto, inicio: float, fim: float, tipo: str, video: str, titulo: str = "", link: str = "",
                  quando: str = "") -> bool:  # fmt: skip
    """Anota que o trecho da live foi para um video. So precisa disso quem NAO grava o uso num JSON que o
    guardar_projeto ja le (Shorts, episodio, serie, retrospectiva ele acha sozinho). projeto = a pasta da live ou o
    nome dela; tipo = um dos TIPOS_DE_USO; video = o que identifica o video ("<projeto>/<arquivo>"). Chamar de novo
    com o link atualiza a mesma linha."""
    if tipo not in TIPOS_DE_USO:
        raise ValueError(f"tipo de uso desconhecido: {tipo}")
    pasta = Path(projeto) if Path(projeto).is_absolute() else _pasta(str(projeto))
    uso = _uso(_nome_da_live(_relativo(pasta)), inicio, fim, tipo, video, titulo, quando, link)

    def gravar() -> bool:
        with _aberto(gravar=True) as con:
            if _gravar_uso(con, uso, ""):
                return True
        if not _guardar(pasta):  # a live ainda nao estava no banco
            return False
        with _aberto(gravar=True) as con:
            return _gravar_uso(con, uso, "")

    return _tentar(f"registrar uso de {pasta.name}", gravar, False)


# --------------------------------------------------------------------------- refazer


def _projetos_no_disco() -> list:
    """Todas as pastas com projeto.json: as de shorts\\ e as leves que a triagem do ano criou."""
    raiz = comum.PASTA_SHORTS
    achadas = [*raiz.glob("*/projeto.json"), *raiz.glob(f"*/{PASTA_LEVES}/*/projeto.json")]
    return sorted({a.parent for a in achadas}, key=lambda p: (PASTA_LEVES in p.parts, str(p).lower()))


def refazer(avisar=print) -> dict:
    """Le todos os projetos do PC de novo. O que nao da para refazer fica: numeros dos videos publicados, usos
    registrados a mao e as lives que ja sairam do PC. Devolve o resumo()."""
    pastas = _projetos_no_disco()
    falhas = seguidas = 0
    for k, p in enumerate(pastas, 1):
        avisar(f"[{k}/{len(pastas)}] {p.name}")
        deu_erro = _tentar(f"guardar {p.name}", lambda p=p: _guardar(p), None) is None
        falhas, seguidas = falhas + deu_erro, seguidas + 1 if deu_erro else 0
        if seguidas >= DESISTIR:  # o banco esta travado: esperar 10 s por projeto pararia o Studio por uma hora
            break
    if falhas:
        avisar(f"[AVISO] {falhas} projeto(s) não entraram no banco (o motivo está no studio.log).")

    def anotar():
        with _aberto(gravar=True) as con:
            con.execute("INSERT OR REPLACE INTO meta VALUES ('refeito_em', ?)",
                        (datetime.now().isoformat(timespec="seconds"),))  # fmt: skip

    if seguidas < DESISTIR:  # senao, a proxima consulta tenta de novo
        _tentar("anotar que foi refeito", anotar, None)
    return _tentar("resumo", _resumir, _vazio("Não consegui abrir o banco de momentos."))


def _completar():
    """Banco novo (primeira vez, apagado ou estragado): le os projetos que ja existem antes de responder."""
    with _aberto() as con:
        feito = con.execute("SELECT 1 FROM meta WHERE chave = 'refeito_em'").fetchone()
    if not feito:
        refazer(avisar=lambda _texto: None)


# --------------------------------------------------------------------------- consultar


def _sobra(a: float, b: float, x: float, y: float) -> bool:
    """Os trechos [a, b] e [x, y] sao o mesmo momento?"""
    return min(b, y) - max(a, x) >= MESMO * min(b - a, y - x)


def _sem_repetir(momentos: list) -> list:
    """Os momentos de UMA live sem a mesma cena duas vezes: fica o da lista mais completa, com o que os outros sabiam a
    mais ("fontes" diz quem concordou). Em ordem de tempo. Busca binaria: nada de todos contra todos."""
    maior = max((m["fim"] - m["inicio"] for m in momentos), default=0.0)
    ficam, inicios = [], []
    for m in sorted(momentos, key=lambda m: (m["fonte"] == "sinais", LISTAS.index(m["lista"]), -(m["nota"] or 0))):
        de, ate = bisect_left(inicios, m["inicio"] - maior), bisect_right(inicios, m["fim"])
        igual = next((x for x in ficam[de:ate] if _sobra(m["inicio"], m["fim"], x["inicio"], x["fim"])), None)
        if igual is None:
            k = bisect_right(inicios, m["inicio"])
            inicios.insert(k, m["inicio"])
            ficam.insert(k, {**m, "fontes": [m["fonte"]]})
            continue
        if m["fonte"] not in igual["fontes"]:
            igual["fontes"].append(m["fonte"])
        for campo in ("pico", "tipo", "clima", "titulo", "por_que", "pessoas"):
            igual[campo] = igual[campo] or m[campo]
        igual["marcador"] = igual["marcador"] or m["marcador"]
    return ficam


def _com_usos(momentos: list, usos: list):
    """Em cada momento, os videos em que ele ja saiu."""
    longos = [u for u in usos if u["tipo"] == "episodio"]  # poucos e enormes: um a um
    curtos = sorted((u for u in usos if u["tipo"] != "episodio"), key=lambda u: u["inicio"])
    inicios = [u["inicio"] for u in curtos]
    maior = max((u["fim"] - u["inicio"] for u in curtos), default=0.0)
    for m in momentos:
        perto = curtos[bisect_left(inicios, m["inicio"] - maior) : bisect_right(inicios, m["fim"])]
        m["usos"] = [{c: u[c] for c in ("tipo", "video", "titulo", "quando", "link")} for u in perto + longos
                     if _sobra(m["inicio"], m["fim"], u["inicio"], u["fim"])]  # fmt: skip


def _tudo(serve=lambda live: True) -> tuple:
    """(lives, {id da live: momentos sem repetir}) das lives que servem."""
    with _aberto() as con:
        lives = [dict(x) for x in con.execute("SELECT * FROM lives ORDER BY data = '', data, projeto")]
        lives = [x for x in lives if serve(x)]
        momentos, usos = {x["id"]: [] for x in lives}, {x["id"]: [] for x in lives}
        for m in con.execute("SELECT * FROM momentos"):
            if m["live"] in momentos:
                momentos[m["live"]].append(
                    {**dict(m), "marcador": bool(m["marcador"]), "pessoas": json.loads(m["pessoas"] or "[]"),
                     "eventos": json.loads(m["eventos"] or "{}")}
                )  # fmt: skip
        for u in con.execute("SELECT * FROM usos"):
            if u["live"] in usos:
                usos[u["live"]].append(dict(u))
    for k in momentos:
        momentos[k] = _sem_repetir(momentos[k])
        _com_usos(momentos[k], usos[k])
    return lives, momentos


CAMPOS_DA_LIVE = ("projeto", "duracao", "jogo", "serie", "ep", "data", "data_origem", "baixada")
CAMPOS_DO_MOMENTO = ("fonte", "fontes", "inicio", "pico", "fim", "nota", "tipo", "clima", "titulo", "por_que",
                     "pessoas", "marcador", "eventos", "usos")  # fmt: skip


def consultar(ano=None, jogo=None, serie=None, nota_min=None, tipos=None, limite=None, so_com_video=False) -> list:
    """Os momentos guardados, os melhores primeiro. Os filtros somam (jogo e serie sem diferenca de maiuscula nem
    acento; tipos = os de momentos_v2.TIPOS; so_com_video = so lives cujo video ainda esta no PC). A mesma cena achada
    por duas listas aparece uma vez so. Os escolhidos so pelos sinais (sem o Claude) vem no fim: a nota deles compara a
    live com ela mesma, nao uma live com a outra.
    Cada item: {"projeto", "pasta": Path, "video": Path, "duracao", "jogo", "serie", "ep", "data", "data_origem",
    "baixada", "id", "fonte", "fontes", "inicio", "pico", "fim", "nota", "tipo", "clima", "titulo", "por_que",
    "pessoas", "marcador", "eventos", "usos": [{"tipo", "video", "titulo", "quando", "link"}]}."""
    tipos = {tipos} if isinstance(tipos, str) else set(tipos) if tipos else None

    def serve(live) -> bool:
        return ((not ano or str(live["data"] or "")[:4] == str(ano))
                and (not jogo or chave_do_nome(live["jogo"]) == chave_do_nome(jogo))
                and (not serie or chave_do_nome(live["serie"]) == chave_do_nome(serie))
                and (not so_com_video or bool(live["video"]) and Path(live["video"]).exists()))  # fmt: skip

    def achar() -> list:
        _completar()
        lives, momentos = _tudo(serve)
        out = []
        for x in lives:
            da_live = {**{c: x[c] for c in CAMPOS_DA_LIVE}, "baixada": bool(x["baixada"]),
                       "pasta": _pasta(x["pasta"]), "video": Path(x["video"] or "")}  # fmt: skip
            out += [
                {**da_live, "id": m["id_no_projeto"], **{c: m[c] for c in CAMPOS_DO_MOMENTO}}
                for m in momentos[x["id"]]
                if (nota_min is None or (m["nota"] or 0) >= nota_min) and (tipos is None or m["tipo"] in tipos)
            ]
        out.sort(key=lambda m: (m["fonte"] == "sinais", -(m["nota"] or 0)))  # empate: na ordem do ano
        return out[:limite] if limite else out

    return _tentar("consultar", achar, [])


def publicados(projetos: list) -> dict:
    """{projeto da live: [{"inicio", "fim", "tipo", "video", "titulo"}]}: o que ja saiu destas lives (tem link: agendado ou no ar)."""

    def achar() -> dict:
        _completar()
        out = {}
        with _aberto() as con:
            for p in dict.fromkeys(projetos):
                linhas = con.execute("SELECT u.* FROM usos u JOIN lives l ON l.id = u.live WHERE l.projeto = ? AND u.link <> ''", (p,))
                out[p] = [{c: x[c] for c in ("inicio", "fim", "tipo", "video", "titulo")} for x in linhas]
        return out

    return _tentar("ver o que já foi publicado", achar, {})


def por_jogo() -> dict:
    """{chave do jogo: {"jogo", "lives", "horas", "videos"}}: o que o canal ja fez de cada um (tela "Que jogo gravar")."""

    def contar():
        _completar()
        saidos = {}
        with _aberto() as con:
            for live, video in con.execute("SELECT DISTINCT live, tipo || '|' || video FROM usos"):
                saidos.setdefault(live, set()).add(video)
            linhas = con.execute("SELECT id, jogo, duracao FROM lives WHERE jogo IS NOT NULL AND jogo != ''").fetchall()
        out = {}
        for live, jogo, duracao in linhas:
            x = out.setdefault(chave_do_nome(jogo), {"jogo": jogo, "lives": 0, "horas": 0.0, "videos": set()})
            x["lives"] += 1
            x["horas"] += (duracao or 0) / 3600
            x["videos"] |= saidos.get(live, set())  # um video feito de 3 lives conta uma vez
        return {k: {**x, "horas": round(x["horas"], 1), "videos": len(x["videos"])} for k, x in out.items()}

    return _tentar("contar por jogo", contar, {})


def _vazio(aviso: str = "") -> dict:
    return {"lives": 0, "horas": 0.0, "momentos": 0, "sem_momentos": 0, "sem_data": 0, "sem_video": 0,
            "por_jogo": [], "por_mes": [], "aviso": aviso}  # fmt: skip


def _resumir() -> dict:
    lives, momentos = _tudo()
    jogos, meses, nomes = {}, {}, {}
    for x in lives:
        chave = chave_do_nome(x["jogo"])
        nomes.setdefault(chave, Counter())[x["jogo"] or ""] += 1
        for grupo, qual in ((jogos, chave), (meses, str(x["data"] or "")[:7])):
            soma = grupo.setdefault(qual, {"lives": 0, "horas": 0.0, "momentos": 0})
            soma["lives"] += 1
            soma["horas"] += (x["duracao"] or 0) / 3600
            soma["momentos"] += len(momentos[x["id"]])
    for grupo in (jogos, meses):
        for soma in grupo.values():
            soma["horas"] = round(soma["horas"], 1)
    por_jogo = [{"jogo": nomes[c].most_common(1)[0][0], **soma} for c, soma in jogos.items()]
    return {
        **_vazio(), "lives": len(lives), "horas": round(sum(x["duracao"] or 0 for x in lives) / 3600, 1),
        "momentos": sum(len(m) for m in momentos.values()), "sem_momentos": sum(not m for m in momentos.values()),
        "sem_data": meses.get("", {}).get("lives", 0),
        "sem_video": sum(not (x["video"] and Path(x["video"]).exists()) for x in lives),
        "por_jogo": sorted(por_jogo, key=lambda j: (-j["momentos"], -j["horas"], j["jogo"])),
        "por_mes": [{"mes": c, **meses[c]} for c in sorted(meses) if c],
    }  # fmt: skip


def resumo() -> dict:
    """Para a tela: {"lives", "horas", "momentos", "sem_momentos" (lives ainda sem nenhum), "sem_data", "sem_video" (lives
    que ja sairam do PC), "por_jogo": [{"jogo" ("" = nao anotado), "lives", "horas", "momentos"}], "por_mes": [{"mes":
    "2026-03", ...}], "aviso" ("" = tudo certo)}. Na primeira vez le todos os projetos: chamar em segundo plano."""

    def fazer() -> dict:
        _completar()
        return _resumir()

    return _tentar("resumo", fazer, _vazio("Não consegui abrir o banco de momentos (o motivo está no studio.log)."))


def main():
    opcao = sys.argv[1] if len(sys.argv) > 1 else ""
    if opcao not in ("--refazer", "--resumo"):
        print("Uso: python -m autoedit.banco_momentos --refazer | --resumo")
        sys.exit(1)
    r = refazer() if opcao == "--refazer" else resumo()
    print("\n" + "=" * 60)
    print(f" {r['lives']} live(s) · {r['horas']:.0f} h · {r['momentos']} momento(s)")
    for j in r["por_jogo"]:
        print(f"   {j['jogo'] or 'Sem jogo anotado'}: {j['lives']} live(s), {j['momentos']} momento(s)")
    for m in r["por_mes"]:
        print(f"   {m['mes']}: {m['lives']} live(s), {m['momentos']} momento(s)")
    for chave, texto in (("sem_data", "sem data"), ("sem_momentos", "ainda sem momentos"),
                         ("sem_video", "com o vídeo fora do PC")):  # fmt: skip
        if r[chave]:
            print(f"   {r[chave]} live(s) {texto}")
    if r["aviso"]:
        print(f" [AVISO] {r['aviso']}")
    print(f" Arquivo: {arquivo()}")
    print("=" * 60)


if __name__ == "__main__":
    rodar(main)
