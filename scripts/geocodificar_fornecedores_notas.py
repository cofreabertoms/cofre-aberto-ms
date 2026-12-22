#!/usr/bin/env python3
"""Coordenadas dos endereços dos fornecedores das notas da Câmara CG.

O Street View incorporado do Google exige latitude/longitude (endereço em
texto devolve erro 400). Só entra coordenada do NÚMERO do endereço,
conferida numa fonte pública:

1. CNEFE/IBGE (Censo 2022): arquivo de endereços do município, casamento
   exato logradouro + número, coordenada única (desempate por CEP/bairro
   do cadastro). É a fonte oficial de endereços com coordenada.
2. OpenStreetMap/Nominatim: só quando o resultado traz house_number igual
   ao número do cadastro e logradouro/cidade fecham.

Centroide do trecho da rua ou do CEP NÃO entra: em 22/12/2026 o dono achou
a foto do endereço Rua Vinte e Cinco de Dezembro, 93 mostrando o nº 1313,
porque a coordenada vinha do CEP (trecho até o nº 1029), a 1,2 km do
número. Conferidos os outros fornecedores, a maioria tinha o mesmo
problema (precisão "rua"/"cep", mediana de ~0,5 km do número). Sem
coordenada do número, a página mostra só o botão do Maps com o endereço
completo, sem inventar ponto.

Os arquivos do CNEFE são baixados uma vez por município para um cache
local (COFRE_CNEFE_CACHE, padrão /tmp/cofre-cnefe); nada deles é gravado
no repositório, só a coordenada conferida em
dados/fornecedores_coordenadas.json.
"""
import csv
import io
import json
import math
import os
import re
import time
import unicodedata
import urllib.parse
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
SAIDA = DADOS / "fornecedores_coordenadas.json"
CACHE = Path(os.environ.get("COFRE_CNEFE_CACHE", "/tmp/cofre-cnefe"))
UA = {"User-Agent": "CofreAbertoMS/1.0 (cofreabertoms@gmail.com)"}
CNEFE_BASE = ("https://ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_"
              "Fins_Estatisticos/Censo_Demografico_2022/Arquivos_CNEFE/CSV/Municipio/")

ABREV = {"CEL": "CORONEL", "DR": "DOUTOR", "DRA": "DOUTORA", "GAL": "GENERAL",
         "PRES": "PRESIDENTE", "PROF": "PROFESSOR", "ENG": "ENGENHEIRO",
         "PE": "PADRE", "STA": "SANTA", "STO": "SANTO", "NSA": "NOSSA",
         "SRA": "SENHORA", "CAP": "CAPITAO", "TEN": "TENENTE", "MAJ": "MAJOR",
         "SGT": "SARGENTO", "VER": "VEREADOR", "DEP": "DEPUTADO",
         "SEN": "SENADOR", "GOV": "GOVERNADOR", "BRIG": "BRIGADEIRO",
         "ALM": "ALMIRANTE", "MAL": "MARECHAL", "DES": "DESEMBARGADOR"}
TIPOS = {"RUA", "AVENIDA", "RODOVIA", "ESTRADA", "TRAVESSA", "ALAMEDA",
         "PRACA", "LARGO", "BECO", "VIELA", "PASSAGEM", "VIA", "MARGINAL",
         "ANEL", "CONTORNO", "ACESSO", "SERVIDAO", "CAMINHO", "LINHA"}
TIPO_CANON = {"AV": "AVENIDA", "ROD": "RODOVIA", "EST": "ESTRADA",
              "TV": "TRAVESSA", "AL": "ALAMEDA", "PC": "PRACA"}
TITULOS = {"DOUTOR", "DOUTORA", "CORONEL", "GENERAL", "MARECHAL", "SENADOR",
           "PRESIDENTE", "PREFEITO", "VEREADOR", "DEPUTADO", "ENGENHEIRO",
           "PROFESSOR", "PADRE", "CAPITAO", "TENENTE", "MAJOR", "SARGENTO",
           "BRIGADEIRO", "ALMIRANTE", "DESEMBARGADOR", "JUIZ", "SANTA",
           "SANTO", "NOSSA", "SENHORA"}
NUMWORDS = {"UM": "1", "DOIS": "2", "TRES": "3", "QUATRO": "4", "CINCO": "5",
            "SEIS": "6", "SETE": "7", "OITO": "8", "NOVE": "9", "DEZ": "10",
            "ONZE": "11", "DOZE": "12", "TREZE": "13", "QUATORZE": "14",
            "CATORZE": "14", "QUINZE": "15", "DEZESSEIS": "16",
            "DEZESSETE": "17", "DEZOITO": "18", "DEZENOVE": "19",
            "VINTE": "20", "TRINTA": "30"}


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Z0-9 ]", " ", s.upper()).split()


def digitos(v):
    return re.sub(r"\D", "", str(v or ""))


def tokens_endereco(endereco):
    toks = [ABREV.get(t, t) for t in norm(endereco)]
    return [TIPO_CANON.get(t, t) for t in toks]


