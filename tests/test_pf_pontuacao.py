#!/usr/bin/env python3
"""Nomeações cruzadas — pontuação v2 (parentesco × troca), triângulos, cargos políticos, retrato mensal e cobertura
(pedido do dono em 30/12/2026). Sem rede; todos os nomes são fictícios. Compara a quantidade de sinais antes e depois."""
import json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import pf_nepotismo as N  # noqa: E402
import pf_pontuacao as P  # noqa: E402
import gerar_paginas_notas_camara_cg as regra  # noqa: E402

erros, oks = [], 0


def ok(c, m):
    global oks
    oks += 1 if c else 0
    if not c:
        erros.append(m)


regra._FREQ = ({"SILVA": 400, "SOUZA": 300, "BRAGA": 5, "MARIA": 300}, 2000)
N.AMOSTRAS.clear()
nc = regra._nome_completo
VER = "verificada no PDF"


def ato(nome, data, verificada=True, link="https://diario.exemplo/x.pdf#page=3"):
    return {"fonte": "DIOGRANDE", "tipo": "nomeação/designação", "nome": nome, "data": data, "titulo": "DECRETO PE n. 1",
            "link": link, "orgao": "X", "cargo": "assessor", "autoria": "Fulano Ficticio (Prefeito)" if verificada else "Prefeito(a)",
            "autoriaSituacao": VER if verificada else "não verificada (inferida pelo tipo do ato)"}


def rodar(com, ag, atos=None, acaso=None, confirmados=frozenset()):
    N.ATOS_IDX.clear()
    for a in atos or []:
        N.ATOS_IDX.setdefault(nc(a["nome"]), []).append(a)
    pares, simples, homon, lig = N.cruzar(com, ag)
    antes = Counter(p["nivel"] for p in pares)
    for p in pares:
        p["acaso"] = acaso
    pares, pol = P.classificar_v2(pares, confirmados)
    recip = {frozenset((p["orgaoA"], p["orgaoB"])) for p in pares}
    tri = P.triangulos([x for v in lig.values() for x in v], confirmados, recip)
    return {"antes": antes, "depois": Counter(p["nivel"] for p in pares), "pares": pares, "pol": pol, "tri": tri,
            "homon": homon, "lig": lig}


bonf = {"p": 0.001, "passaBonferroni": True}
fraco = {"p": 0.3, "passaBonferroni": False}
quadro = []

# 1) troca real: recíproco, sobrenomes raros, datas a 61 dias, autoria verificada e parentesco confirmado nos dois lados
com1 = {"camara_cg": [{"nome": "Bruno Kvaltrin", "cargo": "assessor"}], "prefeitura_cg": [{"nome": "Lia Zorvenko", "cargo": "DCA"}]}
ag1 = {"camara_cg": [{"nome": "Vereador Zorvenko"}], "prefeitura_cg": [{"nome": "Secretario Kvaltrin"}]}
conf1 = P.carregar_confirmados({"confirmados": [
    {"comissionado": "Bruno Kvaltrin", "agente": "Secretario Kvaltrin", "fonteOficial": "certidão fictícia"},
    {"comissionado": "Lia Zorvenko", "agente": "Vereador Zorvenko", "fonteOficial": "certidão fictícia"},
    {"comissionado": "Sem Fonte", "agente": "Nenhum"}]})
ok(len(conf1) == 2, "entrada de parentesco sem fonte oficial não pode contar")
r1 = rodar(com1, ag1, [ato("Bruno Kvaltrin", "2026-03-01"), ato("Lia Zorvenko", "2026-05-01")], bonf, conf1)
ok(r1["depois"] == Counter({"alto": 1}), f"troca real deveria ser alto: {r1['depois']}")
v = r1["pares"][0]["v2"]["indicioTroca"]
ok(v["diasEntreNomeacoes"] == 61 and v["janela"] == "≤90 dias" and v["janelasTestadas"] == {"90": True, "180": True, "365": True},
   f"janelas 90/180/365: {v}")
