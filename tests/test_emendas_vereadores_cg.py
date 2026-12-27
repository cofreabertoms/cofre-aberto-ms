#!/usr/bin/env python3
"""Emendas impositivas dos vereadores de CG: cota fecha, pago não verificado, sem CPF."""
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import bloco_emendas_vereadores as bev  # noqa: E402

d = json.load(open(ROOT / "dados" / "emendas_vereadores_cg.json", encoding="utf-8"))
itens = d["itens"]
assert len(itens) == 322, len(itens)  # 320 do anexo + 105-A e 173-A criadas pela Lei 7.710/2026
assert abs(sum(r["valor"] for r in itens) - d["totalIndicado"]) < 0.01
tot = collections.Counter()
for r in itens:
    tot[r["vereador"]] += r["valor"]
    assert r["pago"] is None and "Não verificado" in r["pagoMotivo"]
    assert r["fonte"]
assert len(tot) == 29, len(tot)
for v, t in tot.items():
    assert 830000 <= t <= 830267.87, (v, t)
saude = sum(r["valor"] for r in itens if "SAUDE" in bev._norm(r.get("area")))
assert saude / d["totalIndicado"] > 0.5, saude
assert d["ano2027"]["status"] == "não verificado"
pc = d["pagoCobertura"]
assert pc["fecharam"] == 0 and pc["de"] == 322
mon = pc["monitoramentoPrefeitura15_12_2026"]["2026"]["municipalImpositiva"]
assert mon["linhas"] == 118 and mon["codigos"] == 26, mon
assert abs(mon["pagoSomaLinhas"] - 1710000.0) < 0.01
texto = json.dumps(d, ensure_ascii=False)
assert not re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}", texto), "CPF na base"
assert "Emendas impositivas municipais de 2026" in bev.bloco("Ana Portela")
assert bev.bloco("Nome Que Nao Existe") == ""
# 26/12/2026 (correção aprovada pelo dono em 26/12/2026): entidade relida célula a célula; tabela neutra das entidades
assert all(r.get("destino") and r.get("entidade") for r in itens), "emenda sem destino ou entidade"
e105 = next(r for r in itens if str(r["numero"]) == "105")
# 27/12/2026 (correção aprovada pelo dono em 26/12/2026): Lei n. 7.710/2026 (Diogrande n. 8.557) dividiu a 105 em 105 e 105-A
assert e105["entidade"] == "Associação Beneficente Casa Rosa" and e105["vereador"] == "Fabio Rocha" and abs(e105["valor"] - 400023.05) < 0.01, e105
e105a = next(r for r in itens if str(r["numero"]) == "105-A")
assert e105a["vereador"] == "Fabio Rocha" and "ACPD" in e105a["entidade"] and abs(e105a["valor"] - 400023.05) < 0.01, e105a
nums = [r["numero"] for r in itens]
assert nums.index("105-A") == nums.index("105") + 1 and nums.index("173-A") == nums.index("173") + 1, "105-A/173-A fora de ordem"
cr = [r for r in itens if r["entidade"] == "Associação Beneficente Casa Rosa"]
assert len(cr) == 13 and len({r["vereador"] for r in cr}) == 12 and abs(sum(r["valor"] for r in cr) - 2740023.05) < 0.01, (len(cr), sum(r["valor"] for r in cr))
esq = [r for r in itens if "Esquadrão da Juventude" in r["entidade"]]
assert len(esq) == 9 and len({r["vereador"] for r in esq}) == 8 and abs(sum(r["valor"] for r in esq) - 1790267.86) < 0.01, (len(esq), sum(r["valor"] for r in esq))
assert {"218"} <= {r["numero"] for r in esq} and "141" not in {r["numero"] for r in esq}
por = {r["numero"]: r for r in itens}
for n, ent in (("141", "Hospital São Julião"), ("142", "Lienca"), ("149", "Libertar"), ("173", "Teatral Grupo de Risco"), ("173-A", "Nosso Lar"),
               ("266", "Estrela Branca"), ("267", "Estrela Branca"), ("273", "Aciesp"), ("227", "Instituto Mirim"), ("110", "Sagrada Família"),
               ("16", "Carmem Prudente"), ("28", "Rotarianos"), ("294", "São Gabriel"), ("300", "Grêmio Recreativo"), ("194", "Ato: Amparar")):
    assert ent in por[n]["entidade"], (n, por[n]["entidade"])
