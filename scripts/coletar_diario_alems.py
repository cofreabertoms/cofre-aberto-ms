#!/usr/bin/env python3
"""Diário Oficial Eletrônico da ALEMS — autorizado pelo dono em 19/12/2026
(executar e gerar prévia; publicar só após aprovação da prévia).
Fonte oficial: diariooficial.al.ms.gov.br (lista JSON + PDF por edição).
Mesmo motor dos diários: CPF descartado na entrada, filtro forte de atos de
fiscalização, nome de nomeação/exoneração sem CPF, PDF não gravado
(metadados, SHA-256, link oficial com página exata)."""
import json
import re
import sys

sys.path.insert(0, str(__file__).rsplit("/", 1)[0])
from datas_cg import agora_local  # noqa: E402
import diarios_comum as dc  # noqa: E402

SAIDA = dc.DADOS / "diario_alems.json"
BASE = "https://diariooficial.al.ms.gov.br"
LISTA = BASE + "/DiarioOficial/DiarioList"


def edicoes_recentes(sessao):
    r = sessao.get(LISTA, params={"retNum": "", "retDT": ""}, timeout=60)
    r.raise_for_status()
    out = []
    for item in r.json():
        m = re.search(r"n[ºo]\s*(\d+)", item.get("numDiario") or "")
        d = re.match(r"(\d{2})/(\d{2})/(\d{4})", item.get("dtPub") or "")
        if not m or not d or not item.get("linkURL"):
            continue
        out.append({"numero": int(m.group(1)),
                    "data": f"{d.group(3)}-{d.group(2)}-{d.group(1)}",
                    "url": BASE + item["linkURL"], "suplemento": False})
    return out


def coletar(max_novas=6):
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = "CofreAbertoMS/1.0 (transparencia publica)"
    atual = {}
    if SAIDA.exists():
        try:
            atual = json.loads(SAIDA.read_text(encoding="utf-8"))
        except Exception:
            atual = {}
    edicoes = {(e["numero"], e["data"], e["url"]): e for e in atual.get("edicoes") or []}
    atos = {a["id"] + a["data"]: a for a in atual.get("atos") or []}
    novas = 0
    for ed in edicoes_recentes(s):
        if novas >= max_novas:
            break
        chave = (ed["numero"], ed["data"], ed["url"])
        if chave in edicoes:
            continue
        try:
            r = s.get(ed["url"], timeout=300)
        except Exception as exc:
            print(f"⚠️ download falhou ({type(exc).__name__}) — edição não gravada")
            continue
        if r.status_code != 200 or not r.content.startswith(b"%PDF"):
            print(f"⚠️ Diário ALEMS n. {ed['numero']}: download falhou — não gravado")
            continue
        paginas, cpf_removidos = dc.paginas_texto(r.content)
        novos = dc.extrair_atos(paginas, ed["numero"], ed["data"], ed["url"])
        for a in novos:
            a["secao"] = "Assembleia Legislativa de MS (ALEMS)"
            a["orgao"] = a["secao"]
            atos[a["id"] + a["data"]] = a
        edicoes[chave] = {**ed, "paginas": len(paginas), "bytes": len(r.content),
                          "sha256": dc.sha256(r.content), "atos": len(novos),
                          "cpfDescartadosNaEntrada": cpf_removidos}
        novas += 1
        print(f"Diário ALEMS n. {ed['numero']} ({ed['data']}): {len(paginas)} páginas, "
              f"{len(novos)} atos, {cpf_removidos} CPF descartados na entrada")
    saida = dc.gravar(SAIDA, "Diário Oficial Eletrônico da ALEMS (diariooficial.al.ms.gov.br)",
                      "Autorizado pelo dono em 19/12/2026 (prévia antes de publicar). "
                      "CPF descartado na entrada; nome de nomeação/exoneração publicado "
                      "por autorização de 17/12/2026, sem CPF. PDF não gravado no repo: "
                      "metadados, SHA-256 e link oficial com página exata.",
                      edicoes, list(atos.values()),
                      agora_local().strftime("%Y-%m-%dT%H:%M:%S"))
    print(f"✅ diario_alems.json: {len(saida['edicoes'])} edições, {len(saida['atos'])} atos")
    return saida


if __name__ == "__main__":
    coletar(int(sys.argv[1]) if len(sys.argv) > 1 else 6)
