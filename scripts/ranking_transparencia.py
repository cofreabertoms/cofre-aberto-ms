#!/usr/bin/env python3
"""Cofre Aberto MS — ranking de transparência das câmaras e prefeituras de MS.

Prévia pedida pelo dono em 16/12/2026 (item 4) e aprovada pelo dono em 16/12/2026 para todas as páginas. Segue a regra do
ranking das cidades: critério separado, sem nota única somando tudo. Duas listas independentes por tipo de órgão:

1. Itens publicados: quantos dos itens básicos o portal publica (o que a coleta marcou como "não verificado"
   porque o portal não publica ou não respondeu conta como não publicado, com o motivo). Itens:
   - câmara: despesas (empenhos), subsídio dos vereadores, contratos, lista de vereadores e — só quando a câmara
     paga verba indenizatória ou cota a vereador — as notas fiscais dessa verba (câmara que não paga verba não perde
     posição por isso);
   - prefeitura: despesas (empenhos), diárias, folha de pagamento (totais), contratos e subsídio do prefeito e do vice.
2. Dados em dia: há quantos dias está a despesa mais recente publicada (câmara: termômetro da transparência;
   prefeitura: data do empenho mais recente coletado).

Portal fora do ar ou sem resposta vai para o fim das duas listas, com a data. Empate divide a posição.
Ranking é sinal de atenção sobre a transparência do portal, não nota da gestão nem prova de irregularidade.
"""
import json
from datetime import date
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg  # noqa: E402 — datas em Campo Grande

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"

ITENS = {
    "camara": [("despesas", "Despesas (empenhos)"), ("subsidio", "Subsídio dos vereadores"), ("contratos", "Contratos"),
               ("vereadores", "Lista de vereadores"), ("notasFiscais", "Notas fiscais da verba dos vereadores")],
    "prefeitura": [("despesas", "Despesas (empenhos)"), ("diarias", "Diárias"), ("folha", "Folha de pagamento (totais)"),
                   ("contratos", "Contratos"), ("prefeitoVice", "Subsídio do prefeito e do vice")],
}


CARTAO = "flex:1 1 220px;border:1px solid var(--border,#232839);border-radius:12px;padding:12px 14px"
MOTIVO_PADRAO = {"diarias": "o portal não publica diárias de 2026 (a consulta voltou vazia na coleta)",
                 "folha": "o portal não publica a folha de pagamento de 2026 (a consulta voltou vazia ou com erro na coleta)"}


def _j(p, padrao=None):
    try:
        return json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def _dias(iso, hoje):
    try:
        return (hoje - date.fromisoformat(str(iso)[:10])).days
    except ValueError:
        return None


def _linha(tipo, slug, st, hoje, termo):
    arq = _j(DADOS / ("camaras" if tipo == "camara" else "prefeituras") / f"{slug}.json", {}) or {}
    nv = arq.get("naoVerificado") or {}
    nv = nv if isinstance(nv, dict) else {k: "" for k in nv}
    for k in st.get("naoVerificado") or []:
        nv.setdefault(k, "")
    fora = st.get("situacao") not in (None, "no_ar")
    itens = []
    for k, rot in ITENS[tipo]:
        if tipo == "camara" and k == "notasFiscais" and "verbaIndenizatoria" in nv:
            continue  # não paga verba indenizatória a vereador: item não se aplica
        pub = not fora and k not in nv
        motivo = ("portal fora do ar ou sem resposta" if fora else
                  str(nv.get(k) or MOTIVO_PADRAO.get(k, "não publicado no portal na coleta")).replace("não verificado: ", ""))
        itens.append({"item": k, "rotulo": rot, "publica": pub, "motivo": "" if pub else motivo})
    if tipo == "camara":
        t = termo.get(f"Câmara Municipal de {st.get('cidade')}") or {}
        ultimo, dias = t.get("ultimo"), t.get("dias")
    else:
        lst = ((arq.get("despesas") or {}).get("lista") or []) if isinstance(arq.get("despesas"), dict) else []
        ultimo = max((str(x.get("data") or "")[:10] for x in lst if x.get("data")), default=None)
        dias = _dias(ultimo, hoje) if ultimo else None
    return {"slug": slug, "cidade": st.get("cidade"), "sistema": st.get("sistema"), "fora": fora,
            "foraDesde": str(st.get("semRespostaDesde") or "")[:10] or None, "itens": itens,
            "publicados": sum(1 for i in itens if i["publica"]), "aplicaveis": len(itens),
            "ultimo": ultimo, "dias": dias}


def _posicoes(linhas, chave):
    ordem = sorted(linhas, key=chave)
    pos, ant = {}, None
    for n, x in enumerate(ordem, 1):
        k = chave(x)
        if k != ant:
            p, ant = n, k
        pos[x["slug"]] = p
    return pos


