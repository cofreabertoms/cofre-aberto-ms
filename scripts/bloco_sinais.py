"""Cofre Aberto MS — selo e cartões de sinais de atenção por parlamentar (15/12/2026).

Fonte única: dados/auditoria.json (gerar_auditoria.py). O selo aparece nas listas
de cada Casa e o bloco com todos os sinais, na página individual. Texto e visual
nossos. Sinal de atenção não é acusação: cada cartão traz a regra, o valor, a
empresa, o link do detalhe na Auditoria e a explicação inocente possível.
"""
import html as _h
import json
from pathlib import Path

DADOS = Path(__file__).resolve().parent.parent / "dados"
_S = None

INOCENTE = {
    "endereco_comum": "Pode ser o mesmo escritório de contabilidade, coworking ou grupo empresarial legítimo.",
    "cliente_unico": "Pode ser um prestador pequeno ou especializado que atende poucos clientes.",
    "empresa_nova": "Empresa nova pode ser legítima; a data de abertura, sozinha, não indica irregularidade.",
    "socio_doador": "Doar para campanha é permitido e não impede a empresa de receber do poder público.",
    "fornecedor_campanha": "Quem trabalhou na campanha pode ser contratado depois, dentro das regras da cota.",
    "gasto_acima_colegas": "A rotina do mandato pode exigir mais desse gasto; a comparação é com a mediana dos colegas.",
    "fornecedor_concentrado": "Concentrar não é proibido: passagens aéreas, advocacia e assessoria costumam ficar com um prestador só.",
    "atividade_incompativel": "A empresa pode ter atividade secundária ou ter atualizado o cadastro depois do serviço.",
    "empresa_sancionada": "Pode haver decisão judicial suspendendo a punição; confira no Portal da Transparência.",
    "sancionada_outro_ente": "A punição pode valer só para o órgão que a aplicou, não para quem pagou aqui.",
    "capital_baixo": "Capital social baixo é comum em empresas de serviço e não mede a capacidade de entregar.",
    "mei_acima_limite": "O limite é anual e o desenquadramento pode já estar em curso na Receita.",
    "situacao_irregular": "A situação cadastral pode ter sido regularizada depois da consulta.",
    "socio_parlamentar": "Parlamentar pode ter empresa; o que merece transparência é ela receber dinheiro público.",
    "servidor_socio": "Servidor pode ter empresa fora do horário e do órgão em que trabalha, conforme o estatuto.",
    "servidor_socio_pagador": "Pode haver autorização ou afastamento; o vínculo com o próprio órgão pagador pede esclarecimento.",
}
INOCENTE_PADRAO = "Pode haver explicação legítima; o sinal indica onde vale pedir esclarecimento, não uma conclusão."
# Ressalva do Ato 028 (15/12/2026): só no cartão do vereador de CG, cuja faixa já é mais alta (50%).
RESSALVA_ATO_028 = ("Ressalva do Ato 028: essa verba da Câmara de Campo Grande é assessoria técnica por desenho, "
                    "e um escritório só pode concentrar essa parte sem que isso, por si, indique problema.")


def inocente(s):
    """Explicação inocente do cartão; concentração de vereador ganha a ressalva do Ato 028."""
    txt = INOCENTE.get(s.get("teste"), INOCENTE_PADRAO)
    if s.get("teste") == "fornecedor_concentrado" and s.get("grupo") == "vereador":
        txt += " " + RESSALVA_ATO_028
    return txt


def e(t):
    return _h.escape(str(t if t is not None else ""), quote=True)


def brl(v):
    return "R$ " + f"{float(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _carregar():
    global _S
    if _S is None:
        try:
            _S = json.load(open(DADOS / "auditoria.json", encoding="utf-8")).get("sinais", [])
        except (OSError, ValueError):
            _S = []
    return _S


def do_parlamentar(nome):
    return [s for s in _carregar() if s.get("quem") == nome]


def selo(nome):
    """Selo curto para as listas: 'N sinais de atenção', com destaque se houver forte."""
    ss = do_parlamentar(nome)
    if not ss:
        return ""
    fortes = sum(1 for s in ss if s.get("nivel") == "forte")
    rotulo = f"{len(ss)} {'sinal' if len(ss) == 1 else 'sinais'} de atenção"
    if fortes:
        rotulo += f" ({fortes} forte{'s' if fortes > 1 else ''})"
    cor = "#ff7a7a" if fortes else "#f5c842"
    return (f" <span class='selo-sinais' title='Sinais da auditoria automática — sinal de atenção não é acusação' "
            f"style='display:inline-block;border:1px solid {cor}66;color:{cor};border-radius:99px;padding:0 8px;"
            f"font-size:.72rem;font-weight:600;white-space:nowrap'>⚠ {e(rotulo)}</span>")


def bloco(nome):
    """Bloco 'Sinais de atenção' da página individual, com todos os sinais do parlamentar."""
    ss = sorted(do_parlamentar(nome), key=lambda s: (s.get("nivel") != "forte", -(s.get("valor") or 0)))
    if not ss:
        return ""
    cartoes = []
    for s in ss:
        forte = s.get("nivel") == "forte"
        cor = "#ff7a7a" if forte else "#f5c842"
        empresa = s.get("empresa") or ""
        if empresa and s.get("paginaEmpresa"):
            empresa = f"<a href='{e(s['paginaEmpresa'])}'>{e(empresa)}</a>"
        elif empresa:
            empresa = e(empresa)
        cartoes.append(
            f"<div class='cartao-sinal' style='border:1px solid var(--border);border-left:3px solid {cor};"
            f"border-radius:10px;padding:12px 14px;background:var(--surface)'>"
            f"<div style='font-size:.68rem;text-transform:uppercase;letter-spacing:.05em;color:{cor};font-weight:700'>"
            f"{'Sinal forte' if forte else 'Sinal médio'} · {e(s.get('rotulo') or s.get('teste') or '')}</div>"
            f"<div style='font-weight:600;margin:4px 0'>{e(s.get('titulo') or '')}</div>"
            f"<p style='margin:0 0 6px;font-size:.86rem'>{e(s.get('descricao') or '')}</p>"
            f"<p style='margin:0;font-size:.82rem'>"
            + (f"Empresa: {empresa} · " if empresa else "")
            + (f"Valor envolvido: <b>{brl(s.get('valor'))}</b> · " if s.get("valor") else "")
            + f"<a href='/cofre-aberto-ms.html#aba=auditoria&amp;sinal={e(s.get('id'))}'>Ver o detalhe na Auditoria →</a></p>"
            f"<p style='margin:6px 0 0;font-size:.8rem;color:var(--ink-caption)'>Explicação inocente possível: "
            f"{e(inocente(s))}</p></div>")
    return (f"<h2 id='sinais'>Sinais de atenção ({len(ss)})</h2>"
            f"<p class='aviso'><b>Sinal de atenção não é acusação.</b> São cruzamentos automáticos da auditoria do Cofre "
            f"sobre dados públicos (notas da cota, Receita, TSE, sanções). Cada cartão mostra a regra, o valor e onde "
            f"conferir; a entrega de cada serviço não foi verificada.</p>"
            f"<div style='display:grid;gap:10px;margin-top:10px'>{''.join(cartoes)}</div>")
