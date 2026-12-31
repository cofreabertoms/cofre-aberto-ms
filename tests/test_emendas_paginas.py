#!/usr/bin/env python3
"""Emendas: a conferência lê TODAS as páginas da lista de documentos da emenda na API da CGU (31/12/2026; simulado).
Erro nosso achado com a resposta da CGU ao pedido 00106.029854/2026-37: a leitura parava na página 39 e a emenda
202571060001 tem 735 documentos (49 páginas) — o pagamento à Enzo Caminhões (R$ 508.560,00, 18/11/2026) existia na API.
Lista maior que o teto → "não verificado" com o motivo (nunca R$ 0)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import limite_cgu  # noqa: E402
import validar_fontes as vf  # noqa: E402

oks, erros = [], []
check = lambda c, m: (oks if c else erros).append(m)
E, ENZO = "202571060001", "09137236000149"
PAGINAS = 49


def cgu_com(paginas, alvo_pag):
    def cgu(caminho, params=None):
        if caminho.startswith("emendas/documentos/"):
            p = params["pagina"]
            if p > paginas:
                return []
            lote = [{"codigoDocumento": f"OUTRO{p:03d}{i:02d}", "fase": "Empenho", "data": "01/03/2026"} for i in range(15)]
            if p == alvo_pag:
                lote[3] = {"codigoDocumento": "195011112012026OB001685", "fase": "Pagamento", "data": "18/11/2026"}
            return lote
        return {"data": "18/11/2026", "codigoFavorecido": "09.137.236/0001-49", "ufFavorecido": "MS", "valor": "508.560,00",
                "observacao": "2025NE560702 - TED 988597 - EMENDA 71060001 ATA DA BANCADA"}
    return cgu


vf.J = lambda n: {"ano": 2026, "pagamentosMS": [{"emenda": E, "doc": ENZO, "favorecido": "ENZO CAMINHOES LTDA", "mes": "11/2026",
                                                 "valor": 508560.0}]} if n == "emendas_municipios.json" else {}
vf.ja_conferidos_na_janela = lambda base, dias=30: {}
vf.com_hashes = lambda res, base, ok: res
vf._emendas_em_aberto = lambda *a, **k: set()
limite_cgu.chave = lambda: "x"
item = f"{E}|{ENZO}|11/2026"

vf._cgu = cgu_com(PAGINAS, 45)
r = vf.v_emendas(n_emendas=5)
div = {d["item"] for d in r.get("divergentes") or []}
check(item not in div and item not in (r.get("motivosRegistros") or {}), f"pagamento na página 45 de 49: lido e confere ({r.get('motivosRegistros')})")

vf._cgu = cgu_com(vf.MAX_PAGINAS_EMENDA + 5, vf.MAX_PAGINAS_EMENDA + 3)
r = vf.v_emendas(n_emendas=5)
mot = (r.get("motivosRegistros") or {}).get(item, "")
check(item not in {d["item"] for d in r.get("divergentes") or []} and "passa de" in mot,
      f"lista maior que o teto: não verificado com o motivo, não divergência ({mot})")
def cgu_repete(caminho, params=None):   # API que devolve sempre a mesma página (não termina sozinha)
    if caminho.startswith("emendas/documentos/"):
        return [{"codigoDocumento": "195011112012026OB001685", "fase": "Pagamento", "data": "18/11/2026"}]
    return cgu_com(1, 1)(caminho, params)


vf._cgu = cgu_repete
r = vf.v_emendas(n_emendas=5)
check(r.get("chamadasApi", 99) <= 3 and item not in {d["item"] for d in r.get("divergentes") or []},
      f"API que repete a página: para na 2ª página repetida, sem laço sem fim ({r.get('chamadasApi')} chamadas)")
check("range(1, 40)" not in (ROOT / "scripts/validar_fontes.py").read_text(encoding="utf-8"), "o teto antigo de 39 páginas não volta")

for x in oks:
    print("✓", x)
for x in erros:
    print("✗", x)
print(f"{len(oks)} ok, {len(erros)} falha(s)")
sys.exit(1 if erros else 0)
