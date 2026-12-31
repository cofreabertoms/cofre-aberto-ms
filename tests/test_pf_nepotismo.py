#!/usr/bin/env python3
"""Piloto de nepotismo cruzado (SV 13) do Pente-fino — pedido do dono em 28/12/2026. Sem rede, nomes fictícios."""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import pf_nepotismo as N  # noqa: E402
import gerar_paginas_notas_camara_cg as regra  # noqa: E402
import yaml  # noqa: E402

erros, oks = [], 0


def ok(c, m):
    global oks
    oks += 1 if c else 0
    if not c:
        erros.append(m)


# amostra de frequências controlada: "ZORZETTO" e "QUIRINO" raros; "SILVA" comum; "BRAGA" médio
regra._FREQ = ({"ZORZETTO": 1, "QUIRINO": 1, "BRAGA": 5, "SILVA": 400, "XAVIER": 1, "MARIA": 300}, 2000)
ok(("raro", "ZORZETTO") in N.chaves("Ana Zorzetto"), "sobrenome raro não virou chave")
ok(not N.chaves("Ana Maria Silva") and not N.chaves("João da Silva"), "sobrenome comum ou partícula virou chave")
ok(("raro", "ZORZETTO") in N.chaves("Carlos Zorzetto Neto"), "agnome (Neto) escondeu o sobrenome")
ok(("composto", "BRAGA", "SILVA") in N.chaves("Rita Braga Silva"), "composto com um não comum não virou chave")

com = {"camara_cg": [{"nome": "Bruno Quirino", "cargo": "assessor", "desde": None},
                     {"nome": "Paulo Xavier", "cargo": "assessor", "desde": None}],
       "prefeitura_cg": [{"nome": "Lia Zorzetto", "cargo": "DCA", "desde": None},
                         {"nome": "Rui Silva", "cargo": "DCA", "desde": None}],
       "alems": [{"nome": "Ana Xavier", "cargo": "PLAP", "desde": None}]}
ag = {"camara_cg": [{"nome": "Vereador Zorzetto"}],
      "prefeitura_cg": [{"nome": "Secretario Quirino"}, {"nome": "Secretaria Silva"}],
      "alems": [{"nome": "Deputado Xavier"}, {"nome": "Deputada Xavier"}],
      "governo_ms": [{"nome": "Secretario Braga Silva"}]}
pares, simples, homon, lig = N.cruzar(com, ag)
ok(len(pares) == 1 and {pares[0]["orgaoA"], pares[0]["orgaoB"]} == {N.ROTULO["camara_cg"], N.ROTULO["prefeitura_cg"]},
   f"par recíproco não achado: {pares}")
ok(pares and pares[0]["nivel"] == "médio" and "sinal de atenção · nível médio" in pares[0]["textoPublicoProposto"]
   and "parente" not in pares[0]["textoPublicoProposto"].lower(), "nível ou texto público errado")
ok(pares and pares[0]["sinais"] == 2 and pares[0]["sobrenomesPorSentido"] == {"AparaB": 1, "BparaA": 1},
   f"sinais por sobrenome distinto: {pares and pares[0].get('sinais')}")
ok(homon.get(("camara_cg", "alems")) == 1, "homônimo (2 agentes com o sobrenome) não ficou como não verificado")
ok(not any("Silva" in x["comissionado"] for v in lig.values() for x in v), "sobrenome comum gerou ligação")
pares2, simples2, _, _ = N.cruzar({"camara_cg": com["camara_cg"][:1]}, {"prefeitura_cg": ag["prefeitura_cg"]})
ok(not pares2 and len(simples2) == 1, "caso simples (um sentido) deveria ser só contado, sem par")
# a mesma pessoa (agente que também aparece como comissionado em outro órgão) não é ligação
p3, s3, _, l3 = N.cruzar({"prefeitura_cg": [{"nome": "Vereador Zorzetto", "cargo": "DCA"}]}, {"camara_cg": ag["camara_cg"]})
ok(not l3, "a própria pessoa virou ligação de parentesco")
# datas de nomeação próximas sobem a força
a = [{"regra": "raro", "dataNomeacao": "2026-03-01"}]
b = [{"regra": "raro", "dataNomeacao": "2026-09-01"}]
ok(N.par("camara_cg", "prefeitura_cg", a, b, 365)["nivel"] == "alto", "nomeações próximas não subiram a força")
ok(N.par("camara_cg", "prefeitura_cg", [{"regra": "composto", "dataNomeacao": None}], b, 365)["nivel"] == "baixo", "composto deveria ser baixo")
r = N.resumo(com, ag, pares, simples, homon, {})
ok("Quirino" not in str(r) and "Zorzetto" not in str(r), "resumo (log público) com nome")
ok(N.comissionado_estado({"cargo": "ASSESSOR - DCA 3"}) and not N.comissionado_estado({"cargo": "PROFESSOR"}), "comissionado do Estado")

