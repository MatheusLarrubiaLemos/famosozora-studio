# PACOTE INICIAL DE SONS (Plano Qualidade): efeitos sonoros curtos que o proprio Studio cria com o ffmpeg, por conta
# matematica, sem usar arquivo de ninguem (por isso nao precisam de credito). Nenhum entra num video sozinho: o dono ouve
# cada um em Configuracoes > Musicas e efeitos sonoros e aprova ou recusa.
#   - para ouvir: <DADOS_APP>\sons_para_ouvir\<id>.wav       - aprovado: vai para efeitos\<categoria>\
#   - efeitos\origem_dos_sons.json guarda de onde veio e qual a licenca de cada arquivo da pasta, inclusive dos que o
#     dono colocar (Biblioteca de audio do YouTube, Freesound CC0...), e quais sons do pacote ele recusou.
import subprocess
import time
import wave

from nucleo import comum
from nucleo.video import SEM_JANELA, achar_programa

VERSAO = 1  # mudou a receita de algum som = refaz os que estao para ouvir
TAXA = 48000
NO_CELULAR = -14.0  # dB: o quanto, no minimo, sobra do som num alto-falante que so toca acima de 300 Hz
PICO = 0.89  # -1 dBFS: todos saem com o mesmo pico, e o volume de cada efeito fica no catalogo (som_db)
ARQ_ORIGEM = "origem_dos_sons.json"
DO_STUDIO = "Criado pelo próprio Studio com o ffmpeg (conta matemática, sem arquivo de ninguém)"
LIVRE = "Livre: não precisa de crédito"
# de onde o dono pode dizer que veio um som dele: (texto, licenca, pode ir para o GitHub?)
ORIGENS = {
    "youtube": ("Biblioteca de áudio do YouTube (sem atribuição)", "Livre: não precisa de crédito"),
    "freesound": ("Freesound (CC0)", "CC0: não precisa de crédito"),
    "sonniss": ("Pacote da Sonniss", "Pode usar no vídeo, sem crédito; não pode ir para o GitHub"),
    "dono": ("Gravado ou feito por mim", "É do canal"),
    "outro": ("Outro lugar", ""),
}


def _nota(inicio: float, hz: float, forca: float, cai: float) -> str:
    t = f"(t-{inicio:g})"
    return (f"if(gte(t,{inicio:g}),{forca:g}*(sin(2*PI*{hz:g}*{t})+0.3*sin(4*PI*{hz:g}*{t}))*exp(-{cai:g}*{t})"
            f"*min(1,{t}*250),0)")  # fmt: skip


def _para(hz: float) -> str:
    """Uma nota (com a oitava de cima) que vai parando, como um disco freando."""
    fase = f"2*PI*({hz:g}/3.5)*(1-exp(-3.5*t))"
    return f"(sin({fase})+0.5*sin(2*{fase}))"


