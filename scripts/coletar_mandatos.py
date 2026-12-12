#!/usr/bin/env python3
"""Cofre Aberto MS — histórico de mandatos por legislatura (transição de mandatos 2027, item 2).

Para cada parlamentar de MS com página no site, grava em dados/mandatos.json a lista "mandatos"
(legislatura, início, fim, situação, fonte):

  Deputados federais  API da Câmara, /deputados/{id}/historico (eventos de posse, afastamento e fim de legislatura)
  Senadores           API do Senado, /senador/{codigo}/mandatos (cada mandato com as duas legislaturas)
  Deputados estaduais a ALEMS não tem API de mandatos: a legislatura sai das notas do Portal da Transparência da ALEMS
                      (legislaturasNoAno, coletar_dados.py) e as datas são as da legislatura (1º/02 a 31/01, 4 anos)

Nunca completa com dado do próprio site: o que a fonte não traz fica sem a linha. Falha de uma API mantém a lista
anterior daquela pessoa, marcada "naoAtualizado". Nenhum dado pessoal além do que as casas publicam no perfil.
Roda no job coletar_dados, depois de coletar_dados.py.
"""
import json, re, sys
from datetime import datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from datas_cg import agora_local  # noqa: E402

DADOS = Path(__file__).resolve().parent.parent / "dados"
SAIDA = DADOS / "mandatos.json"
S = requests.Session()
S.headers.update({"Accept": "application/json", "User-Agent": "Mozilla/5.0 (CofreAbertoMS; +https://cofreabertoms.com.br)"})
# legislaturas da Câmara e do Senado (numeração federal) e da ALEMS (numeração própria), com as datas oficiais
LEG_FED = {51: ("1999-02-01", "2003-01-31"), 52: ("2003-02-01", "2007-01-31"), 53: ("2007-02-01", "2011-01-31"),
           54: ("2011-02-01", "2015-01-31"), 55: ("2015-02-01", "2019-01-31"), 56: ("2019-02-01", "2023-01-31"), 57: ("2023-02-01", "2027-01-31"),
           58: ("2027-02-01", "2031-01-31")}