# TCE-MS (28/12/2026): membros = agentes, comissionados sem exonerados; matrícula/CPF não entram
tce = ({"membros": [{"nome": "Fulano Teste Xyzbrandt", "cargo": "CONSELHEIRO", "dataNomeacao": "2015-01-02T00:00:00"},
                    {"nome": "Ex Membro Qwertz", "cargo": "CONSELHEIRO", "dataExoneracao": "2020-01-01"}],
        "comissionados": [{"nome": "Beltrano Teste Zuvenko", "cargo": "ASSESSOR", "funcaoCargoComissao": "DAS", "lotacao": "GABINETE"}]}, "11/2026")
c_, a_, cob_ = N.bases(None, tce)
ok([x["nome"] for x in a_.get("tce_ms") or []] == ["Fulano Teste Xyzbrandt"] and len(c_.get("tce_ms") or []) == 1
   and "folha 11/2026" in cob_.get("tce_ms", ""), "TCE-MS: membros como agentes e comissionados sem exonerados")
ok("matricula" not in json.dumps(c_.get("tce_ms")) and "cpf" not in json.dumps(c_.get("tce_ms")).lower(), "TCE-MS sem matrícula nem CPF")
c2, a2, cob2 = N.bases(None, None)
ok("não verificado" in cob2.get("tce_ms", ""), "TCE-MS sem folha fica não verificado")
src_t = (ROOT / "scripts/pf_nepotismo.py").read_text(encoding="utf-8")
ok('"pageNumber": pag' in src_t and "pag, = " not in src_t and "itens, pag = [], 0" in src_t, "paginação do TCE começa em 0")

# regra de vínculo (aprovada pelo dono em 28/12/2026): só livre nomeação/indicação
ok(N.tce_funcao_comissionada({"cargo": "Técnico de Gestão - TCGI-6", "funcaoCargoComissao": "Assessor Técnico I - TCFC - 301"}), "efetivo com função TCFC entra")
ok(not N.tce_funcao_comissionada({"cargo": "Técnico de Gestão - TCGI-6", "funcaoCargoComissao": "Técnico de Gestão - TCGI-6"}), "função igual ao cargo de carreira não entra")
ok(not N.tce_funcao_comissionada({"cargo": "Auditor", "funcaoCargoComissao": ""}), "efetivo sem função não entra")
tce2 = ({"membros": [], "comissionados": [], "efetivos": [{"nome": "Efe Teste Kvarlo", "cargo": "Auditor - TCCE 400", "funcaoCargoComissao": "Chefe II - TCDS-102",
                                                              "dataNomeacao": "2010-01-01"},
                                                             {"nome": "Sem Funcao Teste", "cargo": "Auditor - TCCE 400", "funcaoCargoComissao": "Auditor - TCCE 400"}]}, "11/2026")
c3, _a3, cob3 = N.bases(None, tce2)
ok(len(c3.get("tce_ms") or []) == 1 and c3["tce_ms"][0]["desde"] is None and cob3["foraPorVinculo"].get("TCE-MS") == 1,
   "efetivo com função entra sem data (designação não publicada); sem função fica fora")
ok(bool(N.FORA_VINCULO.search("APOSENTADO")) and bool(N.FORA_VINCULO.search("PENSIONISTA")) and bool(N.FORA_VINCULO.search("ESTAGIARIO"))
   and not N.FORA_VINCULO.search("COMISSIONADO"), "aposentado, pensionista e estagiário ficam fora")
sem_data = N.par("camara_cg", "alems", [{"regra": "raro", "sobrenome": "X", "dataNomeacao": None}],
                 [{"regra": "raro", "sobrenome": "Y", "dataNomeacao": None}], 365)
ok(sem_data["nivel"] == "médio", "sem data o sinal não passa de nível médio")