def calcular(hoje=None):
    hoje = hoje or _hoje_cg()
    termo = {x["orgao"]: x for x in (_j(DADOS / "termometro.json", {}) or {}).get("orgaos", [])}
    out = {}
    for tipo, arq, chave in (("camara", "camaras_status.json", "camaras"), ("prefeitura", "prefeituras_status.json", "prefeituras")):
        sts = (_j(DADOS / arq, {}) or {}).get(chave) or {}
        ls = [_linha(tipo, sl, st, hoje, termo) for sl, st in sts.items() if sl != "campo-grande"]
        p_itens = _posicoes(ls, lambda x: (x["fora"], -(x["publicados"] / x["aplicaveis"] if x["aplicaveis"] else 0)))
        p_dia = _posicoes(ls, lambda x: (x["fora"] or x["dias"] is None, x["dias"] if x["dias"] is not None else 10 ** 6))
        for x in ls:
            x["posItens"], x["posEmDia"], x["total"] = p_itens[x["slug"]], p_dia[x["slug"]], len(ls)
        out[tipo] = {x["slug"]: x for x in ls}
    return out


_CACHE = {}


def cache():
    """Ranking calculado uma vez por execução do gerador de páginas."""
    if "rk" not in _CACHE:
        _CACHE["rk"] = calcular()
    return _CACHE["rk"]


def bloco_html(tipo, slug, rk=None, esc=lambda t: str(t)):
    rk = rk or cache()
    x = (rk.get(tipo) or {}).get(slug)
    if not x:
        return ""
    orgao = "câmaras" if tipo == "camara" else "prefeituras"
    linhas = "".join(
        f"<tr><td>{esc(i['rotulo'])}</td><td>{'✅ publica' if i['publica'] else '⚠️ não publicado'}</td>"
        f"<td><small>{esc(i['motivo']) or '—'}</small></td></tr>" for i in x["itens"])
    if x["fora"]:
        dia = f"portal fora do ar ou sem resposta desde {x['foraDesde'][8:10]}/{x['foraDesde'][5:7]}/{x['foraDesde'][:4]}" if x["foraDesde"] else "portal fora do ar"
    elif x["dias"] is None or not x["ultimo"]:
        dia = "não verificado (sem data de despesa coletada)"
    else:
        u = x["ultimo"]
        dia = f"despesa mais recente publicada em {u[8:10]}/{u[5:7]}/{u[:4]} ({x['dias']} dia{'s' if x['dias'] != 1 else ''})"
    return (f"<h2>Ranking de transparência</h2>"
            f"<div style='display:flex;flex-wrap:wrap;gap:12px;margin:12px 0'>"
            f"<div style='{CARTAO}'><b style='display:block;font-size:1.6rem'>{x['posItens']}º de {x['total']}</b>"
            f"<span>em itens publicados entre as {orgao} do interior ({x['publicados']} de {x['aplicaveis']})</span></div>"
            f"<div style='{CARTAO}'><b style='display:block;font-size:1.6rem'>{x['posEmDia']}º de {x['total']}</b>"
            f"<span>em dados em dia entre as {orgao} do interior</span></div></div>"
            f"<p>Duas listas separadas, sem nota única: <b>itens publicados</b> conta o que o portal de transparência publica entre os itens "
            f"básicos; <b>dados em dia</b> mede há quanto tempo está a despesa mais recente: {esc(dia)}. Empate divide a posição; portal "
            f"fora do ar vai para o fim.</p>"
            f"<div class='tabela-wrap'><table><thead><tr><th>Item</th><th>No portal</th><th>Motivo</th></tr></thead><tbody>{linhas}</tbody></table></div>"
            f"<p class='aviso'>Sinal de atenção sobre a transparência do portal, medido pela coleta automática do site em "
            f"{_hoje_cg().strftime('%d/%m/%Y')} — não é nota da gestão nem prova de irregularidade. Se o órgão publica e o site não "
            f"captou, <a href='/metodologia.html'>avise-nos</a>. O que não está publicado pode ser pedido pela Lei de Acesso à Informação. "
            f"<a href='/ranking-das-cidades-ms/#transparencia'>Ver o ranking completo →</a></p>")


if __name__ == "__main__":
    rk = calcular()
    for tipo in rk:
        ls = sorted(rk[tipo].values(), key=lambda x: (x["posItens"], x["posEmDia"]))
        print(tipo, len(ls), "· topo:", [(x["cidade"], x["publicados"], x["aplicaveis"], x["dias"]) for x in ls[:3]],
              "· fim:", [(x["cidade"], x["publicados"], x["fora"]) for x in ls[-3:]])
