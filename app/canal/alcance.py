# ALCANCE: quantas vezes a thumb apareceu e quantos clicaram (impressoes e CTR). So existe na "Reporting API": o Studio
# pede UMA vez ao YouTube para montar esse relatorio todo dia ("trabalho") e depois baixa os arquivos .csv. Por isso ele e
# criado logo no primeiro uso: o relatorio nao anda para tras. Fica em <pasta de trabalho>\canal\alcance.json.
import csv
import io
from datetime import date, timedelta

from canal import api
from nucleo.comum import gravar_json, ler_json

ARQUIVO = "alcance.json"
RELATORIO = "channel_reach_basic_a1"
APARECEU, CTR = "video_thumbnail_impressions", "video_thumbnail_impressions_ctr"


def ler() -> dict:
    """{"trabalho": id, "lidos": {dia: quando o arquivo foi criado}, "dias": {codigo: {dia: [apareceu, ctr]}}}."""
    d = ler_json(api.pasta_dados() / ARQUIVO, None)
    d = d if isinstance(d, dict) else {}
    return {
        "versao": 1,
        "trabalho": str(d.get("trabalho") or ""),
        "lidos": dict(d.get("lidos") or {}),
        "dias": dict(d.get("dias") or {}),
    }


def _trabalho() -> str:
    """O id do relatorio diario; cria se ainda nao existe."""
    for t in api.paginas(api.RELATORIOS + "jobs", {}, "jobs"):
        if t.get("reportTypeId") == RELATORIO:
            return t["id"]
    return api.chamar("POST", api.RELATORIOS + "jobs", corpo={"reportTypeId": RELATORIO, "name": "FamosoZora Studio"})[
        "id"
    ]


def _somar(dados: dict, texto: str):
    """Poe um .csv na conta. As colunas sao achadas pelo nome: o YouTube pode acrescentar outras."""
    for linha in csv.DictReader(io.StringIO(texto)):
        try:
            dia, codigo = str(linha["date"]), str(linha["video_id"])
            dia = f"{dia[:4]}-{dia[4:6]}-{dia[6:]}" if dia.isdigit() else dia
            vezes, ctr = int(float(linha[APARECEU] or 0)), float(linha[CTR] or 0)
        except (KeyError, TypeError, ValueError):
            continue
        dados["dias"].setdefault(codigo, {})[dia] = [vezes, ctr]


def atualizar(avisar=print) -> int:
    """Baixa os dias que ainda nao foram lidos (ou que o YouTube refez). Devolve quantos arquivos leu."""
    dados = ler()
    dados["trabalho"] = dados["trabalho"] or _trabalho()
    lidos = 0
    try:
        relatorios = list(api.paginas(api.RELATORIOS + f"jobs/{dados['trabalho']}/reports", {}, "reports"))
    except api.ErroCanal as e:
        if e.codigo != 404:
            raise
        dados["trabalho"], relatorios = _trabalho(), []  # o trabalho foi apagado: cria outro
    for r in sorted(relatorios, key=lambda r: str(r.get("createTime"))):  # o mesmo dia refeito vem depois e vale mais
        dia, criado = str(r.get("startTime") or "")[:10], str(r.get("createTime") or "")
        if dados["lidos"].get(dia, "") >= criado or not str(r.get("downloadUrl") or "").startswith(api.RELATORIOS):
            continue
        _somar(dados, api.chamar("GET", r["downloadUrl"], bruto=True).decode("utf-8-sig"))
        dados["lidos"][dia] = criado
        lidos += 1
    api.pasta_dados().mkdir(parents=True, exist_ok=True)
    gravar_json(api.pasta_dados() / ARQUIVO, dados)
    if not dados["lidos"]:
        avisar("O YouTube ainda não montou o relatório de cliques na thumb (costuma levar uns 2 dias na primeira vez).")
    return lidos


def do_video(dados: dict, codigo: str, no_ar: date, janela: int) -> dict | None:
    """{"apareceu", "ctr"} do video nos primeiros dias, ou None se falta algum dia no comeco da janela."""
    dias = dados["dias"].get(codigo)
    if not dias or not dados["lidos"] or min(dados["lidos"]) > no_ar.isoformat():
        return None  # o relatorio comecou depois do video: o numero sairia pela metade
    fim = (no_ar + timedelta(days=janela - 1)).isoformat()
    if max(dados["lidos"]) < fim:
        return None
    valem = [v for d, v in dias.items() if no_ar.isoformat() <= d <= fim]
    vezes = sum(v[0] for v in valem)
    return {"apareceu": vezes, "ctr": sum(v[0] * v[1] for v in valem) / vezes} if vezes else None