# MPMS (pedido do dono, 28/12/2026): servidores da lista oficial = comissionados; membros = agentes sem data
mp = {"competencia": "2026-11", "membros": [{"nome": "FULANO DE TAL SOUZA", "cargo": "PROMOTOR DE JUSTIÇA", "desde": None}],
      "servidores": [{"nome": "CICLANO BELTRANO", "cargo": "ASSESSOR JURÍDICO", "lotacao": "ASSESSORIA", "desde": "2025-01-07"}],
      "naoVerificado": [{"motivo": "só o posto militar"}]}
c4, a4, cob4 = N.bases(None, None, mp)
ok(len(c4["mpms"]) == 1 and str(c4["mpms"][0]["desde"]) == "2025-01-07", "servidor do MPMS não entrou como comissionado com data")
ok(len(a4["mpms"]) == 1 and a4["mpms"][0]["desde"] is None, "membro do MPMS não entrou como agente sem data")
ok("1 não verificados" in cob4["mpms"] and "matr" not in json.dumps(mp), "cobertura do MPMS sem os não verificados")
ok("não verificado" in N.bases(None, None)[2]["mpms"], "sem a lista, o MPMS não fica não verificado")
ok("MPMS_JSON" in (ROOT / ".github/workflows/pente-fino-nepotismo.yml").read_text(encoding="utf-8"), "workflow não lê a lista do MPMS da fila")

tj = {"competencia": "2026-11", "membros": [{"nome": "FULANO DESEMBARGADOR", "cargo": "Desembargador"}],
      "servidores": [{"nome": "BELTRANO ASSESSOR", "cargo": "Assessor de Desembargador", "lotacao": "Gabinete dos Desembargadores", "porCargo": True}]}
c5, a5, cob5 = N.bases(None, None, None, tj)
ok(len(c5["tjms"]) == 1 and c5["tjms"][0]["desde"] is None and len(a5["tjms"]) == 1, "TJMS não entrou (comissionado sem data, magistrado agente)")
ok("1 pelo cargo" in cob5["tjms"] and "TJMS_JSON" in (ROOT / ".github/workflows/pente-fino-nepotismo.yml").read_text(encoding="utf-8"), "cobertura/workflow do TJMS")

# linha de base do acaso (dono, 28/12/2026): alto só com observado ≥ 3× o esperado e p < 0,01
pp = [{"orgaoA": "A", "orgaoB": "B", "nivel": "alto", "forca": 3, "textoPublicoProposto": "sinal de atenção · nível alto: x"},
      {"orgaoA": "C", "orgaoB": "D", "nivel": "alto", "forca": 3, "textoPublicoProposto": "sinal de atenção · nível alto: y"}]
bb = {("a", "b"): {"observado": 9, "esperado": 2.0, "p": 0.001}, ("c", "d"): {"observado": 9, "esperado": 5.0, "p": 0.001}}
N.aplicar_acaso(pp, bb, {("A", "B"): ("a", "b"), ("C", "D"): ("c", "d")})
ok(pp[0]["nivel"] == "alto" and pp[1]["nivel"] == "médio" and "nível médio" in pp[1]["textoPublicoProposto"], "par perto do acaso continuou alto")
lb = N.linha_de_base({"camara_cg": [{"nome": "JOSE ZYXQUARTO"}]}, {"alems": [{"nome": "MARIA ZYXQUARTO"}]}, [("camara_cg", "alems")], rodadas=20)
ok(set(lb[("camara_cg", "alems")]) >= {"observado", "esperado", "p", "razao"} and 0 < lb[("camara_cg", "alems")]["p"] <= 1, "linha de base sem observado/esperado/p")
src2 = (ROOT / "scripts/pf_nepotismo.py").read_text(encoding="utf-8")
ok("linha_de_base(" in src2.split("def main")[1] and "aplicar_acaso(" in src2.split("def main")[1], "main não aplica a linha de base")

# etapa 2 (dono, 30/12/2026): prefeituras e câmaras Fiorilli do interior
mun = {"pref_tres_lagoas": ([{"NOME": "FULANO TESTE ZYXQ", "VINCULO": "COMISSIONADO (INSS)", "CARGO": "ASSESSOR", "DIVISAO": "SEC X",
                              "DATAADMISSAO": "01/03/2025 00:00:00"},
                             {"NOME": "CICLANO TESTE", "VINCULO": "ESTATUTARIO EFETIVO (RPPS)", "CARGO": "PROFESSOR"},
                             {"NOME": "BELTRANO TESTE", "VINCULO": "COMISSIONADO-EFETIVO", "CARGO": "DIRETOR", "DATAADMISSAO": "01/01/2010"},
                             {"NOME": "SAIU TESTE", "VINCULO": "COMISSIONADO (INSS)", "DATADESLIGAMENTO": "10/11/2026"}], "11/2026"),
       "cam_corumba": None}
