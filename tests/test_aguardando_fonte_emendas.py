#!/usr/bin/env python3
"""Emendas — pagamento ausente na fonte de conferência = "não verificado — aguardando a fonte" (aprovado pelo dono em 28/12/2026).

30 dias contados do 1º registro do pagamento nas conferências, com teto de 60 dias após o fim do mês do pagamento; depois,
divergência. Não conta como conferido nem como divergência e fica visível no ICP. Valor diferente (não ausente) é divergência."""
import json
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import validar_fontes as vf  # noqa: E402

erros = []
ok = lambda c, m: c or erros.append(m)
hist = [{"base": "emendas", "em": "2026-12-17T09:44:29", "divergentes": [{"item": "E1|123|12/2026"}]}]
aus = {"item": "E1|123|12/2026", "site": 100.0, "fonte": 0.0, "diferenca": 100.0}
dif = {"item": "E2|456|12/2026", "site": 100.0, "fonte": 90.0, "diferenca": 10.0}
r, a = vf.aguardando_fonte_emendas([aus, dif], date(2026, 12, 28), hist)
ok(len(a) == 1 and a[0]["item"] == "E1|123|12/2026" and a[0]["prazo"] == "2027-01-16", "ausente na API dentro de 30 dias = aguardando")
ok(r == [dif], "valor diferente continua divergência")
r, a = vf.aguardando_fonte_emendas([aus], date(2027, 1, 17), hist)
ok(not a and r == [aus], "depois de 30 dias da 1ª vista vira divergência")
# teto: 60 dias após o fim do mês do pagamento, mesmo que a 1ª vista seja tardia
hist2 = [{"base": "emendas", "em": "2027-02-20T08:00:00", "divergentes": [{"item": "E3|9|12/2026"}]}]
a3 = {"item": "E3|9|12/2026", "site": 5.0, "fonte": 0.0}
r, a = vf.aguardando_fonte_emendas([a3], date(2027, 3, 1), hist2)
ok(a and a[0]["prazo"] == "2027-03-01", "teto de 60 dias após o fim do mês")
r, a = vf.aguardando_fonte_emendas([a3], date(2027, 3, 2), hist2)
ok(not a, "passou o teto: divergência")
res = vf.aplicar_aguardando_emendas({"resultado": "diverge", "divergentes": [aus], "comparados": [aus, {"item": "ok", "diferenca": 0}],
                                     "conferidos": 2, "idsConferidos": ["E1|123|12/2026", "ok"]}, date(2026, 12, 28), hist)
ok(res["resultado"] == "confere" and res["conferidos"] == 1 and "E1|123|12/2026" not in res["idsConferidos"]
   and len(res["aguardandoFonte"]) == 1, "não conta como conferido nem como divergência")
# 30/12/2026: pagamento em aberto volta à conferência todo dia até bater (o rodízio o mandava ao fim da fila)
_hj = vf._hoje_cg().isoformat()
_lin = [{"base": "emendas", "em": _hj + "T01:00:00", "aguardandoFonte": [{"item": "E9|1|12/2026"}], "divergentes": [{"item": "E8|2|11/2026"}], "comparados": []},
        {"base": "emendas", "em": _hj + "T02:00:00", "comparados": [{"item": "E8|2|11/2026", "diferenca": 0}], "divergentes": []}]
ok(vf._emendas_em_aberto(linhas=_lin) == {"E9"}, "pendência em aberto não volta à conferência ou resolvida continua")
ok("_emendas_em_aberto()" in (RAIZ / "scripts" / "validar_fontes.py").read_text(encoding="utf-8"), "seleção das emendas sem as pendências em aberto")
# no ICP publicado: Iguatemi visível como aguardando a fonte enquanto valer o prazo
icp = json.loads((RAIZ / "dados" / "icp.json").read_text(encoding="utf-8"))["bases"]["emendas"]
# 31/12/2026: Iguatemi era erro nosso de paginação (conferida com a lista lida até o fim) — não pode mais aparecer como aguardando
ok(not any("202650410003" in p for p in icp.get("pendencias") or []), "Iguatemi (erro nosso de paginação, resolvido em 31/12/2026) fora das pendências do ICP")
doc = (RAIZ / "ICP_DOCUMENTACAO.md").read_text(encoding="utf-8")
ok("aguardando a fonte" in doc and "28/12/2026" in doc, "regra registrada na seção 3.0")
if erros:
    print("❌ aguardando a fonte (Emendas):", *erros, sep="\n  - ")
    sys.exit(1)
print("✅ aguardando a fonte (Emendas): 10 checagens OK")
