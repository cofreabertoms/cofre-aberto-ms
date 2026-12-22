#!/usr/bin/env python3
"""Pente-fino (17/12/2026): privacidade e método.
- o leitor de sócios da Receita nunca grava CPF (nem os 6 dígitos), só nome; sócio PJ leva só a raiz do CNPJ;
- o cruzamento com eleitos/doadores sai como chave pública (eleito2024:...:cpf|nome, doador2024:...);
- fora de MS, sócio só por nome (sem dígitos) não entra;
- faixa etária da Receita × ano de nascimento;
- todas as trilhas do arquivo de método têm código, fontes, cálculo, peso e falsos positivos; a pontuação segue a config.
"""
import csv, gzip, json, os, re, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
erros, oks = [], 0


def check(c, m):
    global oks
    if c:
        oks += 1
    else:
        erros.append(m)


tmp = Path(tempfile.mkdtemp())
os.environ["PF_RECEITA_DIR"] = str(tmp)
import pf_receita  # noqa: E402
import pf_eleitos  # noqa: E402

(tmp / "basicos.txt").write_text("11111111\n22222222")
CPF_A, CPF_B = "***123456**", "***654321**"
linhas_falsas = [
    ["11111111", "2", "MARIA FULANA DE TAL", CPF_A, "49", "20200101", "", "***000000**", "", "00", "5"],
    ["11111111", "1", "EMPRESA SOCIA LTDA", "33333333", "22", "20190101", "", "", "", "00", "0"],
    ["99999999", "2", "JOAO CICLANO", CPF_B, "49", "20200101", "", "", "", "00", "6"],      # fora de MS, cruza por CPF
    ["88888888", "2", "PEDRO HOMONIMO", "***777777**", "49", "20200101", "", "", "", "00", "6"],  # fora de MS, só nome
    ["77777777", "2", "ANA SEM LIGACAO", "***111111**", "49", "20200101", "", "", "", "00", "4"],  # fora de MS, nada
]
pf_receita.linhas = lambda nome, mes=None: iter(linhas_falsas)
pf_receita._cofre_tse = lambda: {}
pf_receita._eleitos_municipais = lambda: ({("JOAO CICLANO", "654321"): ["tse2024:1"]},
                                          {"PEDRO HOMONIMO": [("tse2024:2", 1975)], "MARIA FULANA DE TAL": [("tse2024:3", 1980)]},
                                          pf_eleitos.faixa_compativel)
pf_receita.socios("0")
txt = gzip.open(tmp / "socios_0.csv.gz", "rt").read()
rows = list(csv.DictReader(gzip.open(tmp / "socios_0.csv.gz", "rt")))
check(not re.search(r"123456|654321|777777|000000|\*\*\*", txt), "nenhum dígito de CPF (nem mascarado) no arquivo de sócios")
check({r["basico"] for r in rows} == {"11111111", "99999999"}, f"guarda MS + fora de MS confirmado por CPF: {[r['basico'] for r in rows]}")
check(next(r for r in rows if r["tipo"] == "1")["cnpjSocio"] == "33333333", "sócio PJ leva só a raiz do CNPJ")
check(all(r["cnpjSocio"] == "" for r in rows if r["tipo"] == "2"), "sócio PF sem documento")
check(next(r for r in rows if r["basico"] == "99999999")["tse"] == "eleito2024:tse2024:1:cpf", "cruzamento por CPF vira chave pública :cpf")
check(next(r for r in rows if r["nome"].startswith("MARIA"))["tse"] == "eleito2024:tse2024:3:nome", "nome único + faixa compatível vira :nome")
check(pf_eleitos.faixa_compativel("5", 1980) and not pf_eleitos.faixa_compativel("3", 1950), "faixa etária da Receita × nascimento")
check(pf_receita._cpf6("***123456**") == "123456" and pf_receita._cpf6("12345678901") == "456789", "6 dígitos do meio (só memória)")

check(pf_receita.sem_cpf("FULANA DE TAL 12345678901") == "FULANA DE TAL" and pf_receita.sem_cpf("ACME LTDA") == "ACME LTDA",
      "CPF do dono sai da razão social de MEI (Receita)")

