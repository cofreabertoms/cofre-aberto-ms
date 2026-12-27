#!/usr/bin/env python3
"""Pago das emendas impositivas da LOA 2026 dos vereadores de CG (aprovado pelo dono em 26/12/2026, com o texto do dono).

Lê `dados/emendas_vereadores_cg_pagas.json` (scripts/coletar_emendas_pagas_cg.py): uma emenda tem empenho localizado quando o
histórico do empenho, na página oficial do SIG-Transparência da Prefeitura, cita o número da emenda e a Lei nº 7.565/2025
(LOA 2026). As demais ficam "ainda sem empenho localizado" — o texto não diz "não pago", porque emendas costumam ser empenhadas
e pagas no fim do ano ou no ano seguinte (decisão do dono de 26/12/2026). Empenhado, liquidado e pago vêm da página de cada
empenho."""
import json
from functools import lru_cache
from pathlib import Path

import bloco_emendas_vereadores as bev

ROOT = Path(__file__).resolve().parent.parent
SEM = "ainda sem empenho localizado"


@lru_cache(maxsize=1)
def dados():
    try:
        return json.loads((ROOT / "dados" / "emendas_vereadores_cg_pagas.json").read_text(encoding="utf-8"))
    except Exception:
        return {"itens": {}}


def _br(iso):
    iso = str(iso or "")
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if len(iso) >= 10 else iso


def data_curta():
    iso = str(dados().get("dataDosDados") or "")
    return f"{iso[8:10]}/{iso[5:7]}" if len(iso) >= 10 else iso


def item(numero):
    return (dados().get("itens") or {}).get(str(numero)) or {}


def localizada(numero):
    return item(numero).get("status") == "confere"


def contas(nome):
    """(itens do vereador, itens com empenho localizado, totais empenhado/liquidado/pago desses)."""
    its = bev.do_vereador(nome)
    cas = [(i, item(i["numero"])) for i in its if localizada(i["numero"])]
    tot = {k: round(sum(p[k] for _, p in cas), 2) for k in ("empenhado", "liquidado", "pago")}
    return its, cas, tot


def totais_gerais():
    its = (bev.dados().get("itens") or [])
    cas = [item(i["numero"]) for i in its if localizada(i["numero"])]
    return len(its), len(cas), round(sum(p["pago"] for p in cas), 2), round(sum(p["empenhado"] for p in cas), 2)


def resumo_cartao(nome):
    """Cartão do vereador: "R$ Y (X de N emendas)"; sem nenhum empenho localizado, diz isso (não "R$ 0")."""
    its, cas, tot = contas(nome)
    if not its or not dados().get("itens"):
        return "<span class='nv'>não verificado</span>"
    if not cas:
        return f"{SEM} <small>(0 de {len(its)} emendas)</small>"
    return f"{bev.brl(tot['pago'])} <small>({len(cas)} de {len(its)} emendas)</small>"


def frase(nome):
    """Frase do dono (26/12/2026): "Até DD/MM, X das N emendas de 2026 têm empenho que cita a emenda (R$ Y pagos); as demais ainda sem
    empenho localizado." """
    its, cas, tot = contas(nome)
    if not its:
        return ""
    if not cas:
        return (f"Até {data_curta()}, nenhuma das {len(its)} emendas de 2026 tem empenho localizado que cite a emenda; todas ainda sem empenho "
                "localizado.")
    um = len(cas) == 1
    return (f"Até {data_curta()}, {len(cas)} {'da' if um else 'das'} {len(its)} emendas de 2026 {'tem' if um else 'têm'} empenho que cita a emenda "
            f"({bev.brl(tot['pago'])} pagos); as demais ainda sem empenho localizado.")


def celula(r, esc):
    """Coluna "Pago" de uma emenda."""
    p = item(r.get("numero"))
    if not dados().get("itens"):
        return "não verificado"
    if p.get("status") != "confere":
        return SEM
    emp = " ".join(f"<a href='{esc(x['url'])}'>{esc(x['empenho'])}</a>" for x in p["empenhos"])
    return (f"<strong>{bev.brl(p['pago'])}</strong><br><small>empenhado {bev.brl(p['empenhado'])} · liquidado {bev.brl(p['liquidado'])} · "
            f"empenho {emp}</small>")


def metodo(esc):
    """Como ler o pago: regra, época de pagamento das emendas e o que a varredura achou."""
    d = dados(); v = d.get("varredura") or {}; pl = v.get("porLei") or {}
    if not d.get("itens"):
        return "<p class='aviso'>Pagamento de cada emenda: <span class='nv'>não verificado</span>.</p>"
    anteriores = pl.get("2025", 0) + pl.get("2024", 0)
    return (f"<p class='aviso'><strong>Como ler o pago:</strong> uma emenda só aparece com pago quando o histórico do empenho, na página oficial "
            "da Prefeitura, cita o número da emenda e a Lei nº 7.565/2025 (LOA 2026). Emendas impositivas costumam ser empenhadas e pagas no fim do "
            f"ano ou no ano seguinte: dos {v.get('empenhosFonteEmendasImpositivas', 0)} empenhos de 2026 pagos com recursos de emendas impositivas, "
            f"{anteriores} são de emendas das LOAs 2025 e 2024 (legislatura anterior), {pl.get('2026', 0)} da LOA 2026 e {pl.get('sem lei', 0)} "
            "compras sem lei nem número da emenda no histórico (não atribuídas a nenhuma emenda). "
            + (f"Em {esc(_br(v.get('subvencoesLidasEm')))} também foram lidas {v['subvencoesLidas']} subvenções e auxílios de 2026 às entidades "
               "citadas nas emendas; nenhuma cita emenda da LOA 2026 municipal. " if v.get("subvencoesLidas") else "")
            + f"Varredura de {esc(_br(d.get('dataDosDados')))} no <a href='https://sig-transparencia.campogrande.ms.gov.br/despesas/consulta'>"
            "SIG-Transparência da Prefeitura de Campo Grande</a>.</p>")
