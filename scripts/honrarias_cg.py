#!/usr/bin/env python3
"""Honrarias dos vereadores de Campo Grande — só exibição, sem ponto no ranking (decisão do dono de 25/12/2026; contagem
pedida pelo dono em 26/12/2026).

Conta, por vereador, os projetos de lei de 2025 e 2026 que o ranking de atividade já separa como homenagem (honraria,
medalha, denominação de logradouro/próprio e data comemorativa) em `dados/atividade_vereadores_cg.json` → `projeto_itens`
(classe diferente de "conta"). Cada coautor recebe o projeto, como no ranking. A ementa não é mostrada (pode citar pessoa
homenageada); fica o número do projeto, o tipo, o ano, a conferência e o link da ata. Títulos de cidadão e outras honrarias
por decreto legislativo e as moções não estão nessa base: ficam "não verificado"."""
import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIPOS = {"honraria": "honraria", "medalha": "medalha", "denominacao": "denominação", "data comemorativa": "data comemorativa"}
PLURAL = {"honraria": "honrarias", "medalha": "medalhas", "denominacao": "denominações", "data comemorativa": "datas comemorativas"}
APELIDOS = {"Papy (Epaminondas Neto)": "Papy"}  # o mesmo vereador nas atas (juntados em 23/12/2026)
FORA = ("títulos de cidadão e outras honrarias por decreto legislativo e as moções não estão nesta base (não verificado)")


@lru_cache(maxsize=1)
def _por_vereador():
    d = json.loads((ROOT / "dados" / "atividade_vereadores_cg.json").read_text(encoding="utf-8"))
    por = {}
    for i in d.get("projeto_itens") or []:
        if i.get("classe") not in TIPOS or i.get("autoria") != "vereador" or str(i.get("ano")) not in ("2025", "2026"):
            continue
        for a in i.get("autores") or []:
            por.setdefault(APELIDOS.get(a, a), []).append(i)
    for v in por.values():
        v.sort(key=lambda i: (str(i.get("ano")), i.get("projeto")))
    return por


def do_vereador(nome):
    """Lista de projetos de homenagem (2025–2026) do vereador, na ordem do ano e do número."""
    return list(_por_vereador().get(nome, []))


def resumo(nome):
    """Texto curto para o cartão: "6 (5 denominações, 1 data comemorativa)" ou "nenhum"."""
    itens = do_vereador(nome)
    if not itens:
        return "nenhum projeto"
    cont = {}
    for i in itens:
        cont[i["classe"]] = cont.get(i["classe"], 0) + 1
    partes = [f"{n} {PLURAL[c] if n > 1 else TIPOS[c]}" for c, n in sorted(cont.items(), key=lambda kv: -kv[1])]
    return f"{len(itens)} projeto{'s' if len(itens) > 1 else ''} ({', '.join(partes)})"


def bloco(nome, e):
    """Seção da página do vereador: contagem, lista item a item com link da ata e o aviso do que não está na base."""
    itens = do_vereador(nome)
    topo = ("<p><strong>Só exibição:</strong> honraria não conta ponto no ranking. Projetos de lei de 2025 e 2026 que o ranking de "
            "atividade separa como homenagem (honraria, medalha, denominação e data comemorativa), lidos nas atas das sessões; cada "
            "coautor recebe o projeto. A ementa não aparece porque pode citar pessoa homenageada.</p>")
    if not itens:
        return topo + f"<p><strong>Nenhum projeto de homenagem</strong> de {e(nome)} em 2025–2026 nas atas lidas. Os {FORA}.</p>"
    def atas(i):
        return "<br>".join(f"<a href='{e(f['url'])}'>{e(f.get('ata') or 'ata')}</a>" for f in (i.get("fontes") or [])[:2] if f.get("url"))

    lin = "".join(
        f"<tr><td>{e(i['projeto'])}</td><td>{e(TIPOS[i['classe']])}</td><td>{e(str(i['ano']))}</td><td>{e(i.get('conferencia') or '')}</td>"
        f"<td>{atas(i)}</td></tr>" for i in itens)
    return (topo + f"<p><strong>{e(resumo(nome))}</strong> em 2025–2026.</p>"
            "<div class='tabela-wrap'><table><thead><tr><th>Projeto</th><th>Tipo</th><th>Ano</th><th>Conferência</th><th>Fonte (ata)</th></tr></thead>"
            f"<tbody>{lin}</tbody></table></div><p style='font-size:.85rem'>Os {FORA}.</p>")
