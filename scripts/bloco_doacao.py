"""Cofre Aberto MS — bloco "Doação de campanha × pagamento" (aprovado pelo dono em 10/12/2026).

Fonte única: os sinais de atenção socio_doador e doador_executivo de dados/auditoria.json (gerar_auditoria.py), que já
trazem o campo "doacao". Regra do site todo: o nome de quem doou (pessoa física) nunca aparece; o texto é
"Sócio(a) da empresa X doou R$ Y à campanha de Z em <ano>", com link para a consulta do TSE e para os pagamentos.
Usado nas páginas da empresa (completa e leve), do parlamentar e do Governo de MS.
"""
import html as _h
import json
from pathlib import Path

DADOS = Path(__file__).resolve().parent.parent / "dados"
TESTES = ("socio_doador", "doador_executivo")
AVISO = ("<p class='aviso'><b>Sinal de atenção não é acusação.</b> Doar para campanha é permitido e não impede a empresa de receber "
         "do poder público; a ligação entre a doação e o pagamento merece transparência. Fontes: prestação de contas de campanha (TSE) "
         "e quadro de sócios (Receita Federal). O nome de quem doou (pessoa física) não é mostrado.</p>")
_S = None


def e(t):
    return _h.escape(str(t if t is not None else ""), quote=True)


def brl(v):
    return "R$ " + f"{float(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def sinais():
    global _S
    if _S is None:
        try:
            _S = [s for s in json.load(open(DADOS / "auditoria.json", encoding="utf-8")).get("sinais", [])
                  if s.get("teste") in TESTES and s.get("doacao")]
        except (OSError, ValueError):
            _S = []
    return _S


def da_empresa(raiz):
    return [s for s in sinais() if (s.get("cnpj") or "")[:8] == raiz]


def do_politico(nome):
    return [s for s in sinais() if s.get("teste") == "socio_doador" and s.get("quem") == nome]


def do_executivo(pagador):
    return [s for s in sinais() if s.get("teste") == "doador_executivo" and s.get("quem") == pagador]


def bloco(lista, contexto):
    """contexto: "empresa" (link para os pagamentos do pagador) ou "politico" (link para a página da empresa)."""
    if not lista:
        return ""
    itens = []
    for s in sorted(lista, key=lambda s: -(s["doacao"].get("valor") or 0)):
        d = s["doacao"]
        cargo = f" ({d['cargo']})" if d.get("cargo") else ""
        raiz = (s.get("cnpj") or "")[:8]
        if contexto == "empresa":
            link = s.get("link") or ""
            pag = link if link.startswith("/") else f"/cofre-aberto-ms.html{link}"
            rot = "Pagamentos de quem pagou a empresa"
        else:
            pag, rot = s.get("paginaEmpresa") or f"/empresa/{raiz}/", "Pagamentos à empresa"
        itens.append(f"<li style='margin-bottom:8px'>Sócio(a) da empresa {e(d['empresa'])} doou {brl(d['valor'])} à campanha de "
                     f"{e(d['candidato'])}{e(cargo)} em {e(d['ano'])}. {e(d.get('pagamento') or '')} "
                     f"<a href='{e(s.get('linkTse'))}' rel='noopener'>Consulta no TSE</a> · <a href='{e(pag)}'>{rot}</a> · "
                     f"<a href='/cofre-aberto-ms.html#aba=auditoria&amp;sinal={e(s['id'])}'>Ver na Auditoria</a></li>")
    return "<h2>Doação de campanha × pagamento</h2>" + AVISO + "<ul style='padding-left:20px'>" + "".join(itens) + "</ul>"