c6, a6, cob6 = N.bases(None, None, None, None, mun)
ok(len(c6["pref_tres_lagoas"]) == 2 and str(c6["pref_tres_lagoas"][0]["desde"]) == "2025-03-01" and c6["pref_tres_lagoas"][1]["desde"] is None,
   "folha municipal: comissionado com data, efetivo em comissão sem data, desligado e efetivo fora")
ok(cob6["foraPorVinculo"].get("Prefeitura de Três Lagoas") == 1 and "não verificado" in cob6["cam_corumba"], "fora por vínculo / câmara sem resposta")
ok(any("Prefeito" in x["cargo"] for x in a6["pref_tres_lagoas"]) and len(a6["cam_tres_lagoas"]) >= 5, "agentes do TSE 2024 não entraram")

df = {"competencia": "2026-12", "membros": [{"nome": "FULANO DEFENSOR ZYXQ", "cargo": "DEFENSOR PÚBLICO"}],
      "servidores": [{"nome": "CICLANO ASSESSOR", "cargo": "ASSESSOR DE DP", "lotacao": "X (Campo Grande)", "desde": "2024-09-23"}],
      "fora": {"SERVIDOR_EFETIVO": 2, "CEDIDO_TERCEIRO": 1}}
c7, a7, cob7 = N.bases(None, None, None, None, None, df)
ok(len(a7["defensoria"]) == 1 and str(c7["defensoria"][0]["desde"]) == "2024-09-23" and cob7["foraPorVinculo"].get("Defensoria Pública de MS") == 3,
   "Defensoria: defensor agente, comissionado com data, efetivos/cedidos fora")
ok("DEFENSORIA_JSON" in (ROOT / ".github/workflows/pente-fino-nepotismo.yml").read_text(encoding="utf-8"), "workflow não lê a lista da Defensoria")

sn = {"competencia": "2026-11", "membros": [{"nome": "FULANO DIRETOR ZYXQ", "cargo": "DIRETOR EXECUTIVO - PRESIDENTE"}],
      "servidores": [{"nome": "BELTRANO GERENTE", "cargo": "GERENTE", "lotacao": "GERENCIA X"}], "fora": 5}
c8, a8, cob8 = N.bases(None, None, None, None, None, None, sn)
ok(len(a8["sanesul"]) == 1 and len(c8["sanesul"]) == 1 and c8["sanesul"][0]["desde"] is None and cob8["foraPorVinculo"].get("Sanesul") == 5,
   "Sanesul: gestão como comissionado sem data, diretoria como agente, resto fora")
ok("SANESUL_JSON" in (ROOT / ".github/workflows/pente-fino-nepotismo.yml").read_text(encoding="utf-8"), "workflow não lê a lista da Sanesul")

# Dourados no Betha (dono, 30/12/2026): só ativos em 11/2026, inclusive em licença; vereador vira agente
import betha_transparencia as _B  # noqa: E402
class _FakeBetha:
    def __init__(self, h): pass
    def registros_filtro(self, c, f, lote=500, **kw):
        return ([{"nomeServidor": "A ZYXQ", "situacao": "Trabalhando", "vinculoEmpregaticio": "COMISSIONADO ASSESSORIA PARLAM", "dataAdmissao": "2025-02-01"},
                 {"nomeServidor": "B ZYXQ", "situacao": "Licença", "vinculoEmpregaticio": "SERVIDOR COMISSIONADO - ADMINISTRATIVO", "dataAdmissao": "2024-01-01"},
                 {"nomeServidor": "C ZYXQ", "situacao": "Demitido", "vinculoEmpregaticio": "COMISSIONADO ASSESSORIA PARLAM", "dataRescisao": "2025-06-01"},
                 {"nomeServidor": "D ZYXQ", "situacao": "Trabalhando", "vinculoEmpregaticio": "COMISSIONADO ASSESSORIA PARLAM", "dataAdmissao": "2026-12-10"},
                 {"nomeServidor": "E ZYXQ", "situacao": "Trabalhando", "vinculoEmpregaticio": "VEREADOR", "dataAdmissao": "2025-01-01"}], 5)