quadro.append(("troca real", r1))
# a mesma troca sem parentesco confirmado: não passa de médio
r1b = rodar(com1, ag1, [ato("Bruno Kvaltrin", "2026-03-01"), ato("Lia Zorvenko", "2026-05-01")], bonf)
ok(r1b["depois"] == Counter({"médio": 1}) and "parentesco confirmado em fonte oficial" in r1b["pares"][0]["v2"]["faltaParaAlto"],
   "sem parentesco confirmado deveria ficar médio")
# sem autoria verificada (só inferida): no máximo médio
r1c = rodar(com1, ag1, [ato("Bruno Kvaltrin", "2026-03-01", False), ato("Lia Zorvenko", "2026-05-01", False)], bonf, conf1)
ok(r1c["depois"] == Counter({"médio": 1}), f"sem autoria verificada deveria ficar médio: {r1c['depois']}")
# datas a 200 dias: janela ≤365, mas não ≤90/≤180
r1d = rodar(com1, ag1, [ato("Bruno Kvaltrin", "2026-01-01"), ato("Lia Zorvenko", "2026-07-20")], bonf, conf1)
ok(r1d["pares"][0]["v2"]["indicioTroca"]["janelasTestadas"] == {"90": False, "180": False, "365": True}, "janela de 200 dias")
# acima de 365 dias: médio no máximo
r1e = rodar(com1, ag1, [ato("Bruno Kvaltrin", "2024-01-01"), ato("Lia Zorvenko", "2026-07-20")], bonf, conf1)
ok(r1e["depois"] == Counter({"médio": 1}) and r1e["pares"][0]["v2"]["indicioTroca"]["janela"] == ">365 dias", "datas distantes")

# 2) homônimo: dois agentes com o mesmo sobrenome no outro órgão → não vira ligação (não verificado)
com2 = {"camara_cg": [{"nome": "Ana Quelbrandt", "cargo": "assessor"}], "alems": [{"nome": "Rui Pastorelli", "cargo": "PLAP"}]}
ag2 = {"alems": [{"nome": "Deputado Quelbrandt"}, {"nome": "Deputada Quelbrandt"}], "camara_cg": [{"nome": "Vereador Pastorelli"}]}
r2 = rodar(com2, ag2)
ok(not r2["pares"] and r2["homon"].get(("camara_cg", "alems")) == 1, "homônimo deveria ficar não verificado, sem par")
quadro.append(("homônimo", r2))

# 3) sobrenome comum: Silva/Souza nunca liga
com3 = {"camara_cg": [{"nome": "Joao Silva", "cargo": "assessor"}], "prefeitura_cg": [{"nome": "Maria Souza", "cargo": "DCA"}]}
ag3 = {"camara_cg": [{"nome": "Vereador Souza"}], "prefeitura_cg": [{"nome": "Secretario Silva"}]}
r3 = rodar(com3, ag3)
ok(not r3["pares"] and not any(r3["lig"].values()), "sobrenome comum gerou sinal")
quadro.append(("sobrenome comum", r3))

# 4) data ausente: recíproco raro, sem data, sem ato, acaso fraco → antes médio, agora baixo (sobrenome sozinho)
r4 = rodar(com1, ag1, None, fraco)
ok(r4["antes"] == Counter({"médio": 1}) and r4["depois"] == Counter({"baixo": 1}), f"data ausente: {r4['antes']} → {r4['depois']}")
ok(r4["pares"][0]["v2"].get("motivoBaixo") == "sobrenome igual, sozinho", "motivo do nível baixo")
quadro.append(("data ausente", r4))
# data ausente, mas p nominal < 0,05: médio (nunca alto)
r4b = rodar(com1, ag1, None, {"p": 0.02, "passaBonferroni": False}, conf1)
ok(r4b["depois"] == Counter({"médio": 1}), "p nominal < 0,05 sem data deveria ser médio, não alto")

