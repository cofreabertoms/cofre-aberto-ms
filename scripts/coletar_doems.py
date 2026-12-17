#!/usr/bin/env python3
"""Diário Oficial do Estado de MS (DOEMS) — aprovado pelo dono em 17/12/2026,
depois do DIOGRANDE e da ASSOMASUL. Cobre Governo, ALEMS, TCE-MS e MP nos
atos que o próprio diário publica. Mesmo motor e regras de diarios_comum:
CPF descartado na entrada, filtro forte, nome de nomeação/exoneração
publicado sem CPF, PDF não gravado (metadados, SHA-256, link oficial)."""
import json
import re
import sys

sys.path.insert(0, str(__file__).rsplit("/", 1)[0])
from datas_cg import agora_local  # noqa: E402
import diarios_comum as dc  # noqa: E402

SAIDA = dc.DADOS / "doems.json"
HOME = "https://www.diariooficial.ms.gov.br/"

ORGAOS = ["Assembleia Legislativa", "Tribunal de Contas", "Ministério Público",
          "Secretaria de Estado", "Governadoria", "Procuradoria-Geral do Estado",
          "Defensoria Pública", "Polícia Militar", "Polícia Civil", "Corpo de Bombeiros"]


def edicoes_recentes(sessao):
    r = sessao.get(HOME, timeout=60)
    out = []
    for url in re.findall(r'href="([^"]+/DO(\d+)_(\d{2})_(\d{2})_(\d{4})(_SUP_\d+)?\.pdf)"', r.text):
        out.append({"numero": int(url[1]), "data": f"{url[4]}-{url[3]}-{url[2]}",
                    "url": url[0], "suplemento": bool(url[5])})
    return out


def coletar(max_novas=3):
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
            print(f"⚠️ download falhou ({type(exc).__name__}) — edição não gravada"); continue
        if r.status_code != 200 or not r.content.startswith(b"%PDF"):
            print(f"⚠️ DOEMS n. {ed['numero']}: download falhou — não gravado")
            continue
        paginas, cpf_removidos = dc.paginas_texto(r.content)
        novos = dc.extrair_atos(paginas, ed["numero"], ed["data"], ed["url"])
        for a in novos:
            texto = dc.norm(a["titulo"] + " " + (a.get("resumo") or ""))
            a["secao"] = next((o for o in ORGAOS if dc.norm(o) in texto), None) or "Governo de MS / órgão não separado no extrato"
            a["orgao"] = a["secao"]
            atos[a["id"] + a["data"]] = a
        edicoes[chave] = {**ed, "paginas": len(paginas), "bytes": len(r.content),
                          "sha256": dc.sha256(r.content), "atos": len(novos),
                          "cpfDescartadosNaEntrada": cpf_removidos}
        novas += 1
        print(f"DOEMS n. {ed['numero']} ({ed['data']}{' suplemento' if ed['suplemento'] else ''}): "
              f"{len(paginas)} páginas, {len(novos)} atos, {cpf_removidos} CPF descartados na entrada")
    saida = dc.gravar(SAIDA, "Diário Oficial do Estado de MS — DOEMS (diariooficial.ms.gov.br)",
                      "Aprovado pelo dono em 17/12/2026. CPF descartado na entrada; nome de "
                      "nomeação/exoneração publicado por autorização de 17/12/2026, sem CPF. "
                      "PDF não gravado no repo: metadados, SHA-256 e link oficial com página exata.",
                      edicoes, list(atos.values()),
                      agora_local().strftime("%Y-%m-%dT%H:%M:%S"))
    print(f"✅ doems.json: {len(saida['edicoes'])} edições, {len(saida['atos'])} atos")
    return saida


if __name__ == "__main__":
    coletar(int(sys.argv[1]) if len(sys.argv) > 1 else 3)
