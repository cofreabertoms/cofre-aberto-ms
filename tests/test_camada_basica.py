"""Camada básica (10/12/2026): fontes nacionais para todas as câmaras e prefeituras — TSE, SICONFI, limites e PNCP."""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


cb = json.load(open(ROOT / "dados" / "camada_basica.json", encoding="utf-8"))["municipios"]
check(len(cb) == 79, f"camada básica: os 79 municípios ({len(cb)})")
txt = json.dumps(cb, ensure_ascii=False)
check(not re.search(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b", txt), "sem CPF na camada básica")
check(all((v.get("tse") or {}).get("prefeito") for v in cb.values()), "prefeito eleito (TSE) em todos os municípios")
check(sum(1 for v in cb.values() if (v.get("tse") or {}).get("vagas")) >= 78, "vereadores eleitos (TSE) em todas as câmaras")
check(sum(1 for v in cb.values() if (v.get("siconfi") or {}).get("ano2025")) >= 75, "despesa de 2025 (SICONFI) na maioria dos municípios")
cams = [d for d in (ROOT / "camara-municipal").iterdir() if d.is_dir() and d.name != "campo-grande"]  # 26/12/2026: hub da Câmara de CG, não câmara do interior
sem = [d.name for d in cams if "Dados básicos (fontes nacionais)" not in (d / "index.html").read_text(encoding="utf-8")]
check(not sem, f"toda página de câmara tem a camada básica; sem: {sem[:3]}")
idx = (ROOT / "camara-municipal" / "index.html").read_text(encoding="utf-8")
check(re.search(r"\d+ câmaras com dados básicos .*; \d+ com dados detalhados", idx) is not None, "índice das câmaras: 'X com dados básicos; Y com dados detalhados'")
prefs = [d for d in (ROOT / "prefeitura-municipal").iterdir() if d.is_dir()]
check(len(prefs) >= 78, f"uma página por prefeitura do interior ({len(prefs)})")
check("prefeitura-municipal" in (ROOT / ".github" / "site.txt").read_text(encoding="utf-8").split(), "páginas de prefeitura na lista do site publicado")
for d in prefs:
    h = (d / "index.html").read_text(encoding="utf-8")
    if "Dados básicos (fontes nacionais)" not in h:
        check(False, f"{d.name}: sem a camada básica")
    if "fraude" in h.lower():
        check(False, f"{d.name}: palavra proibida")
# 13/12/2026 (decisão do dono, item 1): a coleta guarda TODOS os contratos da prefeitura no PNCP, sem corte de 30;
# enquanto o rodízio não relê a prefeitura, a página declara a lista incompleta em vez de prometer "mais recentes"
sys.path.insert(0, str(ROOT / "scripts"))
import gerar_paginas_prefeituras as gpp  # noqa: E402
from gerar_paginas_municipios import slug as _slug  # noqa: E402
pn = json.load(open(ROOT / "dados" / "pncp_entes.json", encoding="utf-8"))["municipios"]
cortada = next((m for m in pn.values() if ((m.get("prefeitura") or {}).get("totalContratos") or 0)
                > len((m.get("prefeitura") or {}).get("contratos") or []) > 0), None)
if cortada:
    html = gpp.bloco_basico_pref(_slug(cortada["cidade"]))
    check("ainda não passou por esta prefeitura" in html and "não é a lista completa" in html
          and "mais recentes:" not in html, f"{cortada['cidade']}: texto do PNCP declara a coleta incompleta")
inteira = next((m for m in pn.values() if 0 < ((m.get("prefeitura") or {}).get("totalContratos") or 0)
                <= len((m.get("prefeitura") or {}).get("contratos") or [])), None)
if inteira:
    html = gpp.bloco_basico_pref(_slug(inteira["cidade"]))
    check("Todos estão guardados pelo site" in html and "mais recentes:" in html,
          f"{inteira['cidade']}: lista completa do PNCP declarada como completa")

# 13/12/2026 (correção de erro nosso): o texto da base no ICP não diz mais que o PNCP está sem resposta
# (a consulta responde desde 11/12/2026, em rodízio); "não verificado" é só onde falta a leitura
import gerar_icp as gicp  # noqa: E402
avisos_cb = " ".join(gicp.EXTRA["camada-basica"][3])
check("enquanto a consulta dos robôs não responde" not in avisos_cb
      and "consultados em rodízio" in avisos_cb and "não verificado" in avisos_cb,
      "texto da camada-basica no ICP reflete a consulta ao PNCP em rodízio")

# coleta sem corte: bloco_contratos marca completa só com todos os declarados; com erro, preserva a lista anterior
import coletar_pncp_entes as _pe  # noqa: E402
_b = _pe.bloco_contratos("1", [{"assinatura": "2026-01-02"}, {"assinatura": "2026-01-03"}], 2, None)
check(_b["coletaCompleta"] and _b["contratosGravados"] == 2 and _b["contratos"][0]["assinatura"] == "2026-01-03",
      "PNCP: bloco com todos os contratos declarados é coleta completa, dos mais novos para os mais antigos")
_b = _pe.bloco_contratos("1", [], None, "o PNCP não respondeu", {"contratos": [{"assinatura": "2025-01-01"}], "totalContratos": 5})
check(not _b["coletaCompleta"] and len(_b["contratos"]) == 1 and _b["erro"],
      "PNCP: erro na consulta preserva a lista anterior e não passa por completa")
check(_pe.PAGINA == 500, "PNCP: paginação de 500 em 500 (menos pedidos para gravar todos os contratos)")

# 16/12/2026 (decisão do dono de 16/12/2026): licitações da prefeitura no PNCP em rodízio, campo próprio
from datetime import date as _date  # noqa: E402
_hoje = _date(2026, 12, 16)
check(_pe.precisa_ler_contratacoes_pref({}, _hoje), "licitações prefeitura: nunca lida entra no rodízio")
check(_pe.precisa_ler_contratacoes_pref({"contratacoesLidasEm": "2026-12-10"}, _hoje) is False,
      "licitações prefeitura: leitura de 6 dias não relê")
check(_pe.precisa_ler_contratacoes_pref({"contratacoesLidasEm": "2026-12-02"}, _hoje),
      "licitações prefeitura: leitura de 14 dias relê")
check(_pe.precisa_ler_contratacoes_pref({"contratacoesLidasEm": "2026-12-15", "erroContratacoes": "x"}, _hoje),
      "licitações prefeitura: última tentativa com erro relê")
_c = _pe.campos_contratacoes_pref({"contratacoes": [{"publicacao": "2025-01-01"}], "contratacoesLidasEm": "2026-12-01"},
                                  [], "o PNCP não respondeu", _hoje)
check(len(_c["contratacoes"]) == 1 and _c["contratacoesLidasEm"] == "2026-12-01" and _c["erroContratacoes"],
      "licitações prefeitura: erro preserva lista e data anteriores")
_c = _pe.campos_contratacoes_pref({}, [{"publicacao": "2026-01-02"}, {"publicacao": "2026-03-01"}], None, _hoje)
check(_c["contratacoes"][0]["publicacao"] == "2026-03-01" and _c["contratacoesLidasEm"] == "2026-12-16",
      "licitações prefeitura: leitura nova ordena das mais recentes e data a leitura")
_cob = _pe.cobertura_contratacoes_pref({"5003702": {"prefeitura": {"contratacoesLidasEm": "2026-12-16"}},
                                        "5002704": {"prefeitura": {}}, "3550308": {"prefeitura": {"contratacoesLidasEm": "2026-12-16"}}})
check(_cob["lidas"] == 1 and _cob["total"] == 2, "cobertura só conta IBGE de MS (50)")
_html = gpp.bloco_licitacoes_pref({}, {"lidas": 3, "total": 79})
check("Não verificado" in _html and "3 das 79" in _html, "página declara não verificado com cobertura")
_html = gpp.bloco_licitacoes_pref({"contratacoes": [{"publicacao": "2026-12-01", "modalidade": "Pregão eletrônico",
                                                     "objeto": "Merenda", "valorEstimado": 1000, "valorHomologado": 900,
                                                     "link": "https://pncp.gov.br/app/editais/1/2026/1"}],
                                   "contratacoesLidasEm": "2026-12-16", "erroContratacoes": None},
                                  {"lidas": 3, "total": 79})
check("Licitações no PNCP" in _html and "Merenda" in _html and "3 das 79" in _html,
      "página mostra licitações lidas com cobertura")

print(f"\n{'✅' if not erros else '❌'} camada básica: {len(erros)} erro(s)")
sys.exit(1 if erros else 0)
