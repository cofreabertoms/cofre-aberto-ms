#!/usr/bin/env python3
"""Emenda federal até a ponta (decisão do dono de 16/12/2026, item 4):
vínculo só declarado pela fonte, fundos sem dupla contagem, CPF zerado,
cobertura declarada e página da fiscalização com os blocos novos."""
import json, re, sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import coletar_emendas_ponta as ponta  # noqa: E402

falhas = []


def checa(nome, cond, detalhe=""):
    print(("✅ " if cond else "❌ ") + nome + (f" — {detalhe}" if detalhe and not cond else ""))
    if not cond:
        falhas.append(nome)


# classificação da fonte: só declaração da fonte fecha vínculo
checa("fonte 706 é Emenda Pix", "transferência especial" in (ponta.classifica_fonte("1.706")[0] or ""))
checa("complemento 3110 é emenda individual",
      ponta.classifica_fonte("1600.3110000")[0] == "emenda individual")
checa("complemento 1130 é comissão",
      ponta.classifica_fonte("1.600", complemento_codigo="1130")[0] == "emenda de comissão")
checa("complemento 3210 (estadual) fica fora do recorte federal",
      ponta.classifica_fonte("1.621.3210")[0] is None
      and ponta.classifica_fonte("1.621.3210")[1].startswith("nao_federal"))
checa("fonte comum não vira emenda", ponta.classifica_fonte("1.500", "Recursos não Vinculados")[0] is None)
checa("descrição local de emenda federal fecha",
      ponta.classifica_fonte("1.600", "EMENDAS PARLAMENTARES FEDERAL")[0] is not None)
checa("emenda de vereador não fecha como federal",
      ponta.classifica_fonte("1.500", "EMENDAS PARLAMENTARES DOS VEREADORES")[0] is None)

# escopo: só MS (IBGE 50) nas tarefas e nos municípios do Transferegov
tarefas = ponta.tarefas()
checa("76 prefeituras do interior na coleta", len(tarefas) == 76, str(len(tarefas)))
checa("todas com IBGE iniciado em 50", all(str(c["ibge"]).startswith("50") for _f, c in tarefas))
checa("79 municípios de MS para o Transferegov", len(ponta.municipios_ms()) == 79)

d = json.load(open(RAIZ / "dados/emendas_ponta.json", encoding="utf-8"))
regs, cob, t = d["registros"], d["cobertura"], d["totais"]
checa("cobertura cobre as 76 prefeituras", len(cob) == 76, str(len(cob)))
checa("toda cidade não ok tem motivo datado",
      all(c.get("motivo") and "não verificado" in c["motivo"] for c in cob if c["status"] != "ok"))
checa("totais batem com os registros",
      t["registros"] == len(regs)
      and abs(t["pago"] - round(sum(r["pago"] for r in regs), 2)) < 0.01
      and abs(t["empenhado"] - round(sum(r["empenhado"] for r in regs), 2)) < 0.01)
checa("todo registro declara o vínculo", all(r.get("vinculo") and r.get("tipoEmenda") for r in regs))
checa("autor só com código da emenda", all(r["codigoEmenda"] for r in regs if r.get("autor")))
checa("nenhuma câmara nos registros",
      not any(re.search(r"\bCAMARA\b", ponta.norm(r.get("entidade"))) for r in regs))
checa("fundos presentes na ponta", (t.get("emFundos") or {}).get("registros", 0) > 0)
texto = json.dumps(d, ensure_ascii=False)
checa("CPF zerado no arquivo", not re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", texto))
checa("sem conta bancária/e-mail do Transferegov",
      "numero_conta" not in texto and "email_camara" not in texto and "@" not in texto)
tg = d.get("transferegovPix") or {}
checa("planos Pix do Transferegov coletados", (tg.get("planos") or 0) > 0, str(tg.get("planos")))
checa("plano Pix com autor e código da emenda",
      all(x.get("autor") and x.get("codigoEmenda") for x in tg.get("lista") or []))

fisc = json.load(open(RAIZ / "dados/fiscalizacao_interior.json", encoding="utf-8"))
pn = (fisc.get("emendas") or {}).get("pontaNova") or {}
checa("fiscalização resume a ponta nova", pn.get("registros") == t["registros"])
pagina = (RAIZ / "fiscalizacao-do-interior-ms/index.html").read_text(encoding="utf-8")
checa("página tem bloco da fonte de recurso", "fonte de recurso do empenho, incluindo os fundos" in pagina)
checa("página tem bloco do Transferegov", "plano de ação e de trabalho no Transferegov" in pagina)
checa("página não promete vínculo inventado", "nenhum vínculo" in pagina.lower())

print(f"\n{'❌ FALHAS: ' + ', '.join(falhas) if falhas else '✅ test_emendas_ponta: tudo verde'}")
sys.exit(1 if falhas else 0)
