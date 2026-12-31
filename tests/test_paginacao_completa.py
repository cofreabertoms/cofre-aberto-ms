#!/usr/bin/env python3
"""Paginação lida até o fim (31/12/2026; simulado, sem rede). Erro nosso achado nas Emendas (a conferência parava na
página 39): a mesma regra vale para as outras rotinas com teto de páginas — lista maior que o teto fica "não verificado",
nunca vira valor zero nem "não achado". Obras do Estado (conferência) e primeiro escalão da Prefeitura de CG (coleta)."""
import sys, types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import validar_fontes as vf  # noqa: E402

oks, erros = [], []
check = lambda c, m: (oks if c else erros).append(m)

# ---- Obras: a obra do site está numa página além do teto → não verificado, não "não achada"
obra = {"numero": "1/2026", "processo": "P1", "orgao": "AGESUL", "cnpj": "11222333000181", "fornecedor": "CONSTRUTORA X",
        "valor": 100.0, "situacao": "Em andamento", "inicio": "2026-01-01", "fim": "2026-12-31", "executado": 50,
        "diasAditados": 0, "diasParalisados": 0}


def api_fake(paginas, alvo):
    def api(rota, params):
        p = params["pageno"]
        x = {"numeroContrato": f"N{p}", "numeroProcesso": f"P{p}", "orgao": "AGESUL", "cnpjCpf": "11222333000181", "nome": "OUTRA",
             "valorAtualContrato": 1.0, "situacao": "x"}
        if p == alvo:
            x = {"numeroContrato": "1/2026", "numeroProcesso": "P1", "orgao": "AGESUL", "cnpjCpf": "11222333000181", "nome": "CONSTRUTORA X",
                 "valorAtualContrato": 100.0, "situacao": "Em andamento", "inicioObra": "2026-01-01", "fimObra": "2026-12-31",
                 "percentualExecutado": 50, "diasAditados": 0, "diasParalisados": 0}
        return {"data": [x], "pagination": {"has_next": p < paginas}}
    return api


g = types.ModuleType("coletar_governo_ms")
sys.modules["coletar_governo_ms"] = g
vf.J = lambda n: {"obras": [obra], "coleta": "2026-12-31"} if n == "obras.json" else {}
vf.com_hashes = lambda res, base, ok: res
g.api = api_fake(10, 7)
r = vf.v_obras()
check(not r.get("naoAchadosNaFonte") and r["resultado"] == "confere", f"obra na página 7 de 10: achada e confere ({r['resultado']})")
g.api = api_fake(vf.MAX_PAGINAS_OBRAS + 5, vf.MAX_PAGINAS_OBRAS + 2)
r = vf.v_obras()
check(not r.get("naoAchadosNaFonte") and r["resultado"] != "diverge", f"lista acima do teto: não verificado, nunca 'não achada' ({r['resultado']})")

# ---- primeiro escalão da Prefeitura de CG: lista de um cargo acima do teto → competência não verificada
import coletar_primeiro_escalao_cg as pe  # noqa: E402
pe._consulta = lambda sessao, cargo, ano, mes, pagina=1: pagina
pe._linhas_lista = lambda pagina: [{"nome": f"N{pagina}-{i}", "cargo": "SECRETARIO MUNICIPAL", "orgao": "X", "_ficha": "u"} for i in range(15)]
pe._eh_agente = lambda c: True
out = pe.coletar(sessao=types.SimpleNamespace(get=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("não deveria ler fichas"))))
tent = out.get("tentativas") or []
check(tent and all("não verificado" in str(t.get("motivo", "")) for t in tent if "erro" not in t) and not out.get("itens"),
      f"primeiro escalão: lista acima do teto não é tratada como completa ({tent[:2]})")

src = (ROOT / "scripts/validar_fontes.py").read_text(encoding="utf-8") + (ROOT / "scripts/diagnostico_municipios.py").read_text(encoding="utf-8")
check("range(1, 40)" not in src and "range(1, 20):\n            j = vf._cgu" not in src, "os tetos antigos de páginas não voltam")

for x in oks:
    print("✓", x)
for x in erros:
    print("✗", x)
print(f"{len(oks)} ok, {len(erros)} falha(s)")
sys.exit(1 if erros else 0)