# 5) triângulo: Câmara → Prefeitura → ALEMS → Câmara, sem nenhum par recíproco
com5 = {"prefeitura_cg": [{"nome": "Ivo Draskovan", "cargo": "DCA"}], "alems": [{"nome": "Eva Mirtelli", "cargo": "PLAP"}],
        "camara_cg": [{"nome": "Ugo Fenwarth", "cargo": "assessor"}]}
ag5 = {"camara_cg": [{"nome": "Vereador Draskovan"}], "prefeitura_cg": [{"nome": "Secretario Mirtelli"}],
       "alems": [{"nome": "Deputado Fenwarth"}]}
r5 = rodar(com5, ag5)
ok(not r5["pares"] and len(r5["tri"]) == 1 and r5["tri"][0]["nivel"] == "baixo", f"triângulo sem data: {r5['tri'] and r5['tri'][0]['nivel']}")
ok(set(r5["tri"][0]["orgaos"]) == {N.ROTULO["camara_cg"], N.ROTULO["prefeitura_cg"], N.ROTULO["alems"]}, "órgãos do triângulo")
quadro.append(("triângulo", r5))
r5b = rodar(com5, ag5, [ato("Ivo Draskovan", "2026-02-01"), ato("Eva Mirtelli", "2026-03-01"), ato("Ugo Fenwarth", "2026-04-01")])
ok(r5b["tri"][0]["nivel"] == "médio" and "alto" not in {t["nivel"] for t in r5b["tri"]}, "triângulo datado: médio, nunca alto")

# 6) cargo político (Tema 1000): sai da conta e vai para categoria separada
com6 = {"camara_cg": [{"nome": "Bruno Kvaltrin", "cargo": "assessor"}],
        "prefeitura_cg": [{"nome": "Lia Zorvenko", "cargo": "SECRETÁRIO MUNICIPAL DE SAÚDE"}]}
r6 = rodar(com6, ag1, None, bonf)
ok(r6["depois"] == Counter({"cargo político (Tema 1000)": 1}) and len(r6["pol"]) == 1
   and "Tema 1000" in r6["pol"][0]["categoria"], f"cargo político: {r6['depois']}")
quadro.append(("cargo político", r6))
ok(P.cargo_politico("Secretário de Estado de Fazenda") and P.cargo_politico("SECRETARIO-ADJUNTO") and P.cargo_politico("Subsecretário")
   and not P.cargo_politico("SECRETARIO PARLAMENTAR") and not P.cargo_politico("Secretário de Gabinete")
   and not P.cargo_politico("assessor"), "regra de cargo político")

# 7) composto só (sobrenome não raro num sentido): baixo mesmo com datas e autoria
lig_c = [{"regra": "composto", "raridade": 2.3, "dataNomeacao": "2026-01-01", "ato": {"autoriaSituacao": VER}}]
lig_r = [{"regra": "raro", "raridade": 3.6, "dataNomeacao": "2026-02-01", "ato": {"autoriaSituacao": VER}}]
nv, det = P.nivel_v2(lig_c, lig_r, set(), bonf)
ok(nv == "baixo" and det["motivoBaixo"] == "sobrenome não é raro nos dois sentidos", "composto sozinho deveria ser baixo")
ok(P.nivel_v2(lig_r, lig_r, set(), bonf, instavel=True)[0] == "não verificado", "base instável")

# retrato mensal e diferença (sem CPF)
ra = P.retrato({"camara_cg": [{"nome": "Ana Teste", "cargo": "a"}, {"nome": "Bia Teste", "cargo": "b"}]}, {}, N.ROTULO)
rb = P.retrato({"prefeitura_cg": [{"nome": "Ana Teste", "cargo": "a"}], "camara_cg": [{"nome": "Caio Teste", "cargo": "c"}]},
               {"camara_cg": [{"nome": "Vereador Teste"}]}, N.ROTULO)
d = P.diferenca(ra, rb)
ok(d["contagens"]["entradas"] == 1 and d["contagens"]["saidas"] == 1 and d["contagens"]["mudancasDeOrgao"] == 1
   and d["mudancasDeOrgao"][0]["para"] == [N.ROTULO["prefeitura_cg"]], f"diferença do retrato: {d['contagens']}")
