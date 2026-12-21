#!/usr/bin/env python3
"""Coordenadas dos endereços dos fornecedores das notas da Câmara CG.

O Street View incorporado do Google exige latitude/longitude (endereço em
texto devolve erro 400). Geocodifica uma vez por CNPJ no OpenStreetMap
(Nominatim, 1 req/s) e guarda em dados/fornecedores_coordenadas.json.
Endereço que não fecha com a rua/cidade do cadastro fica sem coordenada:
a página mostra só o botão do Maps, sem inventar ponto.
"""
import json, re, time, unicodedata, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
SAIDA = DADOS / "fornecedores_coordenadas.json"
UA = {"User-Agent": "CofreAbertoMS/1.0 (cofreabertoms@gmail.com)"}


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Z0-9 ]", " ", s.upper()).split()


def digitos(v):
    return re.sub(r"\D", "", str(v or ""))


def rua_do_endereco(endereco):
    # "RUA SAO GABRIEL 40" / "AVENIDA AFONSO PENA 3504 SALA 52" -> nome da rua
    toks = norm(endereco)
    corte = next((i for i, t in enumerate(toks) if t.isdigit()), len(toks))
    return " ".join(toks[:corte])


def consulta(params):
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def geocodificar(cad):
    endereco = " ".join(str(cad.get("endereco") or "").split())
    bairro = str(cad.get("bairro") or "").strip()
    municipio = str(cad.get("municipio") or "").strip()
    uf = str(cad.get("uf") or "").strip()
    cep = digitos(cad.get("cep"))
    rua = rua_do_endereco(endereco)
    tentativas = [
        {"q": f"{endereco}, {bairro}, {municipio}, {uf}, {cep}, Brasil",
         "format": "jsonv2", "limit": 3, "addressdetails": 1, "countrycodes": "br"},
        {"street": endereco, "city": municipio, "state": uf, "country": "Brasil",
         "format": "jsonv2", "limit": 3, "addressdetails": 1},
        {"q": f"{rua}, {municipio}, {uf}, Brasil",
         "format": "jsonv2", "limit": 3, "addressdetails": 1, "countrycodes": "br"},
    ]
    for params in tentativas:
        try:
            resultados = consulta(params)
        except Exception:
            resultados = []
        time.sleep(1.1)
        for r in resultados:
            addr = r.get("address") or {}
            cidade = addr.get("city") or addr.get("town") or addr.get("municipality") or ""
            rua_r = " ".join(norm(addr.get("road") or r.get("name") or ""))
            # Só aceita se cidade e rua fecham com o cadastro.
            if norm(cidade) != norm(municipio):
                continue
            # Abreviações do cadastro (CEL, DR, GAL) não fecham literal:
            # exige os tokens longos da rua dentro do nome retornado.
            longos = [t for t in rua.split() if len(t) > 3]
            if longos and not all(t in rua_r.split() for t in longos):
                continue
            return {"lat": float(r["lat"]), "lon": float(r["lon"]),
                    "fonte": "OpenStreetMap/Nominatim",
                    "precisao": "numero" if addr.get("house_number") else "rua"}
    # Último recurso: coordenada do CEP (AwesomeAPI), só se rua e cidade
    # do retorno fecharem com o cadastro.
    if len(cep) == 8:
        try:
            req = urllib.request.Request(
                f"https://cep.awesomeapi.com.br/json/{cep}", headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.loads(r.read().decode("utf-8"))
            longos = [t for t in rua.split() if len(t) > 3]
            rua_r = " ".join(norm(d.get("address") or ""))
            if norm(d.get("city")) == norm(municipio) and \
                    all(t in rua_r.split() for t in longos):
                return {"lat": float(d["lat"]), "lon": float(d["lng"]),
                        "fonte": "AwesomeAPI/CEP", "precisao": "cep"}
        except Exception:
            pass
        time.sleep(0.3)
    return None


def main():
    cache = json.loads((DADOS / "cnpj_cache.json").read_text(encoding="utf-8"))
    cam = json.loads((DADOS / "camara_municipal.json").read_text(encoding="utf-8"))
    cnpjs = set()
    for v in cam.get("vereadores") or []:
        for nota in v.get("despesas") or []:
            c = digitos(nota.get("cnpj"))
            if len(c) == 14:
                cnpjs.add(c)
    saida = {}
    if SAIDA.exists():
        saida = json.loads(SAIDA.read_text(encoding="utf-8"))
    alvos = [c for c in sorted(cnpjs)
             if (cache.get(c) or {}).get("endereco") and c not in saida]
    print(f"{len(alvos)} fornecedores para geocodificar")
    for i, cnpj in enumerate(alvos, 1):
        coord = geocodificar(cache[cnpj])
        saida[cnpj] = coord or {"lat": None, "lon": None, "fonte": "não localizado"}
        print(i, cnpj, "ok" if coord else "sem coordenada")
        SAIDA.write_text(json.dumps(saida, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = sum(1 for v in saida.values() if v.get("lat"))
    print(f"total {len(saida)}, com coordenada {ok}")


if __name__ == "__main__":
    main()