# categoria = pasta em efeitos\ e o campo "som" do catalogo (padrao/efeitos_video.json). O alto-falante do celular quase nao
# toca abaixo de 300 Hz: os sons graves levam tambem notas mais altas, senao o Short sairia sem o som (NO_CELULAR).
SONS = [
    {"id": "impacto_grave", "categoria": "impacto", "nome": "Impacto grave", "dura": 1.0,
     "quando": "Raiva ou susto: um baque fundo, junto com o zoom no rosto.",
     "conta": "0.9*tanh(3*sin(2*PI*(45*t+(110/9)*(1-exp(-9*t))))*exp(-4*t))+0.35*(2*random(0)-1)*exp(-45*t)"
              "+0.3*sin(2*PI*(180*t+(260/12)*(1-exp(-12*t))))*exp(-9*t)"},
    {"id": "impacto_seco", "categoria": "impacto", "nome": "Pancada seca", "dura": 0.45,
     "quando": "Raiva ou susto: mais curto e com estalo, para fala rápida.",
     "conta": "0.8*sin(2*PI*(60*t+(90/14)*(1-exp(-14*t))))*exp(-9*t)+0.4*(2*random(0)-1)*exp(-40*t)"
              "+0.45*sin(2*PI*(300*t+(400/20)*(1-exp(-20*t))))*exp(-16*t)"},
    {"id": "ding", "categoria": "ding", "nome": "Ding", "dura": 0.7,
     "quando": "Ironia: depois de uma frase irônica, com a imagem parada.",
     "conta": "0.4*(sin(2*PI*1760*t)+0.5*sin(2*PI*2640*t))*exp(-6*t)"},
    {"id": "blip", "categoria": "blip", "nome": "Blip de dúvida", "dura": 0.3,
     "quando": "Confusão: duas notinhas subindo, como quem pergunta “hã?”.",
     "conta": f"{_nota(0, 620, 0.5, 14)}+{_nota(0.11, 880, 0.5, 16)}"},
    {"id": "deslize", "categoria": "transicao", "nome": "Deslize", "dura": 0.35,
     "quando": "Passagem: começa um pouco antes do corte, quando o vídeo pula de lugar.",
     "ruido": "highpass=f=400,lowpass=f=5000,afade=t=in:d=0.22:curve=exp,afade=t=out:st=0.22:d=0.13"},
    {"id": "deslize_grave", "categoria": "transicao", "nome": "Deslize grave", "dura": 0.5,
     "quando": "Passagem mais lenta e discreta, para trocar de assunto.",
     "ruido": "highpass=f=120,lowpass=f=1400,afade=t=in:d=0.32:curve=exp,afade=t=out:st=0.32:d=0.18"},
    {"id": "crescendo", "categoria": "suspense", "nome": "Crescendo", "dura": 1.5,
     "quando": "Suspense: sobe até a hora em que a coisa acontece.",
     "conta": "0.5*sin(2*PI*(200*t+300*t*t))", "filtro": "afade=t=in:d=1.45:curve=qua,afade=t=out:st=1.45:d=0.05"},
    {"id": "tensao", "categoria": "suspense", "nome": "Tensão grave", "dura": 3.0,
     "quando": "Suspense longo: um zumbido baixo que vai chegando.",
     "conta": "0.4*(sin(2*PI*55*t)+sin(2*PI*58*t)+0.6*sin(2*PI*110.5*t)+0.5*sin(2*PI*220.8*t)+0.45*sin(2*PI*330*t)"
              "+0.4*sin(2*PI*441.5*t))",
     "filtro": "afade=t=in:d=2.7:curve=qua,afade=t=out:st=2.75:d=0.25"},
    {"id": "tom_caindo", "categoria": "falha", "nome": "Tom caindo", "dura": 1.0,
     "quando": "Falha ou morte: o som de “perdeu”, com a imagem congelada.",
     "conta": "0.4*(sin(2*PI*(330*t-90*t*t))+0.6*sin(4*PI*(330*t-90*t*t))+0.3*sin(6*PI*(330*t-90*t*t)))"
              "*(1+0.3*sin(2*PI*7*t))",
     "filtro": "afade=t=out:st=0.7:d=0.3"},
    {"id": "freada", "categoria": "falha", "nome": "Freada", "dura": 0.9,
     "quando": "Falha ou morte: a música parando de repente, como um disco freando.",
     "conta": f"0.3*({_para(392)}+{_para(494)}+{_para(587)})*(1-t/0.9)"},
    {"id": "conseguiu", "categoria": "vitoria", "nome": "Conseguiu", "dura": 1.3,
     "quando": "Vitória: quatro notas subindo, na hora em que dá certo.",
     "conta": "+".join(_nota(k * 0.09, hz, 0.35, 3 if k == 3 else 7) for k, hz in enumerate((523.25, 659.25, 784, 1046.5)))},
]  # fmt: skip
POR_ID = {s["id"]: s for s in SONS}


def pasta_para_ouvir():
    return comum.DADOS_APP / "sons_para_ouvir"


def _origem() -> dict:
    dados = comum.ler_json(comum.PASTA_EFEITOS / ARQ_ORIGEM, {}) or {}
    return {"versao": 1, "sons": dict(dados.get("sons") or {}), "recusados": list(dados.get("recusados") or [])}


def _guardar(dados: dict):
    comum.PASTA_EFEITOS.mkdir(parents=True, exist_ok=True)
    comum.gravar_json(comum.PASTA_EFEITOS / ARQ_ORIGEM, dados)


# --------------------------------------------------------------------------- criar os sons