ok("cpf" not in json.dumps(rb).lower() and "matricula" not in json.dumps(rb).lower(), "retrato sem CPF/matrícula")

# cobertura de data e autoria por órgão
N.ATOS_IDX.clear()
N.ATOS_IDX[nc("Bruno Kvaltrin")] = [ato("Bruno Kvaltrin", "2026-03-01")]
cb = P.cobertura({"camara_cg": [{"nome": "Bruno Kvaltrin"}, {"nome": "Sem Ato", "desde": "2025-01-01"}, {"nome": "Nada Teste"}]},
                 N.ROTULO, {}, N.ATOS_IDX, {P._norm("Bruno Kvaltrin")}, nc)
c = cb[N.ROTULO["camara_cg"]]
ok(c["comData"] == 2 and c["comAto"] == 1 and c["autoriaVerificada"] == 1 and c["pctData"] == 66.7, f"cobertura: {c}")

# verificação de autoria só nos atos dos pares, com cache e limite
chamadas = []
pares_v = rodar(com1, ag1, [ato("Bruno Kvaltrin", "2026-03-01", False), ato("Lia Zorvenko", "2026-05-01", False)], bonf)["pares"]
okv, feitos = P.verificar_autorias(pares_v, lambda a: (chamadas.append(a["nome"]), {**a, "autoriaSituacao": VER})[1], limite=1)
ok(feitos == 1 and len(chamadas) == 1, "limite de páginas lidas para autoria")

# nada de nome no log: as contagens de pontuar_v2 só têm números e órgãos
src = (ROOT / "scripts/pf_nepotismo.py").read_text(encoding="utf-8")
ok("def pontuar_v2" in src and "def gravar_historico" in src and "VERIFICAR_AUTORIA" in src and "CONFIRMADOS_JSON" in src,
   "motor sem a pontuação v2 ligada")
ok('p.get("nivelAnterior", p.get("nivel"))' in src, "contagem 'antes' deve usar o nível anterior guardado (rodada parcial)")
wf = (ROOT / ".github/workflows/pente-fino-nepotismo.yml").read_text(encoding="utf-8")
ok("] && echo \"CONFIRMADOS_JSON" not in wf and "] && echo \"HISTORICO_DIR" not in wf, "linha final com && derruba o passo quando o arquivo falta")
ok("pypdf" in wf and "VERIFICAR_AUTORIA" in wf and "HISTORICO_DIR" in wf and "historico" in wf, "workflow sem autoria/histórico")

# relatório privado mostra as seções novas (HTML estático)
import pf_relatorio_nepotismo as R  # noqa: E402
dados = {"resumo": {"geradoEm": "2026-12-30", "comissionados": {}, "agentes": {}}, "pares": r1["pares"],
         "v2": {"porNivelAntes": {"médio": 1}, "porNivelDepois": {"baixo": 1}, "triangulos": r5["tri"], "cargosPoliticos": r6["pol"],
                "coberturaDataAutoria": cb}}
h = R.montar(dados, {}, 0, False, None, None, {"mes": "2026-12", "comparadoCom": "2026-11", "diferenca": d})
ok(all(t in h for t in ("Pontuação v2", "Triângulos (ciclos de 3 órgãos) — 1", "Cargos políticos", "Cobertura de data e autoria",
                        "Histórico mensal — retrato 2026-12", "Tema 1000", "Ato no Diário (autoria)")), "relatório sem as seções v2")

# quadro antes × depois (só contagens; vai para o log do teste)
print("cenário fictício      | sinais antes            | sinais depois")
for nome, r in quadro:
    print(f"{nome:<21} | {dict(r['antes']) or '-'!s:<23} | {dict(r['depois']) or '-'} · triângulos {len(r['tri'])}")

if erros:
    print("❌ pontuação v2 do nepotismo cruzado:\n- " + "\n- ".join(erros))
    sys.exit(1)
print(f"✅ pontuação v2 do nepotismo cruzado (fictício, só fila privada): {oks} checagens OK")
