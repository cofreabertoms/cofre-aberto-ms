#!/usr/bin/env python3
"""Cofre Aberto MS — preços PNCP religados (16/12/2026), sem rede.

  listagem   página que não vem ou prazo esgotado = mês incompleto com motivo (rodízio pncp_meses),
             nunca leitura completa; 204 é vazio legítimo e completo
  montar     ignora chaves internas do cache (_meses), publica meses do rodízio e total de preços
  fornecedor pessoa física sai só como "pessoa física", sem nome e sem CPF
Uso: python3 tests/test_precos_rodizio.py
"""
import json, sys, tempfile, time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import coletar_precos as cp  # noqa: E402

erros, ok = [], 0


def check(c, msg):
    global ok
    if c:
        ok += 1
    else:
        erros.append(msg); print("❌ " + msg)


class Resp:
    def __init__(self, status, corpo=None):
        self.status_code, self._corpo, self.headers = status, corpo, {}

    def json(self):
        return self._corpo


ini, fim = date(2026, 12, 1), date(2026, 12, 16)
prazo = time.monotonic() + 60

# 204 = sem compra no período: completo e vazio
cp.pl.requisitar = lambda url, **kw: Resp(204)
check(cp.listar(ini, fim, 6, prazo) == ([], True, None), "204 é leitura completa vazia")

# página que falha (500 nas tentativas) = incompleto com motivo
cp.pl.requisitar = lambda url, **kw: Resp(500)
cp.pl.esperar = lambda s: None
lst, completo, motivo = cp.listar(ini, fim, 6, prazo)
check(not completo and "500" in (motivo or ""), f"falha de página marca incompleto com motivo ({motivo})")

# prazo da listagem esgotado = incompleto, sem consultar
cp.pl.requisitar = lambda url, **kw: (_ for _ in ()).throw(AssertionError("não devia consultar"))
lst, completo, motivo = cp.listar(ini, fim, 6, time.monotonic() - 1)
check(not completo and "tempo" in (motivo or ""), "prazo esgotado marca incompleto sem consultar")

# montar: _meses fora, meses e total publicados
with tempfile.TemporaryDirectory() as td:
    cp.SAIDA = Path(td) / "precos.json"
    compra = {"ano": cp.ANO, "orgao": "PREFEITURA X", "esfera": "M", "cidade": "X", "data": "2026-12-01",
              "modalidade": "Pregão", "link": "https://pncp.gov.br/app/editais/1/2026/1",
              "itens": [{"produto": "gasolina", "descricao": "gasolina comum", "unidade": "litro",
                         "quantidade": 10, "preco": v, "precoUnidade": v,
                         "fornecedor": "POSTO Y", "cnpjFornecedor": "12345678000190"} for v in (5.0, 5.5, 6.0)]}
    meses = [{"mes": "2026-12", "lidoEm": "2026-12-16", "situacao": "lido"}]
    cp.montar({"_meses": {"2026-12": {"lidoEm": "2026-12-16"}}, "k1": compra}, meses)
    d = json.load(open(cp.SAIDA))
    check(d.get("meses") == meses and d.get("totalPrecos") == 3 and len(d["produtos"]) == 1,
          f"montar publica meses e total ({d.get('totalPrecos')})")

# fornecedor pessoa física: sem nome, sem CPF
def get_fake(url, params=None, tent=4):
    if url.endswith("/itens"):
        return [{"numeroItem": 1, "descricao": "gasolina comum", "unidadeMedida": "litro",
                 "quantidade": 10, "temResultado": True}]
    return [{"valorUnitarioHomologado": 5.9, "quantidadeHomologada": 10,
             "nomeRazaoSocialFornecedor": "MARIA DA SILVA", "niFornecedor": "12345678909"}]


cp.get = get_fake
its = cp.itens_da_compra({"cnpj": "12345678000190", "ano": 2026, "seq": 1})
check(len(its) == 1 and its[0]["fornecedor"] == "pessoa física" and its[0]["cnpjFornecedor"] is None,
      f"pessoa física sem nome e sem CPF ({its})")

print(f"\n{ok} verificações ok, {len(erros)} erro(s)")
sys.exit(1 if erros else 0)