def _canon_numwords(toks):
    # "VINTE E CINCO" -> "25", "QUATORZE" -> "14" (nome de rua com data)
    out, i = [], 0
    while i < len(toks):
        if (toks[i] in NUMWORDS and i + 2 < len(toks) and toks[i + 1] == "E"
                and toks[i + 2] in NUMWORDS and int(NUMWORDS[toks[i]]) >= 20):
            out.append(str(int(NUMWORDS[toks[i]]) + int(NUMWORDS[toks[i + 2]])))
            i += 3
        elif toks[i] in NUMWORDS:
            out.append(NUMWORDS[toks[i]])
            i += 1
        else:
            out.append(toks[i])
            i += 1
    return out


def variantes_rua(toks):
    """Grafias equivalentes do logradouro: com/sem título e com/sem tipo."""
    rua = _canon_numwords(toks)
    sem_titulo = [t for t in rua if t not in TITULOS]
    vs = {tuple(rua), tuple(sem_titulo)}
    for v in list(vs):
        if v and v[0] in TIPOS:
            vs.add(v[1:])
    return {v for v in vs if v}


def chaves_alvo(cad):
    """(variante do logradouro, número) possíveis do endereço do cadastro.

    O cadastro é "LOGRADOURO NUMERO COMPLEMENTO"; o número é o token
    numérico logo depois do nome da rua (que pode ter data: "RUA 14 DE
    JULHO 4763", "RUA VINTE E CINCO DE DEZEMBRO 93"). Testa cada corte e
    só o casamento exato no CNEFE decide. Milhar com ponto ("1.573")
    vira dois tokens e também é testado junto.
    """
    toks = tokens_endereco(cad.get("endereco"))
    chaves = set()
    for k in range(1, len(toks)):
        if toks[k].isdigit():
            for v in variantes_rua(toks[:k]):
                chaves.add((v, int(toks[k])))
        if (k + 1 < len(toks) and toks[k].isdigit() and len(toks[k]) <= 2
                and toks[k + 1].isdigit() and len(toks[k + 1]) == 3):
            for v in variantes_rua(toks[:k]):
                chaves.add((v, int(toks[k] + toks[k + 1])))
    return chaves


def _get(url, timeout=120):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def codigo_municipio(municipio, uf):
    """Código IBGE do município, da API de localidades do IBGE."""
    alvo = " ".join(norm(municipio))
    dados = json.loads(_get(
        f"https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf}/municipios"))
    for m in dados:
        if " ".join(norm(m["nome"])) == alvo:
            return str(m["id"])
    return None


def arquivo_cnefe(codigo, uf):
    """Baixa (uma vez, com cache) o CSV de endereços do CNEFE do município."""
    CACHE.mkdir(parents=True, exist_ok=True)
    destino = CACHE / f"{codigo}.zip"
    if destino.exists() and destino.stat().st_size > 0:
        return destino
    pasta = f"{codigo[:2]}_{uf}/"
    listagem = _get(CNEFE_BASE + pasta).decode("utf-8", "ignore")
    nomes = [n for n in sorted(set(re.findall(r'href="([^"]+)"', listagem)))
             if n.startswith(codigo + "_") and n.endswith(".zip")]
    if not nomes:
        raise RuntimeError(f"CNEFE sem arquivo para {codigo}/{uf}")
    destino.write_bytes(_get(CNEFE_BASE + pasta + nomes[0], timeout=900))
    return destino


def _dist_m(a, b):
    return math.hypot((a[0] - b[0]) * 111000, (a[1] - b[1]) * 104000)


def _unicas(achados, tol_m=50):
    uniq = []
    for a in achados:
        if not any(_dist_m(a, u) <= tol_m for u in uniq):
            uniq.append(a)
    return uniq


def casar_cnefe(codigo, uf, alvos):
    """{cnpj: coordenada} casando logradouro+número exatos no CNEFE.

    alvos: {cnpj: cadastro}. Só aceita coordenada única; havendo mais de
    um ponto distinto para o mesmo logradouro+número, desempata pelo CEP
    ou pelo bairro do cadastro, e sem desempate fica sem coordenada.
    """
    chaves_por_cnpj = {c: chaves_alvo(cad) for c, cad in alvos.items()}
    numeros = {n for chaves in chaves_por_cnpj.values() for _, n in chaves}
    arquivo = arquivo_cnefe(codigo, uf)
    indice = defaultdict(list)
    with zipfile.ZipFile(arquivo) as z:
        nome = z.namelist()[0]
        f = io.TextIOWrapper(z.open(nome), encoding="utf-8-sig", newline="")
        for row in csv.DictReader(f, delimiter=";"):
            num = row["NUM_ENDERECO"].strip()
            if not num.isdigit() or int(num) not in numeros:
                continue
            rua = tokens_endereco(" ".join(
                [row["NOM_TIPO_SEGLOGR"], row["NOM_TITULO_SEGLOGR"],
                 row["NOM_SEGLOGR"]]))
            rec = (float(row["LATITUDE"]), float(row["LONGITUDE"]),
                   row["CEP"], row["DSC_LOCALIDADE"])
            for v in variantes_rua(rua):
                indice[(v, int(num))].append(rec)
    saida = {}
    for cnpj, cad in alvos.items():
        achados = []
        for chave in chaves_por_cnpj[cnpj]:
            for rec in indice.get(chave, []):
                if rec not in achados:
                    achados.append(rec)
        uniq = _unicas(achados)
        if len(uniq) > 1:
            cep = digitos(cad.get("cep"))
            uniq = _unicas([a for a in achados if a[2] == cep]) or uniq
        if len(uniq) > 1:
            bairro = " ".join(norm(cad.get("bairro")))
            uniq = _unicas([a for a in achados
                            if " ".join(norm(a[3])) == bairro]) or uniq
        if len(uniq) == 1:
            saida[cnpj] = {"lat": uniq[0][0], "lon": uniq[0][1],
                           "fonte": "IBGE/CNEFE 2022", "precisao": "numero"}
    return saida


