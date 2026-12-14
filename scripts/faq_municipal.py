"""Cofre Aberto MS — "Perguntas frequentes" no fim das páginas de câmara e de prefeitura, com FAQPage (pedido do dono, 11/12/2026).

Os números saem dos dados do site (TSE, SICONFI, folha do portal, PNCP). Quando falta o dado, a resposta diz
"não verificado" e o motivo — nunca um número estimado.
"""
import html as _h
import re

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


def _e(t):
    return _h.escape(str(t if t is not None else ""), quote=True)


def _brl(v):
    return "R$ " + f"{float(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _mes(ref):
    """'10/2026' → 'outubro de 2026'."""
    m = re.match(r"(\d{1,2})/(\d{4})", ref or "")
    return f"{MESES[int(m.group(1)) - 1]} de {m.group(2)}" if m else (ref or "")


def _tit(n):
    return " ".join(w if w.lower() in ("da", "de", "do", "das", "dos", "e") else w.capitalize() for w in (n or "").lower().split())


def montar(pares):
    """[(pergunta, resposta_texto)] → (html, entidade FAQPage para o JSON-LD)."""
    if not pares:
        return "", None
    html = ("<h2>Perguntas frequentes</h2><div class='faq'>"
            + "".join(f"<details><summary>{_e(p)}</summary><p>{_e(r)}</p></details>" for p, r in pares) + "</div>")
    ld = {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": p, "acceptedAnswer": {"@type": "Answer", "text": r}} for p, r in pares]}
    return html, ld


CSS = (".faq details{border:1px solid var(--border,#2a2f38);border-radius:10px;padding:10px 14px;margin:8px 0;background:var(--card,transparent)}"
       ".faq summary{cursor:pointer;font-weight:600}.faq p{margin:8px 0 2px}")


def camara(nome, cb, n_folha=0, subsidio=None, ref_folha=None, pncp=None, portal_coletado=False):
    """cb: registro de dados/camada_basica.json; subsidio: valor mais comum na folha; pncp: registro de dados/pncp_entes.json."""
    t = (cb or {}).get("tse") or {}
    s = (cb or {}).get("siconfi") or {}
    out = []
    if t.get("vagas"):
        r = f"A Câmara Municipal de {nome} tem {t['vagas']} vereadores, eleitos em 2024 (resultado do TSE)."
        if n_folha and n_folha != t["vagas"]:
            r += f" Na folha mais recente publicada pela câmara aparecem {n_folha}; a diferença pode ser de suplente em exercício ou licença."
        out.append((f"Quantos vereadores tem a Câmara de {nome}?", r))
    if subsidio:
        out.append((f"Quanto ganha um vereador de {nome}?",
                    f"O subsídio mensal de vereador de {nome} é {_brl(subsidio)}, valor mais comum na folha publicada pela câmara"
                    + (f" ({ref_folha.lower()})" if ref_folha else "") + "."))
    else:
        out.append((f"Quanto ganha um vereador de {nome}?",
                    "Não verificado: a folha publicada no portal desta câmara não traz o subsídio dos vereadores nesta coleta."
                    if portal_coletado else
                    "Não verificado: o site ainda não coleta a folha de pagamento do portal desta câmara."))
    a25, a26 = (s.get("ano2025") or {}).get("camara") or {}, s.get("ano2026") or {}
    if a25.get("total"):
        r = f"Em 2025, a Câmara de {nome} teve {_brl(a25['total'])} de despesa liquidada, dos quais {_brl(a25.get('pessoal'))} com pessoal"
        if (a26.get("camara") or {}).get("total"):
            r += f"; em 2026, até {_mes(a26.get('ate'))}, foram {_brl(a26['camara']['total'])}"
        out.append((f"Quanto a Câmara de {nome} gasta por ano?", r + " (declaração do município ao Tesouro Nacional, SICONFI)."))
    else:
        out.append((f"Quanto a Câmara de {nome} gasta por ano?", "Não verificado: o município não entregou os dados ao Tesouro Nacional (SICONFI)."))
    cam = (pncp or {}).get("camara") or {}
    if cam.get("cnpj") and not cam.get("erro"):
        out.append((f"Quantos contratos a Câmara de {nome} publicou?",
                    f"No Portal Nacional de Contratações Públicas (PNCP), a câmara publicou {cam.get('totalContratos') or len(cam.get('contratos') or [])} "
                    f"contratos desde 01/01/2025 (consulta de {(pncp or {}).get('consultadoEm', '')[8:10]}/{(pncp or {}).get('consultadoEm', '')[5:7]})."))
    else:
        out.append((f"Quantos contratos a Câmara de {nome} publicou?",
                    "Não verificado: " + (cam.get("motivo") or cam.get("erro") or "o Portal Nacional de Contratações Públicas (PNCP) ainda não foi consultado para esta câmara") + "."))
    return montar(out)


def prefeitura(nome, cb, salario=None, mes_folha=None, pncp=None):
    t = (cb or {}).get("tse") or {}
    s = (cb or {}).get("siconfi") or {}
    out = []
    p, v = t.get("prefeito") or {}, t.get("vice") or {}
    if p.get("nome"):
        out.append((f"Quem é o prefeito de {nome}?",
                    f"{_tit(p.get('urna') or p.get('nome'))} ({p.get('partido') or 'sem partido'}), eleito em 2024 (TSE); vice: "
                    f"{_tit(v.get('urna') or v.get('nome'))} ({v.get('partido') or 'sem partido'}). É o resultado da eleição, não necessariamente quem está no cargo hoje."))
    if salario:
        out.append((f"Quanto ganha o prefeito de {nome}?",
                    f"{_brl(salario)} brutos por mês na folha de {mes_folha} publicada pela prefeitura."))
    else:
        out.append((f"Quanto ganha o prefeito de {nome}?", "Não verificado: o site ainda não coleta a folha da prefeitura, ou ela não traz o prefeito."))
    a25, a26 = (s.get("ano2025") or {}).get("prefeitura") or {}, s.get("ano2026") or {}
    if a25.get("total"):
        r = f"Em 2025, a Prefeitura de {nome} teve {_brl(a25['total'])} de despesa liquidada, dos quais {_brl(a25.get('pessoal'))} com pessoal"
        if (a26.get("prefeitura") or {}).get("total"):
            r += f"; em 2026, até {_mes(a26.get('ate'))}, foram {_brl(a26['prefeitura']['total'])}"
        out.append((f"Quanto a Prefeitura de {nome} gasta por ano?", r + " (declaração do município ao Tesouro Nacional, SICONFI)."))
    else:
        out.append((f"Quanto a Prefeitura de {nome} gasta por ano?", "Não verificado: o município não entregou os dados ao Tesouro Nacional (SICONFI)."))
    pr = (pncp or {}).get("prefeitura") or {}
    if pr.get("cnpj") and not pr.get("erro") and pr.get("totalContratos") is not None:
        out.append((f"Quantos contratos a Prefeitura de {nome} publicou?",
                    f"No Portal Nacional de Contratações Públicas (PNCP), {pr['totalContratos']} contratos desde 01/01/2025."))
    else:
        out.append((f"Quantos contratos a Prefeitura de {nome} publicou?",
                    "Não verificado: " + (pr.get("erro") or "o Portal Nacional de Contratações Públicas (PNCP) ainda não foi consultado para esta prefeitura") + "."))
    return montar(out)