import os as _os; _os.environ["BETHA_PAUSA"] = "0"
_orig = _B.Betha; _B.Betha = _FakeBetha
fb = N.folhas_betha_dourados()
_B.Betha = _orig
lst = fb["cam_dourados"][0]
ok(len(lst) == 3 and sum(1 for x in lst if x["VINCULO"] == "AGENTE POLITICO") == 1, "Dourados: filtro de ativos (licença entra; demitido e admitido depois saem) ou vereador como agente")

wf = yaml.safe_load(open(ROOT / ".github/workflows/pente-fino-nepotismo.yml", encoding="utf-8"))
txt = (ROOT / ".github/workflows/pente-fino-nepotismo.yml").read_text(encoding="utf-8")
ok("upload-artifact" not in txt and "nepotismo/$MES" in txt and "varreduras/" not in txt.split("run:")[-1], "entrega fora da pasta própria ou com artefato")
ok("formato de CPF" in txt and "FILA_TOKEN" in txt, "entrega sem trava de CPF")
site = (ROOT / ".github/site.txt").read_text(encoding="utf-8").split()
ok("pente_fino_tmp" not in site, "saída do piloto iria para o site")
src = (ROOT / "scripts/pf_nepotismo.py").read_text(encoding="utf-8")
ok("print(" in src and all("nome" not in ln or "campos" in ln or "resumo" in ln for ln in src.splitlines() if "print(" in ln),
   "o script imprime nome no log público")

# 30/12/2026 (dono): autarquias/fundações viram órgãos próprios; agentes = topo pelo símbolo (CCA-DP, CCA-SEC, CCA-00 a 07)
fe = ([{"nome": "PRESIDENTE TESTE ZQXW", "orgao": "DETRAN", "cargo": "ADMINISTRAÇÃO SUPERIOR INDIRETA - CCA-DP", "vinculo": "COMISSIONADO REGIME GERAL", "situacao": "ATIVO"},
       {"nome": "DIRETOR TESTE ZQXY", "orgao": "DETRAN", "cargo": "DIR.GER.SUP. E ASSESSORAMENTO - CCA - 06", "vinculo": "COMISSIONADO REGIME GERAL", "situacao": "ATIVO"}]
      + [{"nome": f"SERV {i} TESTE", "orgao": "DETRAN", "cargo": "DIR.INTERMED. E ASSESSORAMENTO - CCA -13", "vinculo": "COMISSIONADO REGIME GERAL", "situacao": "ATIVO"} for i in range(3)]
      + [{"nome": f"SERV {i} IMA", "orgao": "IMASUL", "cargo": "GESTÃO E ASSISTÊNCIA - CCA-15", "vinculo": "COMISSIONADO REGIME GERAL", "situacao": "ATIVO"} for i in range(10)]
      + [{"nome": "SERV SEAD", "orgao": "SEAD", "cargo": "GESTÃO E ASSISTÊNCIA - CCA-15", "vinculo": "COMISSIONADO REGIME GERAL", "situacao": "ATIVO"}])
c9, a9, cob9 = N.bases(fe)
ok(len(c9["est_DETRAN"]) == 5 and len(c9["governo_ms"]) == 11, "Detran separado (pedido); Imasul com menos de 50 fica no Governo de MS")
ok(len(a9["est_DETRAN"]) == 2 and "est_IMASUL" not in a9, "agentes do Detran = diretor-presidente e diretor (CCA-DP, CCA-06)")
ok(cob9["estado_orgaos_separados"].get("Detran-MS") == 5, "cobertura registra os órgãos separados")

# 30/12/2026 (dono): 3 leituras do Betha; se não batem, base instável e pares "não verificado"
ok(not N.BASE_INSTAVEL and N.BETHA_LEITURAS["cam_dourados"]["estavel"], "3 leituras iguais = base estável")
class _Oscila:
    n = 0
    def registros_filtro(self, c, f, lote=500, **kw):
        _Oscila.n += 1
        regs = [{"nomeServidor": f"P{i} ZYXQ"} for i in range(10 - _Oscila.n)]
        return regs, 10
_r, info = N.leitura_estavel(_Oscila(), 1, {}, pausa=0)
ok(not info["estavel"] and [x["lidos"] for x in info["leituras"]] == [9, 8, 7], "leituras diferentes = base instável")
N.BASE_INSTAVEL.add("pref_dourados")
pp = N.marcar_instaveis([{"orgaoA": "Prefeitura de Dourados", "orgaoB": "TCE-MS", "nivel": "médio", "textoPublicoProposto": ""}],
                        {v: k for k, v in N.ROTULO.items()})