cfg = json.loads((ROOT / "config" / "pente_fino_trilhas.json").read_text(encoding="utf-8"))
cods = [t["codigo"] for t in cfg["trilhas"]]
check(len(cods) == len(set(cods)), "códigos de trilha únicos")
for t in cfg["trilhas"]:
    check(all(t.get(k) for k in ("codigo", "nome", "status", "fontes", "calculo", "peso")) and isinstance(t.get("falsosPositivosConhecidos"), list),
          f"trilha {t.get('codigo')} completa (fontes, cálculo, peso, falsos positivos)")
    check(t["status"] in cfg["status"], f"trilha {t['codigo']}: status conhecido")
    check(not re.search(r"\bfraude\b", json.dumps(t, ensure_ascii=False), re.I), f"trilha {t['codigo']}: sem a palavra 'fraude'")

import pf_motor  # noqa: E402
S = pf_motor.Sinais()
S.add("k", {"orgao": "Prefeitura de X", "pago": 1.0}, "POL-01", 1.0, "t", {}, [])
S.add("k", {"orgao": "Prefeitura de X", "pago": 1.0}, "EMP-06", 0.5, "u", {}, [])
c = pf_motor.pontuar(S)[0]
esperado = round(pf_motor.PESO["POL-01"] * 1.0 * pf_motor.FATOR + pf_motor.PESO["EMP-06"] * 0.5 * pf_motor.FATOR)
check(c["pontuacao"] == min(100, esperado) and c["nivel"] == "alto", f"pontuação pela config ({c['pontuacao']} × {esperado})")
check("não acusa" in pf_motor.dossie(c), "dossiê traz a frase fixa do Pente-fino")
check(pf_motor.FRASE_DOACAO.startswith("Doação a campanha é legal"), "frase obrigatória do sinal de doação (dono, 17/12/2026)")
check("EMP-02" in pf_motor.CONFERIR_DOC, "CNPJ baixado/inapto exige conferir o documento de pagamento antes de publicar")
check(pf_motor.sem_cpf("FULANO 123.456.789-01") == "FULANO", "motor tira CPF do nome do fornecedor MEI")
check(pf_motor.sem_cpf("FULANO 12345678901 LTDA") == "FULANO LTDA"
      and pf_receita.sem_cpf("FULANO 123.456.789-01 LTDA") == "FULANO LTDA",
      "CPF no meio do nome também sai na Receita e no motor")
check(pf_motor.sem_numero_cpf('{"socio": "FULANO 12345678901"}') == '{"socio": "FULANO [número retirado]"}',
      "limpeza da fila cobre grafo/estatística/pontuação, não só casos e dossiês")

import yaml
wf_txt = (ROOT / ".github/workflows/pente-fino.yml").read_text(encoding="utf-8")
wf = yaml.safe_load(wf_txt)
jobs = wf["jobs"]
check(list(jobs) == ["receita", "sancoes", "pncp", "trilhas", "entrega"], "varredura dividida em 5 jobs")
check([jobs[j]["timeout-minutes"] for j in jobs] == [110, 25, 50, 25, 15], "timeout próprio por job, nenhum perto de 5h")
check("always()" in str(jobs["entrega"].get("if")) and "always()" in str(jobs["trilhas"].get("if")),
      "trilhas e entrega rodam com o que ficou pronto")
check(wf_txt.count("pf_checkpoint.py baixar") == 3 and wf_txt.count("pf_checkpoint.py guardar") == 3,
      "checkpoint cifrado restaurado/guardado nas 3 fontes")
check("--valor-tcu 250000" in wf_txt and "--max 800" in wf_txt, "lotes TCU/CNJ e itens PNCP com teto")
for nome in ("pf_sancoes.py", "pf_pncp_compras.py", "pf_atas.py"):
    txt = (ROOT / "scripts" / nome).read_text(encoding="utf-8")
    check("--minutos" in txt and "cancel_futures=True" in txt, f"{nome} para no prazo interno e grava o que voltou")
import pf_sancoes
check(all(x in Path(pf_sancoes.__file__).read_text(encoding="utf-8") for x in ('ceis_cnep("ceis")', 'ceis_cnep("cnep")', "cepim", "leniencia")),
      "CEIS/CNEP/CEPIM/leniência por arquivo completo")
lote, pend = pf_sancoes.selecionar_tcu(
    {"1"*14: 300000, "2"*14: 20000, "3"*14: 9000, "4"*14: 100000},
    {"1"*14: {"em": "2026-01-01", "certidoes": []}, "4"*14: {"em": "2026-01-01", "certidoes": []}},
    valor_minimo=250000, maximo=10)
check([c for c, _, _ in lote] == ["1"*14, "2"*14] and not pend,
      "TCU/CNJ só novo ≥10 mil ou ≥250 mil com cache vencido")