assert abs(por["173"]["valor"] - 20000) < 0.01 and abs(por["173-A"]["valor"] - 30000) < 0.01
assert all(por[n]["destino"].startswith("entidade") for n in ("16", "28", "294", "300", "110")), "fundação/associação privada contada como Prefeitura"
assert not any(re.search(r"[a-zà-ú]- [A-ZÀ-Ú][a-zà-ú]", r["entidade"]) for r in itens), "nome de entidade com hifenização quebrada"
assert not any(r["entidade"] in ("Campo Grande", "Da Juventude", "Mirim de Campo Grande", "Filhos - Acpf") for r in itens), "nome de entidade cortado"
assert all("8.304" in r["fonte"] for r in itens if r["fonte"].startswith("Lei n. 7.616")), "Lei 7.616 sem a republicação (n. 8.304)"
assert all("8.557" in r["fonte"] for r in itens if r["fonte"].startswith("Lei n. 7.710")) and sum(r["fonte"].startswith("Lei n. 7.710") for r in itens) == 13
ca = d["correcaoAtos"]
assert ca["itensCorrigidos"] == sum(1 for r in itens if r.get("correcaoAto")) and ca["aprovadoPeloDono"] == "2026-12-26"
import datetime as _dt
assert _dt.date.fromisoformat(ca["ate"]) - _dt.date.fromisoformat(ca["data"]) == _dt.timedelta(days=90), ca
assert ca["casaRosa"] == {"antes": 3140046.10, "depois": 2740023.05} and ca["emenda105"] == {"antes": 800046.10, "depois": 400023.05}
# APM/ATP de escola conta como entidade (associação de pais e mestres com CNPJ próprio), com o nome da escola (decisão do dono de 26/12/2026)
apm = [r for r in itens if re.search(r"\bA[PT][MP] DA\b", r["texto"].upper())]
assert len(apm) == 7 and sorted(ca["itensApm"], key=int) == sorted((r["numero"] for r in apm), key=int), [r["numero"] for r in apm]
assert all(r["destino"].startswith("entidade") and re.match(r"A(PM|TP) da ", r["entidade"]) for r in apm), "APM/ATP contada como Prefeitura"
assert not any(r["entidade"] in ("APM de escola municipal (Prefeitura)", "Escola municipal (Prefeitura)") for r in itens)
ce = d["correcaoEntidades"]
assert ce["itensCorrigidos"] == sum(1 for r in itens if r.get("correcao")) and ce["ate"] == "2027-03-26"
top = bev.ranking_entidades(1)[0]
assert top[0] == "Associação Beneficente Casa Rosa", top[0]
hub = (ROOT / "camara-municipal/campo-grande/index.html").read_text(encoding="utf-8")
geral = (ROOT / "emendas-vereadores-campo-grande/index.html").read_text(encoding="utf-8")
fr = (ROOT / "vereador/fabio-rocha/index.html").read_text(encoding="utf-8")
for nome, t in (("hub", hub), ("página geral", geral)):
    assert "Entidades que mais receberam emendas (LOA 2026)" in t and "Associação Beneficente Casa Rosa" in t, nome
    assert "sinal de atenção" not in t.split("Entidades que mais receberam emendas")[1][:4000].lower(), nome + ": tabela neutra com sinal"
assert "Correção em 26/12/2026:" in geral and "Correção em 26/12/2026:" in fr, "nota de correção ausente"
assert "Corrigido em 26/12/2026: a entidade" in fr and "Associação Beneficente Casa Rosa" in fr
dca = f"{ca['data'][8:10]}/{ca['data'][5:7]}/{ca['data'][:4]}"
assert f"Correção em {dca}:</strong> a Lei n. 7.710/2026" in geral and "R$ 3.140.046,10 para R$ 2.740.023,05" in geral, "nota da Lei 7.710 ausente"
assert f"Correção em {dca}:" in fr and f"Corrigido em {dca}: o valor era R$ 800.046,10" in fr and f"Incluída em {dca}:" in fr, "linhas da 105/105-A"
assert "R$ 400.023,05" in fr and "Associação Campo-grandense da Pessoa com Deficiência (ACPD)" in fr
assert "As 7 emendas a APMs/ATPs de escola municipal passam a contar como entidade" in geral, "nota das APMs ausente"
assert "a APM/ATP da escola passou a contar como entidade" in (ROOT / "vereador/carlao/index.html").read_text(encoding="utf-8")
print("test_emendas_vereadores_cg OK", len(itens), d["totalIndicado"], "| entidades corrigidas:", ce["itensCorrigidos"], "| Lei 7.710 e entidades:", ca["itensCorrigidos"])
