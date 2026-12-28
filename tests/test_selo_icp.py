#!/usr/bin/env python3
"""Selo do ICP no lugar da nota (exibição aprovada pelo dono em 27/12/2026; regra e cálculo do ICP não mudam).

1. Nenhuma página fora de Sobre → Confiabilidade mostra a nota numérica do ICP (nem o painel fora da aba Confiabilidade).
2. Toda página com dado (endereço com base em config/selo_bases.json e com título) tem o lugar do selo da base certa,
   e o resumo do ICP traz o selo dessa base (tipo, rótulo, motivo e data).
3. A correspondência status → selo é a registrada na seção 3.0 (verde / cinza / vermelho).
"""
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import selo_icp as s  # noqa: E402
import aplicar_selo_icp as a  # noqa: E402

erros = []
ok = lambda c, m: c or erros.append(m)

# 3. correspondência
ok(s.estado({"status": "verificado"})[0] == s.VERDE, "verificado → verde")
ok(s.estado({"status": "verificado_reforcado"})[0] == s.VERDE, "verificado_reforcado → verde")
ok(s.estado({"status": "verificado", "problemasNaFonte": [{"texto": "x"}]})[0] == s.CINZA, "problema na fonte → cinza")
for st in ("parcial", "consistente", "pendente", "falha_coleta", "", None):
    ok(s.estado({"status": st})[0] == s.CINZA, f"{st!r} → cinza")
ok(s.estado({"status": "divergencia"})[0] == s.VERMELHO, "divergencia → vermelho")
ok(set(s.ROTULO.values()) == {"Conferido na fonte", "Conferência parcial", "Divergência com a fonte"}, "rótulos do selo")

# 1. sem nota numérica fora de Confiabilidade
NOTA = re.compile(r"ICP\s*(?:geral\s*)?(?:[:·=]\s*)?\d{1,3}(?:[.,]\d)?\s*(?:/\s*100|pontos)?(?![\d.,/%-])|"
                  r"nota\s+(?:do\s+ICP|de\s+confiabilidade)\s*(?:[:·=]|é|de)?\s*\d{1,3}(?:[.,]\d)?(?![\d.,/%])", re.I)
SEM_TAG = re.compile(r"<script\b.*?</script>|<style\b.*?</style>|<[^>]+>", re.S | re.I)
for f, url in a.paginas(RAIZ):
    m = NOTA.search(SEM_TAG.sub(" ", f.read_text(encoding="utf-8")))
    ok(not m, f"{url}: nota do ICP fora de Confiabilidade ({m.group(0) if m else ''})")
painel = (RAIZ / "cofre-aberto-ms.html").read_text(encoding="utf-8")
barra = painel[painel.find("function montarBarrasFonte"):][:6000]
ok("monit[aba].nota" not in barra and "ICP ${" not in barra, "painel: a barra da fonte mostra a nota do ICP")
ok("monit[aba].selo" in barra, "painel: a barra da fonte não mostra o selo")

# 2. lugar do selo em toda página com dado
prefixos = json.loads((RAIZ / "config" / "selo_bases.json").read_text(encoding="utf-8"))["prefixos"]
icp = json.loads((RAIZ / "dados" / "icp.json").read_text(encoding="utf-8")).get("bases") or {}
resumo = json.loads((RAIZ / "dados" / "icp_resumo.json").read_text(encoding="utf-8")).get("bases") or {}
ok(all(p.startswith("/") for p in prefixos) and all(b in icp for b in set(prefixos.values()) | {"camara", "camaras-ms"}),
   "config/selo_bases.json aponta para base que não existe no ICP")
vcg = a.vereadores_cg(RAIZ)
com = 0
for f, url in a.paginas(RAIZ):
    b = a.base_da_pagina(url, prefixos, vcg)
    if not b:
        continue
    t = f.read_text(encoding="utf-8")
    if "</h1>" not in t:   # redirecionamento (meta refresh) ou página sem conteúdo
        continue
    com += 1
    ok(f'data-selo-base="{b}"' in t and "/selo-icp.js" in t, f"{url}: sem o selo da base {b}")
ok(com > 1000, f"só {com} páginas com selo (esperado mais de 1.000)")
for b in set(prefixos.values()) | {"camara", "camaras-ms"}:
    sl = (resumo.get(b) or {}).get("selo") or {}
    ok(sl.get("tipo") in (s.VERDE, s.CINZA, s.VERMELHO) and sl.get("rotulo") == s.ROTULO.get(sl.get("tipo")) and sl.get("motivo"),
       f"dados/icp_resumo.json: base {b} sem selo completo")
js = (RAIZ / "selo-icp.js").read_text(encoding="utf-8")
ok("selo-icp.js" in (RAIZ / ".github" / "site.txt").read_text(encoding="utf-8").split(), "selo-icp.js fora da lista do site publicado (.github/site.txt)")
ok("icp_resumo.json" in js and ".nota" not in js, "selo-icp.js lê o resumo e não mostra a nota")
ok(not any(f"/confiabilidade/" in u and 'data-selo-base' in f.read_text(encoding="utf-8")
           for f, u in [(p, "/" + p.relative_to(RAIZ).as_posix()) for p in (RAIZ / "confiabilidade").rglob("*.html")]),
   "Confiabilidade não leva selo (lá fica a nota)")

# cartões de compartilhar, posts e stories: selo da base, nunca a nota (aprovado pelo dono em 28/12/2026)
src_c = (RAIZ / "scripts" / "cartoes.py").read_text(encoding="utf-8")
src_p = (RAIZ / "scripts" / "gerar_paginas_parlamentares.py").read_text(encoding="utf-8")
src_i = (RAIZ / "scripts" / "gerar_posts_instagram.py").read_text(encoding="utf-8")
ok("def desenhar_selo" in src_c and "selo_icp=sl" in src_p, "cartão de compartilhar sem o selo da base")
ok(src_i.count("desenhar_selo(") >= 2 and "_selo_icp.selo_base" in src_i, "post/story sem o selo da base")
ok(not re.search(r"\[.nota.\]|get\(.nota.\)", src_c) and "selo_base(" in (RAIZ / "scripts" / "selo_icp.py").read_text(encoding="utf-8")
   and '"nota"' not in json.dumps(s.selo_base("camara") or {}), "cartão ou post usa a nota do ICP")

if erros:
    print(f"❌ selo do ICP: {len(erros)} problema(s)")
    for e in [x for x in erros if "sem o selo da base" not in x][:40] + [x for x in erros if "sem o selo da base" in x][:3]:
        print("  -", e)
    sys.exit(1)
print(f"✅ selo do ICP: {com} páginas com selo, nenhuma nota fora de Confiabilidade")
