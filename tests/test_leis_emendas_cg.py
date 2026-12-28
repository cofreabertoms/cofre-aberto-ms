#!/usr/bin/env python3
"""Busca semanal de leis novas das emendas dos vereadores de CG no DIOGRANDE (aprovada pelo dono em 27/12/2026).
Sem rede: páginas de diário sintéticas no formato real (DIOGRANDE n. 8.557, 03/12/2026)."""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import coletar_leis_emendas_cg as L  # noqa: E402
import yaml  # noqa: E402

erros, oks = [], 0


def ok(c, m):
    global oks
    oks += 1 if c else 0
    if not c:
        erros.append(m)


P1 = ("LEI n. 7.709, DE 02 DE DEZEMBRO DE 2026. Altera item do Anexo II da Lei n. 7.411, de 28 de maio de 2025. Faço saber que...\n"
      "LEI n. 7.710, DE 02 DE DEZEMBRO DE 2026. Altera e acrescenta itens ao Anexo “Das Emendas Parlamentares Impositivas” da Lei n. "
      "7.565, de 29 de dezembro de 2025. Faço saber que a Câmara Municipal aprovou... Lei n. 7.565, de 29 de dezembro de 2025, passando...")
P2 = "LEI n. 7.712, DE 02 DE DEZEMBRO DE 2026. Denomina “Bosque” o logradouro público. Faço saber..."
P3 = ("LEI n. 7.713, DE 02 DE DEZEMBRO DE 2026. Altera itens do Anexo “Das Emendas Parlamentares Impositivas” da Lei n. 7.367, de 30 de "
      "dezembro de 2024. Faço saber que... CPF 123.456.789-09\n"
      "LEI n. 7.714, DE 02 DE DEZEMBRO DE 2027. Institui a Semana Municipal de Incentivo à Agroecologia.")
conh = {"7.565", "7.367", "7.710"}
t = L.trechos_de_lei([P1, P2, P3])
nums = [n for n, *_ in t]
ok(nums == ["7.709", "7.710", "7.712", "7.713", "7.714"], f"cabeçalhos lidos: {nums} (citação 'Lei n.' no texto não é cabeçalho)")
tr = {n: x for n, a, p, x in t}
ok(L.avaliar(tr["7.712"], conh) is None, "a lei de logradouro herdou o texto da lei seguinte (página 3)")
ok(L.avaliar(tr["7.713"], conh) and "7.367" in L.avaliar(tr["7.713"], conh), "lei que altera as emendas da LOA 2025 não foi achada")
ok(L.avaliar(tr["7.709"], conh) is None and L.avaliar(tr["7.714"], conh) is None, "lei sem relação com a LOA virou aviso")
ok(L.ementa(tr["7.713"]).endswith("2024.") and "Faço saber" not in L.ementa(tr["7.713"]), "ementa com o corpo da lei")

baixados = []
pdfs = {10673: [P1, P2, P3], 10674: None}
r = L.buscar({"edicoesLidas": [10600], "avisos": []},
             [{"codigo": 10600, "numero": 8500}, {"codigo": 10673, "numero": 8557, "data": "2026-12-03", "url": "https://x/e.pdf"},
              {"codigo": 10674, "numero": 8558}],
             lambda c: baixados.append(c) or pdfs.get(c), lambda p: p, conh, pausa=0)
ok(baixados == [10673, 10674], f"edição já lida foi baixada de novo: {baixados}")
av = {a["lei"]: a for a in r["avisos"]}
ok(set(av) == {"7.713"}, f"avisos: {sorted(av)} (7.710 já aplicada não volta)")
a = av.get("7.713") or {}
ok(a.get("situacao", "").startswith("nova — não aplicada") and a.get("link") == "https://x/e.pdf#page=3" and a.get("edicao") == 8557,
   f"aviso incompleto: {a}")
ok(a.get("prioridade") == "altera emendas" and L.prioridade("LEI n. 7.705, DE 16 DE NOVEMBRO DE 2026. Autoriza a abertura de crédito adicional") .startswith("cita a LOA"),
   "prioridade do aviso errada")
ok("123.456.789" not in json.dumps(r, ensure_ascii=False), "CPF do diário entrou no aviso")
ok(10673 in r["edicoesLidas"] and 10674 not in r["edicoesLidas"], "edição com download vazio contou como lida")
r2 = L.buscar(r, [{"codigo": 10673, "numero": 8557}], lambda c: pdfs.get(c), lambda p: p, conh, pausa=0)
ok(r2["avisos"] == r["avisos"], "aviso duplicado na busca seguinte")

wf = yaml.safe_load(open(ROOT / ".github/workflows/atualizar.yml", encoding="utf-8"))
passos = wf["jobs"]["coletar_contratos_cg"]["steps"]
pl = [s for s in passos if "coletar_leis_emendas_cg.py" in (s.get("run") or "")]
ok(len(pl) == 1 and 'passo_fonte.py "Leis novas das emendas de CG" 8' in pl[0]["run"], "passo semanal fora da coleta ou sem limite próprio")
pac = " ".join(s.get("run") or "" for s in passos if "artefato_dados.py empacotar" in (s.get("run") or ""))
ok("config/leis_emendas_cg.json" in pac, "aviso interno não vai no artefato do job")
ok("config/leis_emendas_cg.json" in (ROOT / ".github/publicar.txt").read_text(encoding="utf-8").split(), "aviso interno não é gravado no main")
site = (ROOT / ".github/site.txt").read_text(encoding="utf-8").split()
ok("config" not in site and "config/leis_emendas_cg.json" not in site, "aviso interno iria para o site")

if erros:
    print("\n".join("❌ " + e for e in erros)); print(f"❌ leis novas das emendas de CG: {oks} OK · {len(erros)} erro(s)"); sys.exit(1)
print(f"✅ leis novas das emendas de CG: {oks} checagens OK")
