#!/usr/bin/env python3
"""Cofre Aberto MS — rodízio dos meses do PNCP em Aluguéis e Shows (03/12/2026), sem rede.

  rodízio    mês atual e anterior primeiro (o mais novo antes); depois os fechados pela leitura completa mais antiga;
             mês fechado com leitura completa há até 7 dias fica "em dia"; mês atual/anterior incompleto ou fechado há
             mais de 7 dias sem leitura completa = "atrasado" (falha)
  aluguéis   mês atrasado sai como falha da base no leitor de logs do ICP; mês só "em dia" não; contratações dos meses
             não lidos são mantidas
Uso: python3 tests/test_pncp_rodizio.py
"""
import contextlib, io, json, sys, tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import pncp_meses as pm  # noqa: E402
import registrar_execucao as rx  # noqa: E402

erros, ok = [], 0


def check(c, msg):
    global ok
    if c:
        ok += 1
    else:
        erros.append(msg); print("❌ " + msg)


def estado_base(saida, script, base, job="coletar_contratos_cg"):
    texto = f"2026-12-04T04:40:00.0Z ##[group]Run python3 -u scripts/{script}.py\n" + "".join(
        f"2026-12-04T04:41:{i % 60:02d}.0Z {l}\n" for i, l in enumerate(saida.splitlines()))
    an = rx.analisar_log(texto)
    estado, _ = rx.classificar({"conclusion": "success", "status": "completed", "steps": []}, "ok", an)
    return rx.estado_bases(job, estado, an, {})[base]


# ── rodízio ──
hoje = date(2026, 12, 4)
meses = pm.meses_do_ano(hoje)
check(len(meses) == 12 and meses[-1] == (date(2026, 12, 1), hoje), "meses de janeiro até hoje")
est = {"2026-03": {"lidoEm": "2026-12-01"}, "2026-05": {"lidoEm": "2026-11-20"}, "2026-07": {"lidoEm": "2026-12-03"}}
ordem = [pm.chave(i) for i, _ in pm.ordem(meses, est, hoje)]
check(ordem[:2] == ["2026-12", "2026-11"], f"mês atual e anterior primeiro, o mais novo antes ({ordem[:2]})")
check(ordem[2:4] == ["2026-10", "2026-09"], f"depois os fechados nunca lidos, o mais novo antes ({ordem[2:4]})")
check(ordem[-3:] == ["2026-05", "2026-03", "2026-07"], f"por último os lidos há menos tempo ({ordem[-3:]})")
check(pm.situacao("2026-12", False, {"lidoEm": "2026-12-03"}, hoje) == "atrasado", "mês atual incompleto = atrasado")
check(pm.situacao("2026-11", False, {"lidoEm": "2026-12-03"}, hoje) == "atrasado", "mês anterior incompleto = atrasado")
check(pm.situacao("2026-03", False, {"lidoEm": "2026-11-27"}, hoje) == "em_dia", "fechado lido há 7 dias = em dia")
check(pm.situacao("2026-03", False, {"lidoEm": "2026-11-26"}, hoje) == "atrasado", "fechado lido há 8 dias = atrasado")
check(pm.situacao("2026-03", False, {}, hoje) == "atrasado", "fechado nunca lido por inteiro = atrasado")
check(pm.situacao("2026-03", True, {}, hoje) == "lido", "leitura completa = lido")
check(pm.situacao("2026-01", False, {"lidoEm": "2026-01-31"}, date(2026, 2, 3)) == "atrasado", "janeiro é o mês anterior em fevereiro")

# ── aluguéis ──
import coletar_alugueis as ca  # noqa: E402

ca.HOJE = hoje
ca.locador = lambda c: {}
anterior = {"pncp": {"lista": [{"id": "X-1", "data": "2026-03-10", "valor": 1000},
                               {"id": "X-2", "data": "2026-12-02", "valor": 2000}]}}
ca.carregar = lambda nome: anterior if nome == "alugueis.json" else {}
reg = lambda k, d: {"numeroControlePNCP": k, "objetoCompra": "locação de imóvel para a sede", "amparoLegal": {"codigo": 17},
                    "orgaoEntidade": {"cnpj": "1", "razaoSocial": "Órgão", "esferaId": "M"}, "unidadeOrgao": {},
                    "dataPublicacaoPncp": d + "T00:00:00", "valorTotalEstimado": 10}


def rodar_alugueis(incompletos, cache):
    def listar(ini, fim, mod):
        m = ini.strftime("%Y-%m")
        if m in incompletos:
            ca.MOTIVOS[m] = f"modalidade {mod}, página 1: tempo do passo esgotado"
            return [], False
        return ([reg(f"N-{m}", f"{m}-05")] if mod == 8 else []), True
    ca.listar, ca.MOTIVOS = listar, {}
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = ca.pncp(cache)
    return r, buf.getvalue()


fechados_ok = {f"2026-{m:02d}": {"lidoEm": "2026-12-02"} for m in range(1, 11)}
cache = {"_meses": json.loads(json.dumps(fechados_ok))}
(contr, atras, pub), saida = rodar_alugueis({"2026-03"}, cache)
check(atras == [], f"aluguéis: fechado em dia não atrasa ({atras})")
check(estado_base(saida, "coletar_alugueis", "alugueis") not in rx.RUIM, "aluguéis: mês fechado em dia não é falha da base")
check(any(c["id"] == "X-1" for c in contr), "aluguéis: contratação do mês não lido é mantida")
check(cache["_meses"]["2026-12"]["lidoEm"] == "2026-12-04" and cache["_meses"]["2026-03"]["lidoEm"] == "2026-12-02",
      "aluguéis: data da leitura de cada mês atualizada só onde a leitura foi completa")
check(any(x["mes"] == "2026-03" and x["situacao"] == "em_dia" and x["lidoEm"] == "2026-12-02" for x in pub),
      "aluguéis: o JSON publica a data da leitura de cada mês")
cache = {"_meses": json.loads(json.dumps(fechados_ok))}
(contr, atras, pub), saida = rodar_alugueis({"2026-12"}, cache)
check(atras == ["2026-12"], "aluguéis: mês atual incompleto atrasa")
check(estado_base(saida, "coletar_alugueis", "alugueis") in rx.RUIM, "aluguéis: mês atual incompleto continua falha da base (regra não muda)")
check(estado_base(saida, "coletar_alugueis", "shows") not in rx.RUIM, "aluguéis: a falha não é atribuída a Shows")
check(any(c["id"] == "X-2" for c in contr), "aluguéis: contratação do mês atual não lido é mantida")

print(f"{'✅' if not erros else '❌'} {ok} checagens OK · {len(erros)} erros")
sys.exit(1 if erros else 0)