def _amostras(som: dict):
    """O som em numeros de -1 a 1, com 3 ms de entrada e 10 ms de saida (sem isso o corte seco faz um estalo)."""
    import numpy as np

    if som.get("ruido"):
        fonte = f"anoisesrc=c=pink:r={TAXA}:a=0.8:d={som['dura']:g}:seed=7,{som['ruido']}"
    else:
        fonte = f"aevalsrc=exprs='{som['conta']}':s={TAXA}:d={som['dura']:g}"
        fonte += f",{som['filtro']}" if som.get("filtro") else ""
    r = subprocess.run(
        [achar_programa("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", fonte, "-ac", "1", "-f", "f32le", "-"],
        capture_output=True,
        creationflags=SEM_JANELA,
    )
    x = np.frombuffer(r.stdout, dtype="<f4").astype("float64")
    if r.returncode or not len(x):
        raise RuntimeError(f"Não consegui criar o som {som['nome']}: {r.stderr.decode('utf-8', 'replace')[-300:]}")
    entra, sai = int(0.003 * TAXA), int(0.010 * TAXA)
    x[:entra] *= np.linspace(0, 1, entra)
    x[-sai:] *= np.linspace(1, 0, sai)
    return x * (PICO / max(1e-9, float(np.abs(x).max())))


def criar(avisar=None) -> list:
    """Cria os sons do pacote que ainda faltam para ouvir (menos de um segundo no total)."""
    pasta, feitos = pasta_para_ouvir(), []
    pasta.mkdir(parents=True, exist_ok=True)
    marca = pasta / "versao.json"
    refazer = (comum.ler_json(marca, {}) or {}).get("versao") != VERSAO
    for som in SONS:
        arq = pasta / f"{som['id']}.wav"
        if arq.exists() and not refazer:
            continue
        x = _amostras(som)
        novo = arq.with_suffix(".gravando")
        with wave.open(str(novo), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(TAXA)
            w.writeframes((x * 32767).round().astype("<i2").tobytes())
        novo.replace(arq)
        feitos.append(arq)
        if avisar:
            avisar(f"   {som['nome']}: pronto para ouvir")
    if refazer:
        comum.gravar_json(marca, {"versao": VERSAO})
    return feitos


# --------------------------------------------------------------------------- aprovar, recusar e anotar a origem


def _na_pasta(som: dict) -> str:
    return f"{som['categoria']}/studio_{som['id']}.wav"


def lista() -> dict:
    """{"pacote": [os sons do pacote, com "situacao": "ouvir" | "aprovado" | "recusado"], "pasta": [os arquivos que
    ja estao em efeitos\\, com a origem e a licenca], "faltam": quantos ainda nao foram ouvidos}."""
    from shorts import biblioteca

    dados, pacote = _origem(), []
    na_pasta = {rel.lower(): (rel, arq) for x in biblioteca.listar("efeito").values() for rel, arq in x.items()}
    for som in SONS:
        rel = _na_pasta(som)
        situacao = "aprovado" if rel in na_pasta else "recusado" if som["id"] in dados["recusados"] else "ouvir"
        arq = na_pasta[rel][1] if situacao == "aprovado" else pasta_para_ouvir() / f"{som['id']}.wav"
        pacote.append({**{k: som[k] for k in ("id", "categoria", "nome", "quando", "dura")}, "situacao": situacao,
                       "arquivo": str(arq)})  # fmt: skip
    do_studio, pasta = {_na_pasta(s) for s in SONS}, []
    for chave, (rel, arq) in sorted(na_pasta.items()):
        if chave not in do_studio:
            o = dados["sons"].get(rel) or {}
            pasta.append({"rel": rel, "arquivo": str(arq), "origem": o.get("origem", ""),
                          "licenca": o.get("licenca", ""), "tipo": o.get("tipo", "")})  # fmt: skip
    return {"pacote": pacote, "pasta": pasta, "faltam": sum(1 for s in pacote if s["situacao"] == "ouvir"),
            "origens": {k: v[0] for k, v in ORIGENS.items()}}  # fmt: skip


def aprovar(id_som: str) -> dict:
    """O som passa a valer nos videos: copia para efeitos\\<categoria>\\ e anota a origem."""
    som = POR_ID.get(id_som)
    if not som:
        raise RuntimeError("Esse som não existe.")
    criar()
    destino = comum.PASTA_EFEITOS / _na_pasta(som)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes((pasta_para_ouvir() / f"{som['id']}.wav").read_bytes())
    dados = _origem()
    dados["recusados"] = [r for r in dados["recusados"] if r != som["id"]]
    dados["sons"][_na_pasta(som)] = {"nome": som["nome"], "tipo": "studio", "origem": DO_STUDIO, "licenca": LIVRE,
                                     "quando": time.strftime("%Y-%m-%d")}  # fmt: skip
    _guardar(dados)
    return som


def recusar(id_som: str) -> dict:
    """O dono nao quer este som: sai de efeitos\\ (se tinha sido aprovado, vai para a Lixeira) e nao volta sozinho."""
    from nucleo.limpeza import mandar_para_lixeira

    som = POR_ID.get(id_som)
    if not som:
        raise RuntimeError("Esse som não existe.")
    arq = comum.PASTA_EFEITOS / _na_pasta(som)
    if arq.exists():
        mandar_para_lixeira([arq])
    dados = _origem()
    dados["sons"].pop(_na_pasta(som), None)
    dados["recusados"] = sorted({*dados["recusados"], som["id"]})
    _guardar(dados)
    return som


def anotar_origem(rel: str, tipo: str, onde: str = "") -> dict:
    """De onde veio um som que o dono colocou na pasta (para saber, daqui a um ano, se ele pode mesmo ser usado)."""
    from shorts import biblioteca

    if tipo not in ORIGENS:
        raise RuntimeError("Escolha de onde veio o som.")
    if biblioteca.caminho("efeito", rel) is None:
        raise RuntimeError("Não achei esse som na pasta de efeitos.")
    texto, licenca = ORIGENS[tipo]
    onde = " ".join(str(onde or "").split())[:300]
    if tipo == "outro" and not onde:
        raise RuntimeError("Escreva de onde veio e se pode usar sem crédito.")
    dados = _origem()
    dados["sons"][rel] = {"tipo": tipo, "origem": f"{texto}: {onde}" if onde else texto, "licenca": licenca,
                          "quando": time.strftime("%Y-%m-%d")}  # fmt: skip
    _guardar(dados)
    return dados["sons"][rel]