def J(nome):
    try:
        return json.load(open(DADOS / nome, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def get(url):
    for _ in range(3):
        try:
            r = S.get(url, timeout=40)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
    return None


def mandatos_camara(dep_id):
    j = get(f"https://dadosabertos.camara.leg.br/api/v2/deputados/{dep_id}/historico")
    if j is None:
        return None
    por_leg = {}
    for ev in sorted(j.get("dados") or [], key=lambda x: x.get("dataHora") or ""):
        if not ev.get("situacao"):  # "nome/partido no início da legislatura": não é evento de mandato
            continue
        leg = ev.get("idLegislatura")
        m = por_leg.setdefault(leg, {"inicio": ev["dataHora"][:10], "eventos": []})
        m["eventos"].append(ev)
    out = []
    for leg, m in sorted(por_leg.items()):
        ult = m["eventos"][-1]
        ini_leg, fim_leg = LEG_FED.get(leg, (None, None))
        encerrou = ult.get("situacao") == "FIM_MANDATO" or "Saída" in (ult.get("descricaoStatus") or "")
        fim = ult["dataHora"][:10] if encerrou else fim_leg
        situacao = ("mandato encerrado" if encerrou and fim == fim_leg else "saiu do exercício" if encerrou
                    else "em exercício" if ult.get("situacao") == "Exercício"
                    else "suplente" if (ult.get("situacao") or "").lower().startswith("supl") else (ult.get("situacao") or "").lower())
        out.append({"legislatura": f"{leg}ª", "inicio": m["inicio"], "fim": fim, "fimPrevisto": fim_leg,
                    "condicao": ult.get("condicaoEleitoral"), "situacao": situacao, "fonte": "API da Câmara dos Deputados"})
    return out


def mandatos_senado(cod):
    j = get(f"https://legis.senado.leg.br/dadosabertos/senador/{cod}/mandatos.json")
    if j is None:
        return None
    ms = (((j.get("MandatoParlamentar") or {}).get("Parlamentar") or {}).get("Mandatos") or {}).get("Mandato") or []
    ms = ms if isinstance(ms, list) else [ms]
    out = []
    for m in ms:
        l1, l2 = m.get("PrimeiraLegislaturaDoMandato") or {}, m.get("SegundaLegislaturaDoMandato") or {}
        if not l1:
            continue
        legs = [x["NumeroLegislatura"] + "ª" for x in (l1, l2) if x.get("NumeroLegislatura")]
        out.append({"legislatura": " e ".join(legs), "inicio": l1.get("DataInicio"), "fim": (l2 or l1).get("DataFim"),
                    "fimPrevisto": (l2 or l1).get("DataFim"), "condicao": m.get("DescricaoParticipacao"), "uf": m.get("UfParlamentar"),
                    "situacao": None, "fonte": "API do Senado Federal"})
    hoje = agora_local().date().isoformat()
    for x in out:
        x["situacao"] = "mandato encerrado" if (x["fim"] or "9") < hoje else "em curso" if (x["inicio"] or "9") <= hoje else "a iniciar"
    return sorted(out, key=lambda x: x["inicio"] or "")


def legislatura_alems_datas(rotulo):
    """'12ª (2023–2027)' → ('12ª', '2023-02-01', '2027-01-31')."""
    m = re.match(r"(\d+ª)\s*\((\d{4})\D+(\d{4})\)", rotulo or "")
    return (m.group(1), f"{m.group(2)}-02-01", f"{m.group(3)}-01-31") if m else None


def main():
    ant = J("mandatos.json").get("pessoas") or {}
    out, falhas, n = {}, 0, 0
    for d in J("deputados_federais_ms.json").get("deputados", []):
        k = f"federal|{d['id']}"
        m = mandatos_camara(d["id"])
        n += 1
        if m is None:
            falhas += 1
            if k in ant:
                out[k] = {**ant[k], "naoAtualizado": True}
            continue
        out[k] = {"nome": d["nome"], "mandatos": m}
    for s in J("senadores_ms.json").get("senadores", []):
        k = f"senador|{s['id']}"
        m = mandatos_senado(s["id"])
        n += 1
        if m is None:
            falhas += 1
            if k in ant:
                out[k] = {**ant[k], "naoAtualizado": True}
            continue
        out[k] = {"nome": s["nome"], "mandatos": m}
    for v in J("deputados_estaduais_ms.json").get("vereadores", []):
        ms = []
        for rot in v.get("legislaturasNoAno") or []:
            t = legislatura_alems_datas(rot)
            if t:
                ms.append({"legislatura": t[0], "inicio": t[1], "fim": t[2], "fimPrevisto": t[2], "condicao": None,
                           "situacao": "em exercício" if t[2] >= agora_local().date().isoformat() else "mandato encerrado",
                           "fonte": "Portal da Transparência da ALEMS (legislatura das notas do ano)"})
        if ms:
            out[f"estadual|{v['nome']}"] = {"nome": v["nome"], "mandatos": ms}
    if n and falhas == n and ant:
        print("❌ nenhuma API de mandatos respondeu — arquivo anterior mantido")
        return 1
    SAIDA.write_text(json.dumps({"geradoEm": agora_local().isoformat(timespec="seconds"),
                                 "fontes": {"federal": "dadosabertos.camara.leg.br /deputados/{id}/historico",
                                            "senador": "legis.senado.leg.br/dadosabertos /senador/{codigo}/mandatos",
                                            "estadual": "transparencia2.al.ms.gov.br (legislatura das notas)"},
                                 "pessoas": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✅ mandatos.json — {len(out)} pessoas ({falhas} consulta(s) sem resposta)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