ok(pp[0]["nivel"] == "não verificado" and pp[0]["baseInstavel"], "par com Dourados instável fica não verificado")
N.BASE_INSTAVEL.clear()
ok(abs(N.limiar_bonferroni(23) - 0.05 / 23) < 1e-9 and N.limiar_bonferroni(2) == 0.01, "Bonferroni: 0,05 ÷ pares, teto 0,01")
pa = [{"orgaoA": "X", "orgaoB": "Y", "nivel": "alto", "forca": 3, "textoPublicoProposto": "nível alto"}] + \
     [{"orgaoA": f"X{i}", "orgaoB": "Y", "nivel": "médio", "forca": 2, "textoPublicoProposto": ""} for i in range(22)]
base = {("x", "y"): {"observado": 3, "esperado": 0.16, "p": 0.003}}
N.aplicar_acaso(pa, base, {("X", "Y"): ("x", "y"), **{(f"X{i}", "Y"): ("z", "z") for i in range(22)}})
ok(pa[0]["nivel"] == "médio" and not pa[0]["acaso"]["passaBonferroni"], "p 0,003 com 23 pares não passa Bonferroni")
c10, a10, _ = N.bases(fe)
lig = N.cruzar({"est_DETRAN": [{"nome": "FULANO PALERMQZ", "cargo": "ASSESSOR ESPECIAL DE GABINETE"}]},
               {"governo_ms": [{"nome": "BELTRANO PALERMQZ", "cargo": "Secretário", "desde": None}]})[3]
x = next(iter(lig.values()))[0]
ok("freqNoOrgao" in x and x["cargoLigado"].startswith("sim") and "dataAgente" in x, "ligação traz frequência no órgão, cargo ligado e data do agente")

# 30/12/2026 (dono): frequência local — raro só se for raro nas duas amostras
N.montar_amostras([{"nome": f"P{i} ESTADUALZ"} for i in range(5000)] + [{"nome": "Q LOPEZQ"}],
                  {"pref_ponta_pora": ([{"NOME": f"P{i} LOPEZQ"} for i in range(50)] + [{"NOME": f"R{i} OUTROZ"} for i in range(950)], "11/2026")})
ok(N.classe_em("estado", "LOPEZQ") == "raro" and N.classe_em("ponta_pora", "LOPEZQ") == "comum", "classe pela amostra local")
r = N.cruzar({"est_AGEHAB": [{"nome": "Q LOPEZQ", "cargo": "x"}], "pref_ponta_pora": [{"nome": "W ESTRANHQ", "cargo": "y"}]},
             {"pref_ponta_pora": [{"nome": "Z LOPEZQ", "cargo": "Prefeito"}], "est_AGEHAB": [{"nome": "K ESTRANHQ", "cargo": "Diretor"}]})
ok(("est_AGEHAB", "pref_ponta_pora") not in r[3], "sobrenome comum na cidade não liga, mesmo raro no Estado")
ok(("pref_ponta_pora", "est_AGEHAB") in r[3] and "folha do Governo de MS" in r[3][("pref_ponta_pora", "est_AGEHAB")][0]["freqAmostras"],
   "sobrenome raro nas duas amostras liga e mostra as duas frequências")
lb = N.linha_de_base({"est_AGEHAB": [{"nome": "Q LOPEZQ"}], "pref_ponta_pora": [{"nome": "W ESTRANHQ"}]},
                     {"pref_ponta_pora": [{"nome": "Z LOPEZQ"}], "est_AGEHAB": [{"nome": "K ESTRANHQ"}]},
                     [("est_AGEHAB", "pref_ponta_pora")], rodadas=20)
ok(lb[("est_AGEHAB", "pref_ponta_pora")]["observado"] == 1, "linha de base usa a mesma regra local (1 sobrenome, não 2)")
N.AMOSTRAS.clear(); N._VALIDA.clear()