check("pf-checkpoint-" in (ROOT / "scripts/pf_checkpoint.py").read_text(encoding="utf-8"),
      "checkpoint em ramo próprio da fila privada, cifrado")
import pf_checkpoint, tempfile as _tempfile
with _tempfile.TemporaryDirectory() as _tmp:
    _raiz = Path(_tmp)
    (_raiz / "pente_fino_tmp/receita").mkdir(parents=True)
    (_raiz / "pente_fino_tmp/tse").mkdir(parents=True)
    (_raiz / "pente_fino_tmp/receita_ms.sqlite").write_text("x")
    _antes = pf_checkpoint.ROOT
    pf_checkpoint.ROOT = _raiz
    _cams = [str(c) for c in pf_checkpoint.caminhos_checkpoint(
        "receita", ["pente_fino_tmp/receita", "pente_fino_tmp/tse", "pente_fino_tmp/receita_ms.sqlite"])]
    pf_checkpoint.ROOT = _antes
check("pente_fino_tmp/receita" not in _cams and "pente_fino_tmp/receita_ms.sqlite" in _cams,
      "checkpoint completo sem CSV intermediário (push não estoura o limite do GitHub)")
check('if [ -s ../pente_fino_tmp/fila/casos.json ]' in wf_txt and 'DEST="execucoes/${{ github.run_id }}"' in wf_txt,
      "entrega sem casos não apaga a varredura boa do mês (só relatório em execucoes/)")
check("--exclude='relatorio-execucao.*'" in wf_txt,
      "trava de CPF ignora o id da execução (11 dígitos) no relatório")
check(pf_motor.incompleto_env("receita:success,sancoes:failure,pncp:skipped") == ["sancoes"],
      "incompleto só lista job que não passou (success não é incompleto)")
check("--threads 4" in wf_txt and "Retry-After" in (ROOT / "scripts/pf_pncp_compras.py").read_text(encoding="utf-8"),
      "PNCP/TCU com menos threads e espera maior no 429 (lote não queima em erro)")

aprovados = json.loads((ROOT / "config/pente_fino_casos_aprovados.json").read_text(encoding="utf-8"))["casos"]
check(len(aprovados) == 20 and all(c["aprovadoEm"] == "2026-12-18" for c in aprovados), "20 casos aprovados pelo dono em 18/12/2026")
check(all(c["verificacaoDocumento"] != "pendente" for c in aprovados if "EMP-02" not in c["trilhas"]), "só EMP-02 aguarda documento")
check(sum(t["status"] == "ativa" for t in cfg["trilhas"]) == 17, "17 trilhas ativas na Fase 6")
gen = (ROOT / "scripts/gerar_pente_fino.py").read_text(encoding="utf-8")
check('"problema-na-fonte"' in gen and "Problema na fonte" in gen, "EMP-02 pendente não publica; placeholder vira problema na fonte")
check('"/auditoria/"' in gen and '"/alertas-de-contratos-ms/"' in gen, "redirects Auditoria e Alertas para Sinais de alerta")
check('("Sinais de alerta", "/pente-fino/")' in (ROOT / "scripts/mapa_site.py").read_text(encoding="utf-8"), "menu aponta Sinais de alerta (endereço /pente-fino/ mantido)")
check("Sinais de alerta nos gastos públicos de MS" in gen and "Como funciona Sinais de alerta" in gen,
      "nome público Sinais de alerta na página e no Como funciona (22/12/2026); endereço mantido")
