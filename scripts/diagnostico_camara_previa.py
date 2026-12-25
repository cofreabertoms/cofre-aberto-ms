#!/usr/bin/env python3
"""Cofre Aberto MS — prévia da troca de fonte de uma câmara do interior (25/12/2026, pedido do dono), só leitura.

Roda o coletor de verdade com a configuração proposta (PREVIA_CFG, JSON) no runner do Actions — nada vai para o
repositório — e imprime ANTES (arquivo publicado dados/camaras/<cidade>.json) × DEPOIS (o que o coletor leu): entidade
confirmada, vereadores, empenhos, diárias, data mais recente. Só contagens e datas: o log é público, nenhum nome.
"""
import json, os, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coletar_dados as cd  # noqa: E402


def resumo(d):
    if not isinstance(d, dict):
        return {"erro": "sem dados"}
    datas = []

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, str) and any(t in k.lower() for t in ("data", "emiss", "empenho", "pagamento")):
                    s = v[:10]
                    if re.match(r"\d{2}/\d{2}/\d{4}", s):
                        s = f"{s[6:]}-{s[3:5]}-{s[:2]}"
                    if re.match(r"20\d\d-\d\d-\d\d", s) and s <= "2026-12-31":
                        datas.append(s)
                elif k != "ultimaAtualizacao":
                    walk(v)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(d)
    ver = d.get("vereadores") or []
    inst = d.get("despesasInstitucionais") or {}
    return {"sistema": d.get("sistema"), "fonte": (d.get("fonte") or "")[:90], "entidadeConfirmada": d.get("entidadeConfirmada"),
            "temDadosFinanceiros": d.get("temDadosFinanceiros"), "vereadores": len(ver),
            "diarias": sum(len(v.get("diarias") or []) for v in ver),
            "empenhosInstitucionais": inst.get("totalNotas") or len(inst.get("notas") or []) or None,
            "registrosComData": len(datas), "dataMaisRecente": max(datas) if datas else None,
            "naoVerificado": sorted((d.get("naoVerificado") or {}).keys())}


def main():
    cfg = json.loads(os.environ["PREVIA_CFG"])
    arq = cd.DADOS / "camaras" / f"{cd._slug(cfg['cidade'])}.json"
    antes = json.load(open(arq, encoding="utf-8")) if arq.exists() else None
    print(f"== {cfg['cidade']} — ANTES (publicado): {json.dumps(resumo(antes), ensure_ascii=False)}", flush=True)
    try:
        if cfg.get("sistema") == "Quality Sistemas":
            import coletar_quality as cq
            depois = cq.coletar_camara(cfg)
        else:
            depois = cd.coletar_camara_fiorilli(cfg)
        print(f"== {cfg['cidade']} — DEPOIS (fonte proposta): {json.dumps(resumo(depois), ensure_ascii=False)}", flush=True)
    except Exception as e:
        print(f"== {cfg['cidade']} — DEPOIS: {type(e).__name__}: {str(e)[:300]}", flush=True)


if __name__ == "__main__":
    main()