def casar_osm(cad):
    """Nominatim só com house_number igual ao número do cadastro."""
    endereco = " ".join(str(cad.get("endereco") or "").split())
    municipio = str(cad.get("municipio") or "").strip()
    uf = str(cad.get("uf") or "").strip()
    toks = tokens_endereco(endereco)
    tentativas = [
        {"q": f"{endereco}, {cad.get('bairro') or ''}, {municipio}, {uf}, "
              f"{digitos(cad.get('cep'))}, Brasil",
         "format": "jsonv2", "limit": 5, "addressdetails": 1, "countrycodes": "br"},
        {"street": endereco, "city": municipio, "state": uf, "country": "Brasil",
         "format": "jsonv2", "limit": 5, "addressdetails": 1},
    ]
    for params in tentativas:
        try:
            url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(params)
            resultados = json.loads(_get(url, timeout=30))
        except Exception:
            resultados = []
        time.sleep(1.1)
        for r in resultados:
            addr = r.get("address") or {}
            numero = str(addr.get("house_number") or "").strip()
            cidade = addr.get("city") or addr.get("town") or addr.get("municipality") or ""
            rua_r = variantes_rua(tokens_endereco(addr.get("road") or ""))
            if not numero.isdigit() or numero not in toks:
                continue
            if norm(cidade) != norm(municipio):
                continue
            # a rua retornada tem de ser um prefixo do endereço do cadastro
            if not any(list(v) == _canon_numwords(toks[:len(v)]) or
                       list(v) == [t for t in _canon_numwords(toks[:len(v) + 2])
                                   if t not in TITULOS][:len(v)]
                       for v in rua_r):
                continue
            return {"lat": float(r["lat"]), "lon": float(r["lon"]),
                    "fonte": "OpenStreetMap/Nominatim", "precisao": "numero"}
    return None


def main():
    cache = json.loads((DADOS / "cnpj_cache.json").read_text(encoding="utf-8"))
    cam = json.loads((DADOS / "camara_municipal.json").read_text(encoding="utf-8"))
    anteriores = {}
    if SAIDA.exists():
        anteriores = json.loads(SAIDA.read_text(encoding="utf-8"))
    cnpjs = set()
    for v in cam.get("vereadores") or []:
        for nota in v.get("despesas") or []:
            c = digitos(nota.get("cnpj"))
            if len(c) == 14:
                cnpjs.add(c)
    alvos = {c: cache[c] for c in sorted(cnpjs)
             if (cache.get(c) or {}).get("endereco")}
    print(f"{len(alvos)} fornecedores com endereço para conferir")
    saida = {}
    por_municipio = defaultdict(dict)
    for cnpj, cad in alvos.items():
        por_municipio[(cad.get("municipio"), cad.get("uf"))][cnpj] = cad
    for (municipio, uf), grupo in sorted(por_municipio.items()):
        codigo = codigo_municipio(municipio, uf)
        achados = {}
        if codigo:
            try:
                achados = casar_cnefe(codigo, uf, grupo)
            except Exception as e:
                print(f"{municipio}/{uf}: CNEFE falhou ({e}); segue para o OSM")
        print(f"{municipio}/{uf}: {len(achados)}/{len(grupo)} no CNEFE")
        saida.update(achados)
    for cnpj, cad in alvos.items():
        if cnpj in saida:
            continue
        coord = casar_osm(cad)
        if coord:
            saida[cnpj] = coord
            print(cnpj, "ok OSM (número)")
        elif (anteriores.get(cnpj) or {}).get("precisao") == "numero":
            # já conferida com número numa execução anterior; não perde
            # por falha passageira da fonte
            saida[cnpj] = anteriores[cnpj]
            print(cnpj, "mantida a coordenada de número anterior")
        else:
            saida[cnpj] = {"lat": None, "lon": None, "fonte": "não localizado"}
            print(cnpj, "sem coordenada do número")
    SAIDA.write_text(json.dumps(saida, ensure_ascii=False, indent=1,
                                sort_keys=True), encoding="utf-8")
    ok = sum(1 for v in saida.values() if v.get("lat"))
    print(f"total {len(saida)}, com coordenada do número {ok}")


if __name__ == "__main__":
    main()