check(not re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", json.dumps(aprovados)), "casos aprovados sem CPF formatado")
check(all(isinstance(f, dict) and f.get("nome") and f.get("detalhe") for c in aprovados for f in c["fontes"]),
      "fontes dos casos nomeadas, com destino/limitação (nunca só 'fonte oficial')")
urls_fontes = [f.get("url") or "" for c in aprovados for f in c["fontes"]]
check(not any(u.endswith("cnpjreva_solicitacao.asp") or u.endswith("/divulga/#/home") for u in urls_fontes),
      "sem link genérico pedindo CNPJ nem página inicial do TSE")
check(all("?cnpj=" + re.sub(r"\D", "", c["cnpj"]) in f["url"] for c in aprovados
          if c["verificacaoDocumento"] != "problema-na-fonte" for f in c["fontes"] if f["nome"].startswith("Receita Federal")),
      "Receita abre preenchida com o CNPJ do caso")
check(not any(f["nome"].startswith("Receita Federal") for c in aprovados
              if c["verificacaoDocumento"] == "problema-na-fonte" for f in c["fontes"]),
      "problema na fonte não linka CNPJ placeholder/de terceiro na Receita")
ipd = next(c for c in aprovados if c["id"] == "de2c96835b")
check(any("cnpj=64024252000133" in (f.get("url") or "") for f in ipd["fontes"])
      and any("/despesas/camara_municipal_de_nioaque/" in (f.get("url") or "") for f in ipd["fontes"]),
      "IPD Nioaque: Receita preenchida e despesas 2026 da câmara")
check(pf_motor.link_receita("64.024.252/0001-33").endswith("?cnpj=64024252000133")
      and "/2045202024/120002183318/2024/91138" in pf_motor.fonte_tse(
          {"id": "tse2024:120002183318", "urna": "Mario Do Gesso", "codigoUE": "91138", "codigoEleicao": "619"})["url"]
      and "url" not in pf_motor.fonte_tse(
          {"id": "tse2024:120002482460", "urna": "Hélio Acosta", "codigoUE": "91847", "codigoEleicao": "6120"}),
      "motor: Receita/TSE diretos; eleição suplementar sem direto vira não verificado")

check(pf_motor.cnpj_placeholder("33333333000000") and pf_motor.cnpj_placeholder("01010101010179"), "placeholder de CNPJ fora do motor")
check(pf_motor.credor_publico("INSS - PARCELAMENTO") and pf_motor.credor_publico("FOLHA DE PAGTO"), "credor público/folha fora do motor")
check('est = rec.estab(a["cnpj"])  # exato' in (ROOT / "scripts/pf_motor.py").read_text(encoding="utf-8"), "EMP-02 sem fallback para matriz da raiz")
# LIC-01/03/04 com atas sintéticas: lance único, concorrentes ligados e rodízio; sem CNPJ na ata, nenhum sinal
class _RecFalsa:
    def empresa(self, raiz):
        return {"razao": f"EMPRESA {raiz} LTDA"}
    def socios(self, raiz):
        return [{"nome": "SOCIO COMUM 12345678901"}] if raiz in ("11111111", "22222222") else [{"nome": f"SOCIO {raiz}"}]
    def matriz(self, raiz):
        return {"logradouro": "RUA A", "numero": "10", "complemento": "", "cep": "79000000",
                "ddd1": "67", "tel1": "99990000", "email": ""} if raiz in ("33333333", "44444444") else \
               {"logradouro": f"RUA {raiz}", "numero": "1", "complemento": "", "cep": "79000001",
                "ddd1": "67", "tel1": f"9{raiz[:7]}", "email": ""}
_pncp = Path(tempfile.mkdtemp())
_compras, _itens, _atas = [], [], []
def _compra(nc, valor=100000):
    return {"numeroControlePNCP": nc, "modalidadeId": 6, "modalidadeNome": "Pregão", "amparoLegal": {},
            "valorTotalHomologado": valor, "objetoCompra": "Objeto teste", "_orgao": "99999999000199",
            "_ente": "prefeitura", "_slug": "5000000", "_cidade": "Cidade Teste", "anoCompra": 2026, "sequencialCompra": 1}
def _item(nc, cnpj):
    return {"numeroControlePNCP": nc, "itens": [{"numeroItem": 1, "descricao": "Item", "unidadeMedida": "un",
            "resultados": [{"niFornecedor": cnpj, "nomeRazaoSocialFornecedor": "Vencedora", "valorTotalHomologado": 100000}]}]}
_compras.append(_compra("L1")); _itens.append(_item("L1", "11111111000111"))
_atas.append({"numeroControlePNCP": "L1", "licitantes": 3, "licitantesComLance": 1, "cnpjsCitados": [], "atas": []})
_compras.append(_compra("L3")); _itens.append(_item("L3", "11111111000111"))
_atas.append({"numeroControlePNCP": "L3", "licitantes": 2, "licitantesComLance": 2,
              "cnpjsCitados": ["11111111000111", "22222222000122"], "atas": []})
for _i, _v in enumerate(["33333333000133", "44444444000144", "33333333000133", "44444444000144"]):
    _compras.append(_compra(f"R{_i}")); _itens.append(_item(f"R{_i}", _v))
    _atas.append({"numeroControlePNCP": f"R{_i}", "licitantes": 2, "licitantesComLance": 2,
                  "cnpjsCitados": ["33333333000133", "44444444000144"], "atas": []})
for _nome, _linhas in (("compras.jsonl", _compras), ("itens.jsonl", _itens), ("atas.jsonl", _atas)):
    (_pncp / _nome).write_text("\n".join(json.dumps(x) for x in _linhas))
_S2, _stats2 = pf_motor.Sinais(), __import__("collections").defaultdict(int)
pf_motor.rodar_pncp(_S2, _stats2, _RecFalsa(), str(_pncp))
_trilhas2 = [s["trilha"] for c in _S2.casos.values() for s in c["sinais"]]
check(_stats2["LIC-01"] == 1 and _stats2["LIC-01 atasComCnpj"] == 5, f"LIC-01 lance único + cobertura das atas ({dict(_stats2)})")
check(_trilhas2.count("LIC-03") >= 2, f"LIC-03 sócio e endereço em comum ({_trilhas2})")
check(_trilhas2.count("LIC-04") == 2, f"LIC-04 rodízio 2x2 no mesmo grupo ({_trilhas2})")
check(not any("99990000" in s["texto"] for c in _S2.casos.values() for s in c["sinais"]),
      "LIC-03 não expõe telefone/endereço no texto do sinal")

# EXE-04: dezembro concentrado contra pares, folha fora, sem ano fechado não sinaliza
from datetime import date as _date
_pg = []
for _i in range(10):
    for _m in range(1, 13):
        _pg.append({"ente": "prefeitura", "slug": f"c{_i}", "cidade": f"Cidade {_i}", "portal": "",
                    "data": f"2026-{_m:02d}-10", "empenhado": 3000 if (_i == 0 and _m == 12) else 1000,
                    "pago": 0, "descricao": "material", "fornecedor": "EMPRESA"})
    _pg.append({"ente": "prefeitura", "slug": f"c{_i}", "cidade": f"Cidade {_i}", "portal": "",
                "data": "2026-12-20", "empenhado": 50000, "pago": 0,
                "descricao": "folha de pagamento 13o salario", "fornecedor": "FOLHA"})
_sin, _res = pf_motor.exe04_avaliar(_pg, _date(2027, 1, 15), {})
check(len(_sin) == 1 and _sin[0]["slug"] == "c0" and _res["folhaExcluida"] == 10,
      f"EXE-04 só a cidade concentrada, folha excluída ({_sin}, {_res})")
_sin2, _res2 = pf_motor.exe04_avaliar(_pg, _date(2026, 12, 19), {})
check(not _sin2 and _res2["ano"] == 2025, "EXE-04 não roda antes do ano fechar (dezembro incompleto)")

# COT-02: sem limite verificado nenhum sinal; mês acima com acumulado dentro não é sinal
_notas = [{"casa": "Casa X", "parlamentar": "Parl A", "data": f"2026-{_m:02d}-05", "valor": v, "url": ""}
          for _m, v in ((1, 100), (2, 100), (3, 500))]
_sin3, _res3 = pf_motor.cot02_avaliar(_notas, {"casas": {"Casa X": {"limiteMensal": None}}})
check(not _sin3 and _res3["semLimiteVerificado"]["Casa X"] == 3, "COT-02 sem limite oficial: não verificado, sem sinal")
_sin4, _res4 = pf_motor.cot02_avaliar(_notas, {"casas": {"Casa X": {"limiteMensal": 300, "ato": "Ato 1", "fonte": "https://exemplo"}}})
check(not _sin4 and _res4["mesAcimaAcumuladoDentro"] == 1, "COT-02 mês acima com saldo acumulado dentro do teto não sinaliza")
_notas2 = _notas + [{"casa": "Casa X", "parlamentar": "Parl A", "data": "2026-04-05", "valor": 900, "url": ""}]
_sin5, _ = pf_motor.cot02_avaliar(_notas2, {"casas": {"Casa X": {"limiteMensal": 300, "ato": "Ato 1", "fonte": "https://exemplo"}}})
check(len(_sin5) == 1 and _sin5[0]["mes"] == "2026-04", f"COT-02 acumulado acima do teto sinaliza ({_sin5})")
_lim = json.loads((ROOT / "config/pente_fino_limites_cota.json").read_text(encoding="utf-8"))
check(all(v["limiteMensal"] is None and "não verificado" in v["situacao"] for v in _lim["casas"].values()),
      "limites COT-02 não preenchidos sem ato oficial conferido")

# Grafo Fase 3: componente sócio+endereço com político, contato só em hash
import pf_grafo
class _RecGrafo:
    def socios(self, raiz):
        return {"11111111": [{"nome": "SOCIO COMUM 12345678901", "tse": ""}],
                "22222222": [{"nome": "SOCIO COMUM 12345678901", "tse": "eleito2024:tse2024:9:cpf"}],
                "33333333": [{"nome": "OUTRO SOCIO", "tse": ""}]}[raiz]
    def matriz(self, raiz):
        base = {"logradouro": "RUA A", "numero": "10", "complemento": "", "cep": "79000000",
                "ddd1": "67", "tel1": "99990000", "email": "a@b.com", "municipio": "CAMPO GRANDE", "uf": "MS"}
        return base if raiz != "33333333" else {**base, "logradouro": "RUA B", "tel1": "98888000", "email": "c@d.com"}
_pg_g = [{"raiz": r, "pago": 1000, "ente": "prefeitura", "slug": "x"} for r in ("11111111", "22222222", "33333333")]
_g = pf_grafo.montar(_RecGrafo(), _pg_g, {"tse2024:9": {"urna": "Vereador Teste", "cargo": "Vereador", "cidade": "Cidade"}})
check(_g["resumo"]["componentesCom2OuMais"] == 1 and _g["resumo"]["componentesComPolitico"] == 1,
      f"grafo: 1 componente com político ({_g['resumo']})")
check(_g["componentes"][0]["politicos"][0]["eleito"] == "Vereador Teste", "grafo alcança o político pelo sócio")
check("99990000" not in json.dumps(_g) and "a@b.com" not in json.dumps(_g) and "RUA A" not in json.dumps(_g),
      "grafo sem telefone/e-mail/endereço em claro (só hash)")
check("12345678901" not in json.dumps(_g), "grafo sem número com formato de CPF no nome do sócio")

# Estatística Fase 4: Benford, simulação determinística, sem sinal novo
import pf_estatistica, random as _random
_rng = _random.Random(7)
_conformes = [10 ** _rng.uniform(2, 5) for _ in range(2000)]
_b = pf_estatistica.benford(_conformes)
check("mad" in _b and _b["mad"] < 0.01, f"Benford de valores conformes ({_b.get('mad')})")
check("não verificado" in pf_estatistica.benford([100, 200])["situacao"], "Benford com amostra curta é não verificado")
_sim1 = pf_estatistica.simular_falso_sinal([1000 * (i + 1) for i in range(40)], repeticoes=50)
_sim2 = pf_estatistica.simular_falso_sinal([1000 * (i + 1) for i in range(40)], repeticoes=50)
check(_sim1 == _sim2 and _sim1["falsoSinalEsperadoPorVarredura"]["5.0"] <= _sim1["falsoSinalEsperadoPorVarredura"]["3.5"],
      f"simulação de falso sinal reproduzível e limiar maior sinaliza menos ({_sim1})")

# Pontuação agregada Fase 5: saturação, vereador, taxa de acerto das decisões
_casos = [{"pontuacao": 80, "nivel": "alto", "pago": 1000, "orgao": "Prefeitura de X", "cidade": "X",
           "sinais": [{"trilha": "POL-01"}]},
          {"pontuacao": 10, "nivel": "baixo", "pago": 100, "orgao": "Prefeitura de X", "cidade": "X",
           "sinais": [{"trilha": "EMP-07"}]},
          {"pontuacao": 40, "nivel": "medio", "pago": 500, "orgao": "Câmara de X", "cidade": "X",
           "vereador": "Vereador Teste", "sinais": [{"trilha": "CAM-02"}]}]
_agg = pf_motor.pontuar_agregados(_casos, [{"trilhas": ["POL-01"], "desfecho": "confirmado"},
                                           {"trilhas": ["EMP-07"], "desfecho": "descartado"}])
check(_agg["orgaos"][0]["chave"] == "Prefeitura de X" and _agg["orgaos"][0]["pontuacao"] < 100,
      f"agregado por órgão com saturação ({_agg['orgaos']})")
check(_agg["vereadoresParlamentares"][0]["chave"] == "Vereador Teste", "agregado por vereador")
check(_agg["resumo"]["taxaAcerto"]["POL-01"]["taxaAcerto"] == 1.0, "taxa de acerto por trilha das decisões")
check("não verificado" in pf_motor.pontuar_agregados(_casos)["resumo"]["taxaAcerto"],
      "sem decisões, taxa de acerto é não verificada")

for e in erros:
    print(f"❌ {e}")
print(f"{'✅' if not erros else '❌'} Pente-fino: {oks} checagens OK, {len(erros)} erro(s)")
sys.exit(1 if erros else 0)