# 30/12/2026 (dono): eleito do TSE e a mesma pessoa na folha contam 1 vez; refazer só um órgão; sem disparo no push
cm, am, cobm = N.bases(None, None, None, None, {"cam_dourados": ([{"NOME": "JOSE CARLOS ZORQUE", "VINCULO": "AGENTE POLITICO"}], "11/2026")})
ok(len(am["cam_dourados"]) == len({N.regra._nome_completo(x["nome"]) for x in am["cam_dourados"]}) and
   not any(N.mesma_pessoa(a["nome"], b["nome"]) for i, a in enumerate(am["cam_dourados"]) for b in am["cam_dourados"][i + 1:]),
   "agente da Câmara de Dourados contado 2 vezes (TSE × folha)")
ok(N.mesma_pessoa("JOSÉ DA SILVA SOUZA", "Jose Silva Souza") and not N.mesma_pessoa("ANA LIMA", "ANA SOUZA"), "casamento TSE × folha")
ant = {"resumo": {"geradoEm": "2026-12-29", "comissionados": {"Câmara de Dourados": 9, "TCE-MS": 5}, "agentes": {"Câmara de Dourados": 42}},
       "pares": [{"orgaoA": "Câmara de Dourados", "orgaoB": "TCE-MS", "nivel": "médio"},
                 {"orgaoA": "ALEMS", "orgaoB": "TCE-MS", "nivel": "médio", "acaso": {"p": 0.003}}],
       "simplesCasos": [{"orgaoComissionado": "Câmara de Dourados", "orgaoAgente": "X"}, {"orgaoComissionado": "Y", "orgaoAgente": "X"}],
       "homonimosCasos": []}
nov = {"resumo": {"geradoEm": "2026-12-30", "comissionados": {"Câmara de Dourados": 9}, "agentes": {"Câmara de Dourados": 21}},
       "pares": [], "simplesCasos": [], "homonimosCasos": []}
j = N.juntar_rodada(ant, nov, "Câmara de Dourados")
ok(len(j["pares"]) == 1 and j["resumo"]["agentes"]["Câmara de Dourados"] == 21 and len(j["simplesCasos"]) == 1
   and j["pares"][0]["acaso"]["passaBonferroni"] is True and "refeitos só" in j["resumo"]["rodadaParcial"],
   "refazer só um órgão troca só o que é dele e recalcula o Bonferroni")
ok("push" not in wf.get(True, wf.get("on", {})) and "schedule" in wf.get(True, wf.get("on", {})), "cruzamento ainda dispara no push")

# 31/12/2026 (dono): folha do TCE-MS com até 3 tentativas, espera crescente e timeout maior
class _R:
    def __init__(self, ok): self.ok = ok
    def raise_for_status(self):
        if not self.ok: raise OSError("timeout")
    def json(self): return {"items": []}
class _S:
    def __init__(self, falhas): self.falhas, self.n, self.timeouts = falhas, 0, []
    def get(self, url, params=None, timeout=None):
        self.n += 1; self.timeouts.append(timeout)
        return _R(self.n > self.falhas)
esperas = []
s_ = _S(2)
ok(N._tce_get(s_, {}, esperas.append) == {"items": []} and s_.n == 3 and esperas == [30, 90] and set(s_.timeouts) == {180},
   f"TCE-MS: 3 tentativas com espera 30/90 s e timeout 180 s ({s_.n}, {esperas}, {s_.timeouts})")
try:
    N._tce_get(_S(3), {}, lambda x: None); ok(False, "TCE-MS: 3 falhas deveriam subir o erro")
except OSError:
    ok(True, "")

# 31/12/2026 (dono): 6 dígitos da Prefeitura de CG só em memória (método 2)
com_t = {"prefeitura_cg": [{"nome": "Ana Teste Zuvenko"}, {"nome": "Rui Teste Duplo"}, {"nome": "Sem Cpf Teste"}]}
fol = [{"nomefun": "ANA TESTE ZUVENKO", "cpf": "***.123.456-**"}, {"nomefun": "RUI TESTE DUPLO", "cpf": "***.111.111-**"},
       {"nomefun": "RUI TESTE DUPLO", "cpf": "***.222.222-**"}]
ok(N.cpf6_prefeitura_cg(com_t, lambda: fol) == 1 and com_t["prefeitura_cg"][0]["_cpf6"] == "123456"
   and "_cpf6" not in com_t["prefeitura_cg"][1], "Prefeitura CG: dígitos só para nome com um único CPF")

if erros:
    print("\n".join("❌ " + e for e in erros)); print(f"❌ nepotismo cruzado: {oks} OK · {len(erros)} erro(s)"); sys.exit(1)
print(f"✅ nepotismo cruzado (piloto, só fila privada): {oks} checagens OK")
