"""Conferidores novos do plano ICP de 15/12/2026 (blocos 2–4), com fonte simulada:
STF (DadosJusBr ministro a ministro), Prefeitura CG (SIG empenho a empenho),
Câmara CG (folha dos gabinetes), Judiciário (mais campos do sumário) e o
casamento exato de grupo no PNCP × portal. Sem rede."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import conferencia_pncp as cpncp  # noqa: E402
import validar_fontes as vf  # noqa: E402

erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


# STF: fonte igual ao site confere; valor trocado diverge
import coletar_stf as cs  # noqa: E402
d = vf.J("stf.json")
ult = d["remuneracao"]["ultimoMes"]
cs.mes_stf = lambda a, m: {"mes": ult["mes"], "ministros": [dict(p) for p in ult["ministros"]]}
vf.get = lambda *a, **k: None
r = vf.v_stf()
check(r["resultado"] == "confere" and r["conferidos"] == 4 * len(ult["ministros"]),
      f"STF confere ministro a ministro ({r['conferidos']} itens)")
cs.mes_stf = lambda a, m: {"mes": ult["mes"], "ministros": [
    {**p, "liquido": p["liquido"] + 1000} if i == 0 else dict(p) for i, p in enumerate(ult["ministros"])]}
check(vf.v_stf()["resultado"] == "diverge", "STF líquido diferente na fonte diverge")

# Prefeitura CG: empenho a empenho; divergência plantada aparece, pago não é comparado
desps = vf.J("prefeitura.json")["despesas"][:50]
linhas = []
for x in desps:
    k = vf.id_empenho_cg(x).split("/")
    linhas.append({"ano": k[0], "uge": k[1], "num": k[2], "total_empenhado": x["empenhado"],
                   "cnpjfornecedor": x["cnpj"], "dataempenho": x["data"], "total_pago": 0})
vf._sig_exportacao_despesas = lambda ano, categoria="": linhas  # campos com os nomes reais da exportação (cnpjfornecedor)
orig_j = vf.J
vf.J = lambda n: {"ano": 2026, "despesas": desps} if n == "prefeitura.json" else orig_j(n)
sem_cnpj = sum(1 for x in desps if not vf._dig(x.get("cnpj")))
r = vf.v_prefeitura_cg()
check(r["resultado"] == "confere" and r["registrosConferidosUmAUm"] == 50 - sem_cnpj,
      "Prefeitura CG confere empenho a empenho (pago congelado fora da comparação)")
linhas[0]["total_empenhado"] += 5000
r = vf.v_prefeitura_cg()
check(r["resultado"] == "diverge" and r["registrosConferidosUmAUm"] == 49 - sem_cnpj + (0 if vf._dig(desps[0].get("cnpj")) else 1),
      "Prefeitura CG empenhado diferente diverge e não conta como conferido")
linhas[0]["total_empenhado"] -= 5000
# 16/12/2026: CNPJ ausente no site fica "não verificado" e o empenho não conta como conferido um a um
i1 = next(i for i, x in enumerate(desps) if vf._dig(x.get("cnpj")))
desps[i1] = {**desps[i1], "cnpj": ""}
r = vf.v_prefeitura_cg()
check(r["registrosConferidosUmAUm"] == 50 - sem_cnpj - 1 and r.get("naoVerificadoCnpj") == sem_cnpj + 1 and vf.id_empenho_cg(desps[i1]) not in r["idsConferidos"],
      "Prefeitura CG: CNPJ ausente no site = não verificado (não conta como igual)")
vf.J = orig_j

# Câmara CG: folha simulada igual aos gabinetes do site
import coletar_verba_camara_cg as cv  # noqa: E402
cam = vf.J("camara_municipal.json")
regs = []
for v in cam["vereadores"]:
    g = v.get("gabinete") or {}
    for i in range(g.get("numFuncionarios") or 0):
        regs.append({"NOME": f"Servidor {i}", "CARGO": "Assessor", "DIVISAO": v["nome"],
                     "PROVENTOS": round((g.get("gastoPessoalMensal") or 0) / max(1, g.get("numFuncionarios") or 1), 2)})
cv.baixar_folha_servidores = lambda: (regs, 11, 2026)
r = vf.v_camara_cg()
check(r["resultado"] == "nao_verificado" and r["conferidos"] == 0 and r["indicadorTotais"]["comparados"] >= 1
      and r["indicadorTotais"]["diferentes"] == 0 and "indicador à parte" in r["metodo"],
      "Câmara CG: totais por gabinete são indicador à parte (não conta como conferido)")

# PNCP: grupo que casa um a um confere; objeto incompatível continua ambíguo
contratos = [{"cnpjFornecedor": "11111111000111", "assinatura": "2026-01-10", "valor": 100.0,
              "objeto": "COMPRA DE MATERIAL DE ESCRITORIO", "tipo": "Contrato (termo inicial)", "numero": "1"},
             {"cnpjFornecedor": "11111111000111", "assinatura": "2026-02-10", "valor": 200.0,
              "objeto": "SERVICO DE LIMPEZA PREDIAL", "tipo": "Contrato (termo inicial)", "numero": "2"}]
cand = [{"empenho": "10", "empenhado": 100.0, "descricao": "MATERIAL DE ESCRITORIO PARA SECRETARIA"},
        {"empenho": "11", "empenhado": 200.0, "descricao": "LIMPEZA PREDIAL DO PREDIO SEDE"}]
check(cpncp._grupo_casa_exato(contratos[0], contratos, cand, "2026"),
      "PNCP grupo com casamento exato valor+objeto confere")
cand[1]["descricao"] = "OUTRA COISA QUALQUER"
check(not cpncp._grupo_casa_exato(contratos[0], contratos, cand, "2026"),
      "PNCP objeto incompatível continua ambíguo (sem afrouxar)")

# 16/12/2026 (decisão do dono de 16/12/2026): selo mostra "na mesma fonte da coleta"
import gerar_icp as gi  # noqa: E402
check(gi.mesma_fonte("reconsulta na mesma fonte (PNCP) — confirma a leitura", "verificado")
      and gi.mesma_fonte("reconsulta nas mesmas fontes da coleta", "parcial")
      and not gi.mesma_fonte(None, "verificado") and not gi.mesma_fonte("reconsulta na mesma fonte", "falha_coleta")
      and not gi.mesma_fonte("DivulgaCand do TSE: outro serviço do mesmo órgão", "verificado"),
      "selo com 'na mesma fonte da coleta' só onde a conferência é reconsulta na mesma fonte")

# 16/12/2026: emendas em rodízio — a nunca tentada nos últimos 30 dias vem antes da tentada há mais tempo
import json as _json, tempfile as _tf, pathlib as _pl  # noqa: E402
_d = _pl.Path(_tf.mkdtemp())
_hoje = vf._hoje_cg()
with open(_d / "icp_verificacoes.jsonl", "w", encoding="utf-8") as _fh:
    for _em, _ids in ((str(_hoje - __import__("datetime").timedelta(days=40)), ["E0|1|01/2026"]),
                      (str(_hoje - __import__("datetime").timedelta(days=5)), ["E1|1|01/2026"]),
                      (str(_hoje - __import__("datetime").timedelta(days=1)), ["E2|1|01/2026"])):
        _fh.write(_json.dumps({"base": "emendas", "em": _em + "T01:00:00", "idsConferidos": _ids}) + "\n")
_orig_dados, vf.DADOS = vf.DADOS, _d
_u = vf._ultima_tentativa_emendas()
vf.DADOS = _orig_dados
_ordem = sorted(["E2", "E1", "E0", "E3"], key=lambda e: (_u.get(e, ""), e))
check("E0" not in _u and _ordem[:2] == ["E0", "E3"] and _ordem[-1] == "E2",
      "emendas: rodízio põe primeiro as nunca tentadas em 30 dias e por último a tentada mais recentemente")

sys.exit(1 if erros else 0)
