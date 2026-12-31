#!/usr/bin/env python3
"""
Cofre Aberto MS — ICP | Índice de Confiabilidade Pública

Metodologia independente da própria plataforma (não é certificação do governo). Mede, para cada base de dados do site,
o quanto o número publicado pode ser comprovado: se foi conferido direto na fonte oficial, se está atualizado, se as
contas internas fecham, se a origem está documentada, se cada registro aponta para o documento original e se a coleta
automática está funcionando.

ENTRADAS (todas produzidas pelos robôs já existentes)
  dados/status_fontes.json           data da coleta e do dado mais recente de cada fonte (gerar_dados_abertos.py)
  dados/validacao_fontes.json        conferência independente na fonte oficial (validar_fontes.py)
  dados/icp_verificacoes.jsonl       histórico PERMANENTE das conferências (só acrescenta)
  dados/icp_execucoes*.json(l)       o que cada robô fez em cada coleta, com os avisos do log (registrar_execucao.py)
  dados/icp_testes_*.json            resultado dos testes por base (tests/test_integridade_dados.py, tests/test_variacoes.py)
  dados/camara_cg_revisao.json       conferência da leitura dos PDFs da Câmara de CG (validar_camara_cg.py)
  metodologia.html                   histórico público de correções (tabela "o que foi corrigido")

DIMENSÕES (0–100 cada; None = não avaliado)
  P precisão e validação   última conferência na fonte: confere 100 · mudou na fonte depois da coleta 90 ·
                           diverge 100×(1 − divergentes/conferidos), no máximo 40. Até 8 dias vale inteira; de 8 a 30
                           dias ×0,8; mais de 30 dias = não avaliado
  A atualização            falha de coleta 0. Senão: dado mais recente até o atraso normal da fonte = 100; acima,
                           cai até 20 quando chega a 2× o atraso normal
  I integridade matemática conferências da base nos testes: 100 × ok ÷ (ok + erros) − 2 por aviso (máx. −20)
  T transparência          5 critérios × 20: fonte oficial nomeada · link oficial · período de referência · método
                           documentado · arquivo de dados público
  R rastreabilidade        % dos registros que trazem o identificador do documento original (link, nº, hash do PDF)
  F integrações            % das últimas 14 coletas em que o robô da base terminou sem falha atribuída a ela

NOTA DA BASE = média ponderada das dimensões avaliadas (P 30 · A 20 · I 20 · T 10 · R 10 · F 10), só se houver ao menos
4 avaliadas; senão "Não avaliado". TETOS (um problema grave não some na média): divergência 40 · falha de coleta 50 ·
revisão manual pendente 70 · sem conferência na fonte 80.
ICP GERAL = média das notas das bases avaliadas, com peso pela importância (3 = gasto principal de governo ou
parlamentar, 2 = recorte relevante, 1 = complementar). Problemas críticos aparecem destacados à parte, qualquer que seja a média.

SAÍDAS: dados/icp.json, dados/icp_resumo.json (selos do painel), dados/monitoramento.json (compatibilidade), dados/monitoramento_historico.json,
        /confiabilidade/ (página do ICP), /confiabilidade/<base>/ (uma por base), /monitoramento/ (redireciona).
"""

import html, json, os, re, sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import gerar_monitoramento as gm  # noqa: E402
import selo_icp as _selo  # noqa: E402  selo por base (exibição aprovada pelo dono em 27/12/2026)
import validar_fontes as vf  # noqa: E402  (hash dos registros para a janela de 30 dias)
import icp_metodologia as met  # noqa: E402  (registro das fontes, datas, classificação base)
from registrar_execucao import JOB_BASES, BOM, RUIM, DESCONHECIDO, bases_da_linha  # noqa: E402

ROOT, DADOS = gm.ROOT, gm.DADOS
AGORA = gm.AGORA
PESOS_DIM = {"P": 30, "A": 20, "I": 20, "T": 10, "R": 10, "F": 10}
NOME_DIM = {"P": "Precisão e validação", "A": "Atualização", "I": "Integridade matemática", "T": "Transparência das fontes",
            "R": "Rastreabilidade", "F": "Funcionamento das integrações"}
EM_IMPLANTACAO = {"diogrande", "assomasul", "doems"}  # 23/12/2026: fora da nota geral até ter conferência na fonte
TETO = {"divergencia": 40, "falha_coleta": 50, "revisao_manual": 70}
TETO_SEM_VERIFICACAO = 80

# base: (órgão/governo, peso de importância, função de rastreabilidade → (com identificador, total) ou None, limitações conhecidas)
def _rast(arq, lista, campo_lista, teste):
    def f():
        d = gm.J(arq)
        regs = [r for p in (d.get(lista) or []) for r in (p.get(campo_lista) or [])] if campo_lista else (d.get(lista) or [])
        return (sum(1 for r in regs if teste(r)), len(regs)) if regs else None
    return f


def _rast_governo():
    """Credores do Estado com documento. As pessoas físicas (CPF mascarado pela fonte) ficam agregadas numa linha desde
    16/12/2026 e contam uma a uma, como antes (cada uma tinha o documento mascarado da fonte)."""
    from anonimizar_servidores import TIPO_PF
    d = gm.J("governo_ms_credores.json")
    regs = d.get("credores") or []
    if not regs:
        return None
    pf = (d.get("pessoasFisicas") or {}).get("credores") or 0
    comuns = [r for r in regs if not (len(r) > 4 and r[4] == TIPO_PF)]
    return (sum(1 for r in comuns if r and r[0]) + pf, len(comuns) + pf)


def _rast_alugueis():
    lst = (gm.J("alugueis.json").get("pncp") or {}).get("lista") or []
    return (sum(1 for c in lst if c.get("link")), len(lst)) if lst else None


EXTRA = {
    "camara": ("Câmara Municipal de Campo Grande", 3, _rast("camara_municipal.json", "vereadores", "despesas", lambda r: bool((r.get("origem") or {}).get("pdf"))),
               ["A origem de cada nota (hash do PDF e página) passa a ser gravada a partir da coleta com o leitor versão 2; até lá a rastreabilidade das notas fica em 0.",
                "Os PDFs são digitalizados: o texto vem da camada de OCR e a lista de notas pode ter falhas ou repetições.",
                "O portal da Câmara só responde aos servidores do GitHub; não há conferência independente do total declarado.",
                "A folha dos gabinetes vem de uma API JSON da própria Câmara (não de PDF)."]),
    "deputados-estaduais": ("Assembleia Legislativa de MS", 3, _rast("deputados_estaduais_ms.json", "vereadores", "despesas", lambda r: bool(r.get("urlPdf"))),
                            ["Só a CEAP (verba de gabinete); salários dos servidores estão em outra base."]),
    "deputados": ("Câmara dos Deputados", 3, _rast("deputados_federais_ms.json", "deputados", "despesas", lambda r: bool(r.get("urlNotaFiscal") or r.get("doc"))),
                  ["Em 2026 o arquivo anual da Câmara não traz as passagens do SIGEPA; elas vêm da API.",
                   "A API devolve o valor líquido com o sinal invertido nas despesas comuns; o site detecta e corrige."]),
    "senadores": ("Senado Federal", 3, _rast("senadores_ms.json", "senadores", "notasCeaps", lambda r: bool(r.get("id") or r.get("documento") or r.get("doc"))), []),
    "prefeitura": ("Prefeitura de Campo Grande", 3, _rast("prefeitura.json", "despesas", None, lambda r: bool(r.get("urlDetalhe"))),
                   ["O SIG-Transparência não publica empenhos novos desde 02/10/2026; os pagos dos empenhos antigos são lidos empenho a empenho.",
                    "O total inclui despesas intraorçamentárias (ex.: contribuição patronal ao IMPCG)."]),
    "contratos-cg": ("Prefeitura de Campo Grande", 2, _rast("prefeitura_contratos.json", "contratos", None, lambda r: bool(r.get("registro"))), []),
    "governo-ms": ("Governo do Estado de MS (Poder Executivo)", 3, _rast_governo,
                   ["Só o Poder Executivo: TJ, Assembleia, MP e TCE têm portais próprios.", "O total inclui despesas intraorçamentárias (ex.: AGEPREV)."]),
    "emendas": ("Governo Federal (CGU)", 3, None, ["Arquivo completo da CGU; a conferência independente é manual (o arquivo tem 47 MB)."]),
    "supersalarios": ("Vários órgãos de MS", 2, _rast("supersalarios.json", "ranking", None, lambda r: bool(r.get("orgao") and r.get("mes"))),
                      ["Diárias ficam fora do bruto (padrão CNJ). Pagamentos eventuais (rescisão) são marcados."]),
    "arrecadacao": ("Tesouro Nacional (Siconfi)", 2, None, ["O contador ao vivo é estimativa; os valores mês a mês são oficiais."]),
    "shows": ("Órgãos de MS (PNCP)", 2, _rast("shows.json", "shows", None, lambda r: bool(r.get("link"))), ["Artista e evento são lidos do texto publicado pelo órgão."]),
    "alugueis": ("Órgãos de MS (PNCP) e Prefeitura de CG", 2, lambda: _rast_alugueis(),
                 ["Ligação política só pelo que TSE e Receita publicam (nome + dígitos do CPF)."]),
    "producao": ("Câmara e Senado", 1, _rast("producao_legislativa.json", "parlamentares", "todos", lambda r: bool(r.get("link"))), []),
    "votacoes": ("Câmara e Senado", 1, None, []),
    "obras": ("Governo do Estado de MS", 2, _rast("obras.json", "obras", None, lambda r: bool(r.get("numero"))), ["% executado e datas são os que o Estado publica."]),
    "publicidade": ("Governo de MS e Prefeitura de CG", 2, None, ["Derivada de outras bases; herda o atraso da Prefeitura."]),
    "entidades": ("Governo de MS, Prefeitura de CG e CGU", 2, None, ["Derivada de outras bases e do cadastro da Receita."]),
    # 13/12/2026 (item 5): denominador = despesas institucionais (empenhos), não diárias (seção 3.0 do ICP)
    "camaras-ms": ("Câmaras municipais do interior", 1,
                   lambda: (lambda ds: (sum(1 for d in ds if d.get("empenho")), len(ds)) if ds else None)(
                       [d for a in gm.CAMARAS_INTERIOR for d in (gm.J(a).get("despesasInstitucionais") or {}).get("despesas") or []]),
                   ["O denominador da base são as despesas institucionais (empenhos da câmara como instituição), não as diárias de vereadores: é o empenho institucional que um contrato do PNCP pode conferir.",
                    "Cada câmara tem portal próprio; quando um portal sai do ar, o robô mantém o último dado daquela câmara.",
                    "Valores negativos são estornos (empenho anulado) publicados pela própria câmara e já descontados do total.",
                    "Dourados (SAPL/Interlegis) não publica dados financeiros no mesmo formato das demais."]),
    # 03/12/2026 (dono): peso 2 = recorte relevante — gasto principal do Executivo municipal, mas só parte das cidades do
    # interior (reavaliar para 3 se cobrir a maioria). O peso mede a relevância do gasto, não o nível de conferência.
    "prefeituras-ms": ("Prefeituras do interior", 2,
                       lambda: (lambda ds: (sum(1 for d in ds if d.get("empenho")), len(ds)) if ds else None)(
                           [d for a in gm.PREFEITURAS_INTERIOR for d in (gm.J(a).get("despesas") or {}).get("lista") or []]),
                       ["Cada prefeitura tem portal próprio; quando um portal não responde, o robô mantém o último dado daquela prefeitura.",
                        "A conferência com o Tesouro (SICONFI) é de totais por tipo de despesa: fica como indicador à parte e não conta como registro conferido.",
                        "Folha publicada só em totais (sem nome de servidor); diárias somadas por cargo."]),
    # 10/12/2026 (dono, opção C): peso 1 = complementar; só totais de fontes nacionais (a conferência é de totais, não de registros)
    "camada-basica": ("TSE, Tesouro Nacional (SICONFI) e PNCP", 1,
                      lambda: (lambda ms: (sum(1 for m in ms if (m.get("siconfi") or {}).get("fonteMsc") and (m.get("tse") or {}).get("eleicao")), len(ms)) if ms else None)(
                          list((gm.J("camada_basica.json").get("municipios") or {}).values())),
                      ["Só totais de fontes nacionais (TSE, SICONFI e PNCP), para todas as câmaras e prefeituras, inclusive as sem portal coletado.",
                       "O SICONFI é o que o próprio município declara ao Tesouro; não é conferido registro a registro.",
                       # 13/12/2026 (correção de erro nosso, só o texto): a consulta ao PNCP responde desde 11/12/2026
                       # (rodízio em scripts/coletar_pncp_entes.py); "não verificado" é só onde falta a leitura
                       "Os contratos do PNCP são os publicados pela prefeitura e pela câmara desde 01/01/2025, consultados em rodízio; onde a câmara não é encontrada no PNCP com o nome confirmado, ou a consulta falha, a página mostra \"não verificado\" com o motivo.",
                       "Não muda as bases camaras-ms e prefeituras-ms, que continuam medindo os portais coletados."]),
    "judiciario": ("TJMS, TRT24, TRE-MS", 2, None, []),
    "presidencia": ("Presidência da República (CGU)", 1, None, []),
    "stf": ("Supremo Tribunal Federal", 1, None, []),
    "eleicoes": ("TSE", 1, None, []),
    # 15/12/2026 (dono): peso 2 = recorte relevante de Campo Grande; teto de teste interno
    # até conferência independente (anexo escaneado lido por OCR, cota por vereador conferida).
    # Simulação: base nota 70 peso 2 leva a geral de 83,45 para 82,92 — sem afrouxar regra.
    "emendas-vereadores-cg": ("Câmara Municipal de Campo Grande / Diogrande", 2,
                              _rast("emendas_vereadores_cg.json", "itens", None, lambda r: bool(r.get("fonte"))),
                              ["Anexo da LOA escaneado, lido por OCR e conferido item a item; a soma por vereador fecha a cota.",
                               "Pago por emenda não verificado: a exportação do MROSC de 15/12/2026 (1.293 termos) não traz modalidade nem número da emenda; 0 dos 320 itens fecham sem inventar vínculo.",
                               "2027 não verificado até o anexo oficial da LOA 2027 ser publicado."]),
    # 15/12/2026 (dono): emendas do interior em levas, maiores primeiro; peso 2,
    # teto de teste interno; cobertura parcial declarada na página.
    "emendas-vereadores-interior": ("Câmaras do interior de MS (LOA, SAPL, LegisSuper, empenhos)", 2,
                              _rast("emendas_vereadores_interior.json", "cidades", "itens", lambda r: bool(r.get("fonte"))),
                              ["Leva 1: Corumbá e Sidrolândia com itens; Dourados e Ponta Porã não verificadas com motivo e LAI pronta; Três Lagoas estreia em 2027.",
                               "Pago só onde termo ou empenho identificado fecha o vínculo; resto não verificado.",
                               "Cobertura parcial: as demais câmaras entram em levas, declaradas na página."]),
    # 17/12/2026 (dono): piloto DIOGRANDE; peso 1 = complementar (mede atos, não gasto);
    # teto de teste interno até conferência independente ato a ato no PDF.
    "diogrande": ("Prefeitura de Campo Grande — Diário Oficial (DIOGRANDE)", 1,
                  _rast("diogrande.json", "atos", None, lambda r: bool(r.get("link"))),
                  ["Atos extraídos do PDF oficial com link para a página exata; PDF não gravado no repo, SHA-256 por edição.",
                   "Nomeação/exoneração agregadas, sem nome de servidor comum e sem CPF.",
                   "Valor que o extrato não rotula fica não verificado; cruzamento com contratos/empenhos da Prefeitura CG."]),
    # 17/12/2026 (dono): ASSOMASUL e DOEMS depois do DIOGRANDE; peso 1, teto teste interno.
    "assomasul": ("Municípios de MS — Diário Oficial da ASSOMASUL", 1,
                  _rast("assomasul.json", "atos", None, lambda r: bool(r.get("link"))),
                  ["CPF descartado na entrada, antes da extração; edital de seletivo fora do recorte.",
                   "Nome de nomeação/exoneração publicado por autorização de 17/12/2026, sem CPF.",
                   "Janela móvel das últimas edições; PDF não gravado, SHA-256 por edição."]),
    "doems": ("Estado de MS — Diário Oficial (DOEMS)", 1,
              _rast("doems.json", "atos", None, lambda r: bool(r.get("link"))),
              ["Governo, ALEMS, TCE-MS e MP nos atos que o diário publica.",
               "CPF descartado na entrada; nome de nomeação/exoneração sem CPF.",
               "PDF não gravado no repo, SHA-256 por edição."]),
    "auditoria": ("Cofre Aberto MS (cruzamentos)", 1, None, ["Sinais de atenção calculados pelo site; não são dados oficiais.",
                                                             "Sem conferência independente registro a registro: os sinais são cruzamentos de várias bases e não há fonte oficial única para reconferir cada sinal — a base mantém o teto de teste interno (plano ICP de 15/12/2026)."]),
}
STATUS = {  # rótulo, cor — metodologia 2.0: verde só com conferência ABRANGENTE na fonte (nível 3 ou 4)
    "verificado_reforcado": ("Conferência abrangente reforçada", "verde"), "verificado": ("Conferido na fonte (abrangente)", "verde"),
    "parcial": ("Conferido em parte na fonte", "amarelo"), "consistente": ("Só testes internos", "cinza"),
    "aguardando_fonte": ("Aguardando atualização da fonte", "amarelo"), "revisao_manual": ("Pendente de revisão manual", "amarelo"),
    "divergencia": ("Divergência identificada", "vermelho"), "falha_coleta": ("Falha na coleta", "vermelho"),
    "pendente": ("Sem evidência", "cinza")}
COR = {"verde": "#1f9d6b", "amarelo": "#c98500", "vermelho": "#d9363e", "cinza": "#7b8494"}
# estado de cada base em cada coleta (calculado por registrar_execucao.py a partir do log real do robô)
ROTULO_EXEC = {"sem_avisos": "coleta concluída sem avisos", "com_avisos": "coleta concluída com avisos", "com_erros": "coleta concluída com erros",
               "parcial": "coleta parcialmente concluída (dado anterior mantido em parte)", "falha_execucao": "falha na execução do robô",
               "leitura_indisponivel": "falha na leitura dos logs (monitoramento indisponível)", "fonte_indisponivel": "fonte indisponível",
               "sem_publicacao_nova": "coleta funcionou; fonte sem publicação nova"}


def jsonl(nome):
    out = []
    try:
        for l in open(DADOS / nome, encoding="utf-8"):
            l = l.strip()
            if l:
                try:
                    out.append(json.loads(l))
                except ValueError:
                    pass
    except FileNotFoundError:
        pass
    return out


def estado_exec(h, fid):
    """Estado da base numa coleta registrada. Registros antigos (sem estado por base, de antes da leitura correta dos
    logs) valem como desconhecidos — não contam a favor nem contra."""
    return (h.get("bases") or {}).get(fid) if isinstance(h.get("bases"), dict) else None


def dimensao_F(exec_hist, fid):
    """% das últimas 14 coletas registradas em que a base terminou sem falha; coletas sem log legível não entram;
    nenhuma coleta com log legível = None (não avaliado — falta de informação não vira nota)."""
    estados = [e for e in (estado_exec(h, fid) for h in exec_hist) if e is not None][-14:]
    conhecidos = [e for e in estados if e not in DESCONHECIDO]
    return round(100 * sum(e in BOM for e in conhecidos) / len(conhecidos), 1) if conhecidos else None


ANOTACOES = {}


def execucoes_invalidas():
    """Execuções cujas conferências não valem (dados/icp_anotacoes.json → "execucoesInvalidas"): conferência feita sobre
    dados que não foram publicados (publicação bloqueada) ou execução que não coletou nada. As linhas continuam no histórico
    permanente (não é reescrito), com o motivo público, mas não entram no status, na nota nem na cobertura."""
    try:
        return {str(x["runId"]): x.get("motivo") for x in
                (json.load(open(ROOT / "dados" / "icp_anotacoes.json", encoding="utf-8")).get("execucoesInvalidas") or [])}
    except Exception:
        return {}


def anotar(h):
    """Anotação pública ligada a uma conferência do histórico (dados/icp_anotacoes.json): o registro não é alterado."""
    if not ANOTACOES:
        try:
            for a in json.load(open(ROOT / "dados" / "icp_anotacoes.json", encoding="utf-8")).get("anotacoes") or []:
                ANOTACOES[(a["base"], a["em"])] = a["nota"]
        except Exception:
            ANOTACOES[None] = None
    n = ANOTACOES.get((h.get("base"), h.get("em")))
    return {**h, "anotacao": n} if n else h


def linhas_da_base(execucao, fid):
    """Linhas do log da última coleta que dizem respeito à base (falhas, fonte fora do ar, erros e avisos)."""
    out = []
    for job, j in (execucao.get("jobs") or {}).items():
        if fid not in (j.get("bases") or []):
            continue
        for chave in ("falhas", "fonteFora", "erros", "avisos"):
            for l in j.get(chave) or []:
                if fid in bases_da_linha(l, j.get("bases") or [], j.get("origemLinhas")) and l not in out:
                    out.append(l)
        if j.get("erroLeitura"):
            out.append(f"não foi possível ler o log do robô {job}: {j['erroLeitura']}")
    return out


def correcoes():
    """Histórico público de correções (tabela de metodologia.html), atribuído à base pelo título."""
    try:
        t = open(ROOT / "metodologia.html", encoding="utf-8").read()
    except FileNotFoundError:
        return []
    mapa = [("deputados", r"Deputados federais|CEAP da Câmara"), ("deputados-estaduais", r"Deputados estaduais"), ("senadores", r"Senador"),
            ("camara", r"Câmara de CG|vereadores|Câmara Municipal"), ("prefeitura", r"Prefeitura"), ("governo-ms", r"Governo MS|Governo de MS|Estado"),
            ("emendas", r"[Ee]mendas"), ("supersalarios", r"Supersal"), ("judiciario", r"Judiciário|TRE|TJMS"), ("alugueis", r"Alugu"),
            ("entidades", r"[Ee]ntidades|ONG"), ("shows", r"Shows"), ("publicidade", r"Publicidade"), ("obras", r"Obras")]
    out = []
    for data, corpo in re.findall(r'<tr><td style="white-space:nowrap">(\d{2}/\d{2}/\d{4})</td><td>(.*?)</td></tr>', t, re.S):
        titulo = re.search(r"<b>(.*?)</b>", corpo)
        tit = re.sub("<[^>]+>", "", titulo.group(1)) if titulo else ""
        texto = html.unescape(re.sub("<[^>]+>", "", corpo)).strip()
        bases = sorted({b for b, rx in mapa if re.search(rx, tit)}) or ["geral"]
        out.append({"data": f"{data[6:]}-{data[3:5]}-{data[:2]}", "titulo": tit.strip(" :"), "texto": texto, "bases": bases})
    return out


def nota_dimensoes(fid, f, ver, testes, rev, exec_hist, falhas_agora):
    reg, extra = gm.FONTES[fid], EXTRA.get(fid, ("—", 1, None, []))
    dims = {}
    # P — precisão/validação (última conferência na fonte, automática ou manual registrada no histórico)
    v = ver.get(fid)
    if v:
        idade = (AGORA - datetime.fromisoformat(v["em"][:19])).days
        r = v["resultado"]
        base = 100 if r == "confere" else 90 if r == "mudou_na_fonte" else (min(40, 100 * (1 - len(v.get("divergentes") or []) / max(1, v.get("conferidos") or 1))) if r == "diverge" else None)
        if base is not None and idade <= 30:
            dims["P"] = round(base * (1 if idade <= 8 else 0.8), 1)
    # A — atualização
    if f["classe"] == "falha_coleta":
        dims["A"] = 0
    elif f["diasDesdeDado"] is not None:
        d, at = f["diasDesdeDado"], f["atrasoNormalDias"]
        dims["A"] = 100 if d <= at else round(max(20, 100 - 80 * (d - at) / max(1, at)), 1)
    elif f["ultimaColeta"]:
        dims["A"] = 100
    # I — integridade matemática (testes da base, sem as linhas de classificação de fonte)
    itens = [x for x in testes if x["base"] == fid and not x["texto"].startswith("fonte ")
             and "Aguardando atualização" not in x["texto"] and "Pendente de revisão" not in x["texto"]]
    ok, av, er = (sum(1 for x in itens if x["nivel"] == n) for n in ("ok", "aviso", "erro"))
    if ok + er:
        dims["I"] = round(max(0, 100 * ok / (ok + er) - min(20, 2 * av)), 1)
    # T — transparência
    crit = [bool(f.get("fonteOficial")), bool(f.get("url")), bool(reg[4]), bool(reg[3]), bool(reg[1])]
    dims["T"] = 20 * sum(crit)
    # R — rastreabilidade
    fr = extra[2]
    try:
        r_ = fr() if fr else None
    except Exception:
        r_ = None
    if r_ and r_[1]:
        dims["R"] = round(100 * r_[0] / r_[1], 1)
    # F — integrações: % das últimas 14 coletas (com log lido) em que o robô da base terminou sem falha atribuída a ela.
    # Coleta sem log legível não conta a favor; sem nenhuma coleta com log legível, F = não avaliado.
    f_ = dimensao_F(exec_hist, fid)
    if f_ is not None:
        dims["F"] = f_
    # metodologia 2.0: P pela cobertura da conferência; I pela aprovação × profundidade dos testes
    hist_b = [h for h in hist_ver_global if h.get("base") == fid]
    if v and v.get("em") and not any(h.get("em") == v.get("em") for h in hist_b):
        hist_b.append(v)
    cob = met.cobertura(hist_b, AGORA, f.get("registros"), vf.hashes_atuais(fid))
    dims2 = dict(dims)
    dims2["P"] = met.dim_P(cob)
    dims2["I"], cats = met.dim_I(itens)
    return dims, {"ok": ok, "avisos": av, "erros": er, "itens": itens}, dims2, cob, cats, hist_b


hist_ver_global = []


def fmt_n(x):
    return f"{x:,}".replace(",", ".") if isinstance(x, int) else str(x)


def mesma_fonte(indep, status):
    """16/12/2026 (decisão do dono de 16/12/2026): base cuja conferência é reconsulta na mesma fonte da coleta mostra isso
    no próprio selo, ao lado do status (vale para qualquer status de conferência na fonte)."""
    return bool(indep) and "mesma" in str(indep) and status in ("verificado_reforcado", "verificado", "parcial", "divergencia")


def avisos_metodologicos(nivel, cob, classe, estado, f, dims, cats):
    """Explicações em linguagem simples do que a nota significa (nunca transformam ausência de evidência em erro ou acerto)."""
    a = []
    if classe == "falha_coleta" or estado == "fonte_indisponivel":
        a.append("A fonte oficial está indisponível ou a coleta falhou. A última versão válida dos dados foi preservada.")
    if classe == "aguardando_fonte":
        a.append("A coleta funciona, mas a fonte oficial não publicou dado novo. A coleta está desatualizada por causa da fonte.")
    if estado == "leitura_indisponivel":
        a.append("Não foi possível ler o registro do robô nesta coleta; o funcionamento da integração não foi confirmado.")
    if nivel <= 1:
        a.append("Os testes internos passaram, mas os dados ainda não foram conferidos na fonte oficial." if nivel == 1
                 else "Ainda não há testes nem conferência na fonte para esta base.")
    elif nivel == 2 and cob:
        if cob["granularidade"] == "registro":
            a.append(f"A conferência foi feita por amostragem: {fmt_n(cob['unidadesConferidas'])} de {fmt_n(cob['unidadesBase'])} registros "
                     f"({str(round(cob['percentual'], 2)).replace('.', ',')}%). Nem todos os registros foram examinados." if cob.get("percentual") is not None
                     else "A conferência foi feita por amostragem. Nem todos os registros foram examinados.")
        else:
            a.append(f"Só uma parte da base foi conferida: {fmt_n(cob['unidadesConferidas'])} de {fmt_n(cob['unidadesBase'] or '?')} {cob.get('unidade') or 'unidades'}."
                     + (f" Seleção: {cob['selecao']}." if cob.get("selecao") else ""))
    elif nivel >= 3 and cob and cob["granularidade"] == "unidade":
        a.append(f"Foram conferidos na fonte os totais de todas as unidades ({cob.get('unidade')}). Os registros individuais entram nesses totais, "
                 "mas não foram comparados um a um; erros que se compensam dentro de uma mesma unidade não seriam detectados.")
    if cob and not cob["calculavel"]:
        a.append("A quantidade total de registros não permite calcular a cobertura desta conferência.")
    if dims.get("I") is not None and len(cats) < met.N_CATEGORIAS:
        a.append(f"Os testes internos cobrem {len(cats)} de {met.N_CATEGORIAS} tipos de conferência ({', '.join(sorted(cats)) or 'nenhum'}).")
    if dims.get("F") is not None and dims["F"] < 50:
        a.append("Mais da metade das coletas recentes desta base falhou; a nota fica limitada a 50.")
    a.append(f"A nota considera apenas as evidências disponíveis até {AGORA:%d/%m/%Y}.")
    return a


def nota_base(dims, classe):
    """Nota da METODOLOGIA 1.0 (até 18/11/2026), mantida para comparação: média ponderada das dimensões avaliadas
    (mín. 4) com os tetos; None = não avaliado."""
    av = {k: v for k, v in dims.items() if v is not None}
    if len(av) < 4:
        return None
    nota = sum(v * PESOS_DIM[k] for k, v in av.items()) / sum(PESOS_DIM[k] for k in av)
    if classe in TETO:
        nota = min(nota, TETO[classe])
    if "P" not in av:
        nota = min(nota, TETO_SEM_VERIFICACAO)
    return round(nota)


def main():
    gm_main_out = gm_classificar()
    mon = gm_main_out
    ver_auto = (gm.J("validacao_fontes.json").get("fontes") or {})
    invalidas = execucoes_invalidas()
    hist_ver = [vf.sem_cpf_emendas(h) if h.get("base") == "emendas" else h
                for h in jsonl("icp_verificacoes.jsonl") if str(h.get("coletaRunId")) not in invalidas]
    # 28/12/2026 (aprovado pelo dono em 28/12/2026): Emendas — pagamento ausente na API = "aguardando a fonte" por 30 dias
    # (teto 60 após o mês), aplicado na leitura; o histórico gravado não muda (.jsonl só recebe acréscimo)
    _hist_em = [h for h in hist_ver if h.get("base") == "emendas"]
    hist_ver = [vf.aplicar_aguardando_emendas(h, historico=_hist_em) if h.get("base") == "emendas" else h for h in hist_ver]
    if ver_auto.get("emendas"):
        ver_auto["emendas"] = vf.aplicar_aguardando_emendas(ver_auto["emendas"], historico=_hist_em)
    hist_ver_global[:] = hist_ver
    ver = {}
    for h in hist_ver:  # a conferência mais recente de cada base (automática ou manual)
        if h.get("resultado") in ("confere", "mudou_na_fonte", "diverge") and (h["base"] not in ver or h["em"] > ver[h["base"]]["em"]):
            ver[h["base"]] = h
    for b, v in ver_auto.items():
        if str(v.get("coletaRunId")) in invalidas:
            continue
        if v.get("resultado") in ("confere", "mudou_na_fonte", "diverge") and (b not in ver or v["em"] > ver[b]["em"]):
            ver[b] = {**v, "base": b}
    testes = []
    for t in ("icp_testes_integridade.json", "icp_testes_variacoes.json"):
        testes += (gm.J(t) or {}).get("itens") or []
    rev = gm.J("camara_cg_revisao.json")
    exec_atual = gm.J("icp_execucoes.json") or {}
    exec_hist = [h for h in jsonl("icp_execucoes_historico.jsonl") if str(h.get("runId")) not in invalidas]
    # uma coleta pode ter sido registrada mais de uma vez (ex.: releitura correta dos logs): vale o registro mais recente
    ultimo = {h.get("runId"): i for i, h in enumerate(exec_hist)}
    exec_hist = [h for i, h in enumerate(exec_hist) if ultimo.get(h.get("runId")) == i]
    falhas_agora = {fid: linhas_da_base(exec_atual, fid) for fid in mon["fontes"]}
    cors = correcoes()
    bases = {}
    for fid, f in mon["fontes"].items():
        extra = EXTRA.get(fid, ("—", 1, None, []))
        classe = f["classe"]
        # falha técnica: as duas últimas coletas com log legível falharam para a base → falha de coleta mesmo com arquivo recente
        ult = [e for e in (estado_exec(h, fid) for h in exec_hist) if e is not None and e not in DESCONHECIDO][-2:]
        if classe != "falha_coleta" and len(ult) == 2 and all(e in RUIM for e in ult):
            classe, f["motivo"] = "falha_coleta", (f"as duas últimas coletas falharam ({ROTULO_EXEC[ult[-1]]}"
                                                   + (f": {falhas_agora[fid][0]}" if falhas_agora.get(fid) else "") + ") — o dado anterior foi mantido")
        estado_atual = estado_exec(exec_atual, fid)
        queda = [x["texto"] for x in testes if x["nivel"] == "erro" and x["texto"].startswith(f"{fid}: registros caíram")]
        if queda and classe != "falha_coleta":  # a fonte "respondeu" mas veio pela metade: é falha técnica, não dado novo
            classe, f["motivo"] = "falha_coleta", queda[0] + " — provável coleta incompleta"
        dims1, tst, dims, cob, cats, hist_b = nota_dimensoes(fid, {**f, "classe": classe}, ver, testes, rev, exec_hist, falhas_agora)
        nota_v1 = nota_base(dims1, classe)
        nivel = met.nivel(cob, dims["I"] is not None and tst["erros"] == 0, hist_b, AGORA)
        # status 2.0: problema conhecido primeiro; senão, o nível de evidência decide a cor (verde só com conferência abrangente)
        if classe in ("falha_coleta", "divergencia", "aguardando_fonte", "revisao_manual"):
            status = classe
        else:
            status = {4: "verificado_reforcado", 3: "verificado", 2: "parcial", 1: "consistente", 0: "pendente"}[nivel]
        nota = met.nota(dims, classe, cob, nivel)
        cobc = cobertura_camaras() if fid == "camaras-ms" else None
        if cobc and nota is not None:  # regra de 02/12/2026: nota × (câmaras no ar ÷ câmaras acompanhadas), com a conta à vista
            cobc["notaSemCobertura"] = nota
            nota = round(nota * cobc["noAr"] / cobc["total"])
            cobc["conta"] = f"{cobc['notaSemCobertura']} × {cobc['noAr']}/{cobc['total']} = {nota}"
        pend = []
        if f["classe"] in ("aguardando_fonte", "revisao_manual", "divergencia", "falha_coleta") or classe != f["classe"]:
            pend.append(f["motivo"])
        if estado_atual in RUIM:
            pend.append(f"última coleta: {ROTULO_EXEC[estado_atual]}" + (f" — {falhas_agora[fid][0]}" if falhas_agora.get(fid) else ""))
        elif estado_atual == "leitura_indisponivel":
            pend.append("monitoramento indisponível: não foi possível ler o log do robô nesta coleta — a coleta não é contada como bem-sucedida")
        elif estado_atual is None:
            pend.append("execução do robô não registrada para esta base")
        pend += [f"teste: {x['texto']}" for x in tst["itens"] if x["nivel"] == "erro"][:5]
        if dims["P"] is None:
            pend.append("sem conferência independente na fonte oficial nos últimos 30 dias")
        # tentativa de conferência que não terminou (prazo esgotado): mostrada ao lado da última conferência válida
        va, uv_ = ver_auto.get(fid) or {}, ver.get(fid) or {}
        tentativa = None
        if va.get("ultimaTentativaResultado") and va.get("ultimaTentativa", "") > uv_.get("em", ""):
            tentativa = {"em": va["ultimaTentativa"], "rotulo": "tempo esgotado" if "tempo esgotado" in va["ultimaTentativaResultado"] else va["ultimaTentativaResultado"]}
            if str(va.get("ultimaTentativaMotivo") or "").startswith("leitura incompleta"):  # 09/12/2026: o motivo fica visível
                tentativa["rotulo"] = "não verificado — " + va["ultimaTentativaMotivo"]
            pend.append(f"conferência de {tentativa['em'][8:10]}/{tentativa['em'][5:7]}: {tentativa['rotulo']} — vale a última conferência válida"
                        + (f", de {uv_['em'][8:10]}/{uv_['em'][5:7]}/{uv_['em'][:4]}" if uv_.get("em") else " (nenhuma)"))
        vencida = bool(uv_.get("em")) and (AGORA - datetime.fromisoformat(uv_["em"][:19])).days > 30
        indep = (ver_auto.get(fid) or {}).get("independencia")
        for pr in (ver_auto.get(fid) or {}).get("problemasNaFonte") or []:
            if pr.get("texto"):  # 27/12/2026: Emendas (CGU download × API com protocolo) e outras com texto pronto
                pend.append("problema na fonte: " + pr["texto"])
                continue
            vb = f"{pr.get('valor') or 0:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            pend.append(f"problema na fonte: {pr.get('deputado')}, nota {pr.get('doc')} (R$ {vb}) repetida pela própria fonte com os códigos "
                        f"{', '.join(pr.get('codigos') or [])} — somada uma vez no site, não conta como conferida")
        _pub = (json.load(open(DADOS / "icp_publicacao.json", encoding="utf-8")) if (DADOS / "icp_publicacao.json").exists() else {}) or {}
        if fid in (_pub.get("basesMantidas") or {}):  # a coleta de hoje não passou no teste: ficou a versão anterior
            pend.append("publicação: " + _pub["basesMantidas"][fid].get("texto", "dados da coleta anterior mantidos"))
        if fid == "contratos-cg" and (DADOS / "prefeitura_aditivos.json").exists():  # aditivos que não couberam no prazo da coleta
            _ad = json.load(open(DADOS / "prefeitura_aditivos.json", encoding="utf-8"))
            if _ad.get("pendentes"):
                pend.append(f"aditivos: {_ad['pendentes']} contrato(s) não atualizado(s) nesta coleta — {_ad.get('motivoPendentes') or 'pendentes'}")
        for ag in (ver_auto.get(fid) or {}).get("aguardandoFonte") or []:
            pend.append(f"aguardando a fonte — {ag.get('item')}: {ag.get('texto')}")
        mr = (ver_auto.get(fid) or {}).get("motivosRegistros") or {}
        if mr:  # divergências e não obtidos registro a registro, com o motivo
            from collections import Counter as _C
            for m_, n_ in _C(mr.values()).most_common(6):
                pend.append(f"{n_} registro(s): {m_} (ex.: {next(k for k, v in mr.items() if v == m_)})")
        for li in (ver_auto.get(fid) or {}).get("leiturasIncompletas") or []:  # regra de 03/12/2026 (deputados)
            pend.append(f"não verificado nesta conferência — {li.get('deputado')}: leitura incompleta da fonte ({li.get('motivo')})")
        for fi in (ver_auto.get(fid) or {}).get("fonteInacessivel") or []:
            pend.append(f"fonte inacessível a partir do robô: {fi} — essa parte não foi conferida")
        lac = (ver_auto.get(fid) or {}).get("lacunas") or []
        if lac:
            pend.append(f"{len(lac)} registro(s) sem o dado no site para comparar com a fonte (lacuna da coleta) — não contam como conferidos")
        avisos = avisos_metodologicos(nivel, cob, classe, estado_atual, f, dims, cats)
        if fid == "deputados":
            avisos.append(leituras_incompletas_14d(hist_ver, fid))
        if fid == "camaras-ms" and (sic := siconfi_camaras()):
            avisos.append(sic)
        if fid == "prefeituras-ms" and (sic := siconfi_prefeituras()):
            avisos.append(sic)
        if fid in ("camaras-ms", "prefeituras-ms") and (pn_ := pncp_indicador("camara" if fid == "camaras-ms" else "prefeitura")):
            avisos.append(pn_)
        if cobc:
            avisos.insert(0, f"{cobc['noAr']} de {cobc['total']} câmaras no ar. A nota da base é proporcional a isso: {cobc['conta']}."
                             + (f" Fora do ar ou sem resposta: {', '.join(cobc['fora'])}." if cobc["fora"] else ""))
        if indep:  # a reconsulta usa a mesma fonte da coleta: confirma a leitura, não é fonte independente
            avisos.insert(0, f"Reconsulta na {indep}.")
        it_ = (ver_auto.get(fid) or {}).get("indicadorTotais")
        if it_ and it_.get("comparados"):  # 16/12/2026: totais por unidade são indicador à parte, não conferência
            avisos.insert(0, f"Indicador à parte (não conta como conferido): totais por {it_['unidade']} da folha de {it_['mes']} — "
                             f"{it_['iguais']} de {it_['comparados']} iguais à fonte"
                             + (f", {it_['diferentes']} diferentes (ex.: {', '.join(it_['exemplos'][:3])})" if it_.get("diferentes") else "") + ".")
        ip_ = (ver_auto.get(fid) or {}).get("indicadorPncp")
        if ip_ and ip_.get("texto"):  # 16/12/2026: PNCP × SIG da Prefeitura CG, fonte independente, indicador à parte
            avisos.insert(0, "Fonte independente, indicador à parte (não conta como conferido e não muda a nota): " + ip_["texto"]
                          + (". As diferenças aparecem como sinal de atenção na página da Prefeitura de Campo Grande." if ip_.get("sinaisAtencao") else "."))
        fi = (ver_auto.get(fid) or {}).get("fonteIndependente")
        if fi and fi.get("linhas"):  # selo separado: fonte independente, só agregado (não conta registro conferido)
            txt = "; ".join(f"{l['grupo']} {l['diferencaPct']:+.1f}%".replace(".", ",") for l in fi["linhas"])
            avisos.insert(0, f"{'Conferido' if fi['resultado'] == 'confere' else 'Diferença acima da tolerância'} em fonte independente (agregado): "
                             f"{fi['fonte']}, {fi['periodo']}, média mensal × folha de {fi['mesFolha']} — {txt} (tolerância {fi['tolerancia']}%). "
                             "Não conta como registro conferido.")
        bases[fid] = {**f, "id": fid, "orgao": extra[0], "importancia": extra[1], "limitacoes": extra[3], "classe": classe,
                      "status": status, "statusRotulo": STATUS[status][0] + (" · na mesma fonte da coleta" if mesma_fonte(indep, status) else ""),
                      "statusCor": STATUS[status][1], "mesmaFonte": mesma_fonte(indep, status),
                      "dimensoes": {k: dims.get(k) for k in PESOS_DIM}, "nota": nota, "testes": {k: tst[k] for k in ("ok", "avisos", "erros")},
                      "testesItens": [{"nivel": x["nivel"], "texto": x["texto"]} for x in tst["itens"]][:200],
                      "ultimaVerificacao": ({k: ver[fid].get(k) for k in ("em", "resultado", "metodo", "fonteUrl", "conferidos", "comparados", "divergentes", "nota", "tipo")} if fid in ver else None),
                      "tentativaConferencia": tentativa, "conferenciaVencida": vencida,
                      "historicoVerificacoes": [anotar(h) for h in hist_ver if h.get("base") == fid][-50:],
                      "divergencias": [anotar(h) for h in hist_ver if h.get("base") == fid and h.get("resultado") == "diverge"],
                      "correcoes": [c for c in cors if fid in c["bases"]], "falhasUltimaColeta": falhas_agora.get(fid, [])[:10],
                      "ultimaExecucao": {"estado": estado_atual, "rotulo": ROTULO_EXEC.get(estado_atual, "não registrada"), "runId": exec_atual.get("runId"),
                                         "inicio": exec_atual.get("inicio"), "fim": exec_atual.get("fim")},
                      "historicoExecucoes": [{"runId": h.get("runId"), "inicio": h.get("inicio"), "estado": estado_exec(h, fid)} for h in exec_hist[-14:]],
                      "pendencias": pend, "nivel": nivel, "nivelNome": met.NOME_NIVEL[nivel], "cobertura": cob,
                      "categoriasTeste": sorted(cats), "avisosMetodologicos": avisos, "notaV1": nota_v1,
                      "dimensoesV1": {k: dims1.get(k) for k in PESOS_DIM},
                      **({"coberturaCamaras": cobc} if cobc else {})}
    # 23/12/2026 (aprovado pelo dono em 23/12/2026): base nova só entra no índice depois de conferida na fonte. As listadas
    # em EM_IMPLANTACAO ficam fora da nota geral e das dimensões gerais enquanto não houver conferência (dimensão P vazia),
    # aparecem como "Em implantação" e entram sozinhas quando a conferência na fonte existir.
    for b in bases.values():
        if b["id"] in EM_IMPLANTACAO and b["dimensoes"].get("P") is None:
            b["emImplantacao"] = True
            b["notaCalculada"] = b["nota"]
            b["nota"] = None
            b["notaV1"] = None
            b["statusRotulo"] = "Em implantação — fora do índice até ter conferência na fonte"
            b["statusCor"] = "cinza"
            b["motivo"] = "base nova sem conferência na fonte oficial: fica fora da nota geral até ser conferida (regra de 23/12/2026)"
    aval = [b for b in bases.values() if b["nota"] is not None]
    peso = sum(b["importancia"] for b in aval)
    geral = round(sum(b["nota"] * b["importancia"] for b in aval) / peso) if peso else None
    dim_geral = {}
    for k in PESOS_DIM:
        xs = [(b["dimensoes"][k], b["importancia"]) for b in bases.values() if b["dimensoes"][k] is not None and not b.get("emImplantacao")]
        dim_geral[k] = round(sum(v * w for v, w in xs) / sum(w for _, w in xs)) if xs else None
    criticos = []  # o que a média geral não pode esconder
    for b in bases.values():
        if b.get("emImplantacao"):
            continue  # fora do índice: não entra nos críticos da média
        # dimensão crítica: dado parado (A), integração falhando (F), sem rastro (R) ou conferência que contradiz/quase nada afirma (P).
        # Testes rasos (I baixa) aparecem nos avisos da base, mas não entram aqui — não são, sozinhos, um problema do dado.
        fracas = [NOME_DIM[k].lower() + f" {v:g}" for k, v in b["dimensoes"].items() if k != "I" and v is not None and v <= 40]
        if b["status"] in ("divergencia", "falha_coleta"):
            b["alerta"] = b["motivo"]
        elif b["importancia"] >= 2 and (fracas or (b["nota"] is not None and b["nota"] < 50)):
            b["alerta"] = "nota baixa em " + ", ".join(fracas) if fracas else f"nota {b['nota']}"
        elif b["importancia"] == 3 and b["status"] == "revisao_manual":
            b["alerta"] = b["motivo"]
        if b.get("alerta"):
            criticos.append(b)
    conhecidas = [b for b in bases.values() if b["cobertura"] and b["cobertura"]["calculavel"]]
    reg_base = sum(b["cobertura"]["registrosBase"] or 0 for b in conhecidas)
    reg_conf = sum(b["cobertura"]["registrosAbrangidos"] or 0 for b in conhecidas)
    reg_tot = sum(b["cobertura"].get("registrosPorTotais") or 0 for b in conhecidas)
    todos_reg = sum(b["registros"] or 0 for b in bases.values() if isinstance(b.get("registros"), (int, float)))
    ind = {"total": len(bases), "verificadas": sum(1 for b in bases.values() if b["nivel"] >= 3),
           "conferenciaAbrangente": sum(1 for b in bases.values() if b["nivel"] >= 3),
           "conferenciaReforcada": sum(1 for b in bases.values() if b["nivel"] == 4),
           "conferenciaParcial": sum(1 for b in bases.values() if b["nivel"] == 2),
           "semVerificacaoOficial": sum(1 for b in bases.values() if b["nivel"] <= 1),
           "semEvidencia": sum(1 for b in bases.values() if b["nivel"] == 0),
           "consistenciaAprovada": sum(1 for b in bases.values() if b["testes"]["ok"] and not b["testes"]["erros"]),
           "aguardando": sum(1 for b in bases.values() if b["status"] == "aguardando_fonte"),
           "divergencias": sum(1 for b in bases.values() if b["status"] == "divergencia"),
           "falhas": sum(1 for b in bases.values() if b["status"] == "falha_coleta"),
           "revisaoManual": sum(1 for b in bases.values() if b["status"] == "revisao_manual"),
           "pendentesVerificacao": sum(1 for b in bases.values() if b["dimensoes"]["P"] is None),
           "naoAvaliadas": sum(1 for b in bases.values() if b["nota"] is None),
           "criticos": len(criticos), "porNivel": {str(n): sum(1 for b in bases.values() if b["nivel"] == n) for n in range(5)},
           # cobertura dos registros: só onde a base informa o total (denominador conhecido); senão, "não calculada"
           "coberturaRegistros": {"conferidos": reg_conf, "base": reg_base, "percentual": round(100 * reg_conf / reg_base, 2) if reg_base else None,
                                  "basesComDenominador": len(conhecidas), "registrosTodasAsBases": todos_reg,
                                  "percentualDoTotal": round(100 * reg_conf / todos_reg, 2) if todos_reg else None,
                                  # registros dentro de unidades (órgão, parlamentar) cujo TOTAL bateu com a fonte, sem comparação um a um
                                  "porTotais": reg_tot, "percentualPorTotais": round(100 * reg_tot / todos_reg, 2) if todos_reg else None}}
    aval1 = [b for b in bases.values() if b["notaV1"] is not None]
    geral_v1 = round(sum(b["notaV1"] * b["importancia"] for b in aval1) / sum(b["importancia"] for b in aval1)) if aval1 else None
    icp = {"nome": "ICP — Índice de Confiabilidade Pública", "geradoEm": AGORA.strftime("%Y-%m-%dT%H:%M:%S"), "ultimaTentativa": mon["ultimaTentativa"],
           "nota": geral, "dimensoes": dim_geral, "nomeDimensoes": NOME_DIM, "pesosDimensoes": PESOS_DIM, "tetos": met.TETO,
           "metodologia": {"versao": met.VERSAO, "desde": met.DESDE, "documentacao": "ICP_DOCUMENTACAO.md",
                           "niveis": met.NOME_NIVEL, "confianca": met.CONFIANCA, "categoriasTeste": list(met.CATEGORIAS_TESTE),
                           "anterior": {"versao": "1.0", "nota": geral_v1, "formula": "média das dimensões avaliadas (mín. 4); tetos: divergência 40, falha 50, revisão 70, sem conferência 80; bases com menos de 4 dimensões fora da média"}},
           "aviso": f"A nota considera apenas as evidências disponíveis até {AGORA:%d/%m/%Y}.",
           "serieHistorica": serie_historica(geral, AGORA.strftime("%Y-%m-%dT%H:%M:%S"), len(bases)),
           "indicadores": ind, "criticos": [{"id": b["id"], "nome": b["nome"], "status": b["statusRotulo"], "motivo": b["alerta"], "nota": b["nota"]} for b in criticos],
           "status": {k: {"rotulo": v[0], "cor": v[1]} for k, v in STATUS.items()}, "bases": bases,
           "verificacoesRecentes": sorted(hist_ver, key=lambda h: h["em"])[-25:][::-1],
           "execucao": {"runId": exec_atual.get("runId"), "inicio": exec_atual.get("inicio"), "fim": exec_atual.get("fim"),
                        "leitura": exec_atual.get("leitura") or "nao_registrada", "erroLeitura": exec_atual.get("erroLeitura"),
                        "rotulos": ROTULO_EXEC, "testes": exec_atual.get("testes"), "publicacao": exec_atual.get("publicacao"),
                        "arquivosAtualizados": len(exec_atual.get("arquivosAtualizados") or []) if exec_atual.get("arquivosAtualizados") is not None else None,
                        "jobs": [{"nome": k, "estado": v.get("estado"), "rotulo": ROTULO_EXEC.get(v.get("estado"), v.get("estado")), "motivo": v.get("motivo"),
                                  "conclusao": v.get("conclusao"), "inicio": v.get("inicio"), "fim": v.get("fim"), "leitura": v.get("leitura"),
                                  "nAvisos": v.get("nAvisos"), "nErros": v.get("nErros"), "nFalhas": v.get("nFalhas"), "bases": v.get("bases"),
                                  "etapasFalharam": (v.get("etapas") or {}).get("falharam") or []}
                                 for k, v in sorted((exec_atual.get("jobs") or {}).items())],
                        "historico": len(exec_hist)}}
    (DADOS / "icp.json").write_text(json.dumps(icp, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    # 04/12/2026: resumo leve para o painel (selo de cada aba). O icp.json completo (~6 MB) só carrega na aba Confiabilidade.
    resumo = {"geradoEm": icp.get("geradoEm"), "nota": icp.get("nota"), "bases": {
        k: {"statusCor": b.get("statusCor"), "statusRotulo": b.get("statusRotulo"), "nota": b.get("nota"), "nivel": b.get("nivel"),
            "motivo": b.get("motivo"), "avisosMetodologicos": (b.get("avisosMetodologicos") or [])[:1],
            "cobertura": {kk: (b.get("cobertura") or {}).get(kk) for kk in ("calculavel", "percentual")},
            # 27/12/2026 (exibição aprovada pelo dono): o painel mostra o selo, não a nota (nota só em Sobre → Confiabilidade)
            "selo": dict(zip(("tipo", "motivo", "data"), _selo.estado(b))) | {"rotulo": _selo.ROTULO[_selo.estado(b)[0]]}}
        for k, b in (icp.get("bases") or {}).items()}}
    (DADOS / "icp_resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if (os.environ.get("GITHUB_RUN_ID") or "--registrar-historico" in sys.argv) and not os.environ.get("ICP_SEM_HISTORICO"):
      # só as gerações do robô entram no histórico; o recálculo depois da conferência de Supersalários (mesma execução) não
      with open(DADOS / "icp_notas_historico.jsonl", "a", encoding="utf-8") as h:  # histórico PERMANENTE das notas (só acrescenta)
        h.write(json.dumps({"em": icp["geradoEm"], "metodologia": met.VERSAO, "nota": geral, "notaMetodologia1": geral_v1,
                            "runId": exec_atual.get("runId"), "indicadores": {k: ind[k] for k in ("conferenciaAbrangente", "conferenciaParcial", "semVerificacaoOficial", "criticos")},
                            "bases": {k: {"nota": b["nota"], "notaV1": b["notaV1"], "nivel": b["nivel"], "status": b["status"],
                                          "cobertura": (b["cobertura"] or {}).get("percentual")} for k, b in bases.items()}},
                           ensure_ascii=False) + "\n")
    paginas(icp)
    print(f"✅ ICP — nota geral {geral if geral is not None else 'não avaliada'} · " + ", ".join(f"{k} {v}" for k, v in ind.items())
          + (f" · CRÍTICOS: {', '.join(b['nome'] for b in criticos)}" if criticos else ""))


# Bases que voltaram ao ICP: contam só a partir da data da volta. As gerações anteriores da série histórica continuam
# sem elas (não se recalcula o passado com bases que estavam fora). Presidência e STF saíram em 19/11/2026 e voltaram em 02/12/2026.
VOLTA = {"presidencia": "2026-12-02", "stf": "2026-12-02"}


def leituras_incompletas_14d(hist, fid, agora=None):
    """Regra de 03/12/2026: quantas leituras incompletas da fonte (deputado "não verificado" naquela conferência) houve nas
    conferências dos últimos 14 dias. Conta sempre, mesmo zero."""
    agora = agora or AGORA
    hs = [h for h in hist if h.get("base") == fid and h.get("em")
          and (agora - datetime.fromisoformat(h["em"][:19])).total_seconds() <= 14 * 86400]
    n = sum(len(h.get("leiturasIncompletas") or []) for h in hs)
    k = sum(1 for h in hs if h.get("leiturasIncompletas"))
    return (f"Leituras incompletas da API da Câmara nos últimos 14 dias: {n} (em {k} de {len(hs)} conferências). "
            "Leitura incompleta é página que não veio, erro ou tempo esgotado, ou a API devolvendo zero para quem tem gastos no "
            "arquivo anual, depois de 3 leituras; o deputado fica não verificado naquela conferência, com o motivo. "
            "Número diferente mas plausível continua sendo divergência.")


def siconfi_camaras():
    """Indicador à parte (03/12/2026): totais das câmaras × declaração mensal ao Tesouro (SICONFI). Total que bate não é
    conferência um a um e NÃO entra na nota; a divergência aparece aqui e na página da câmara (regra: sempre à vista)."""
    ents = {k: v for k, v in ((gm.J("siconfi_conferencia.json") or {}).get("entidades") or {}).items() if k.startswith("camara:")}
    if not ents:
        return None
    por = {r: sorted(v.get("cidade") or k for k, v in ents.items() if v.get("resultado") == r) for r in ("confere", "diverge", "nao_verificado")}
    meses = sorted({v.get("mesReferencia") for v in ents.values() if v.get("mesReferencia")})
    return (f"Indicador à parte, que não entra na nota: conferência dos totais empenhados por tipo de despesa com a declaração mensal "
            f"das câmaras ao Tesouro (SICONFI{', até ' + meses[-1] if meses else ''}). {len(por['confere'])} batem, "
            f"{len(por['diverge'])} divergem" + (f" ({', '.join(por['diverge'])})" if por["diverge"] else "")
            + f", {len(por['nao_verificado'])} não verificadas." + (" Nas que divergem, a diferença é entre o portal da câmara e a declaração "
            "ao Tesouro; o site reproduz o portal." if por["diverge"] else ""))


def siconfi_prefeituras():
    """Indicador à parte (03/12/2026), como o das câmaras: totais das prefeituras (Executivo com os fundos) × declaração mensal
    ao Tesouro (SICONFI, poder 10131); previdência própria (10132) à parte. Não entra na nota. "Total igual, só a classificação
    muda" é divergência (contada separada no texto)."""
    ents = (gm.J("siconfi_conferencia_prefeituras.json") or {}).get("entidades") or {}
    pref = {k: v for k, v in ents.items() if k.startswith("prefeitura:")}
    if not pref:
        return None
    so_cl = sorted(v.get("cidade") or k for k, v in pref.items() if v.get("resultado") == "diverge" and abs(v.get("diferencaTotal") or 0) < 0.005)
    n = {r: sum(1 for v in pref.values() if v.get("resultado") == r) for r in ("confere", "diverge", "nao_verificado")}
    rp = {r: sum(1 for k, v in ents.items() if k.startswith("rpps:") and v.get("resultado") == r) for r in ("confere", "diverge", "nao_verificado")}
    meses = sorted({v.get("mesReferencia") for v in pref.values() if v.get("mesReferencia")})
    return (f"Indicador à parte, que não entra na nota: conferência dos totais empenhados por tipo de despesa com a declaração mensal "
            f"das prefeituras ao Tesouro (SICONFI{', até ' + meses[-1] if meses else ''}). Executivo: {n['confere']} batem, {n['diverge']} divergem"
            + (f" ({len(so_cl)} só na classificação, com o total igual)" if so_cl else "") + f", {n['nao_verificado']} não verificadas."
            + (f" Previdência própria: {rp['confere']} batem, {rp['diverge']} divergem, {rp['nao_verificado']} não verificadas." if any(rp.values()) else "")
            + (" Nas que divergem, o site reproduz o portal." if n["diverge"] else ""))


def pncp_indicador(ente):
    """Indicador à parte (13/12/2026, item 2 aprovado pelo dono): conferência registro por registro dos contratos
    do PNCP com os empenhos do portal, visível por cidade nas páginas. NÃO entra na nota, no peso nem no nível
    nesta fase; o nível 2 parcial só depois da coleta completa de todos os contratos das prefeituras (seção 3.0).
    Divergência provada (mesmo empenho nas duas fontes do município, valores diferentes) é "problema na fonte"
    (item 3): fica visível, não conta como conferido e não dispara o teto de 40 da divergência."""
    try:
        import conferencia_pncp as cpncp
        v = cpncp.indicadores()[ente]
    except Exception:
        return None
    if not v["universo"]:
        return None
    cats = v["categorias"]
    txt = (f"Nível 2 parcial na nota (teto de cobertura 70 + 30 × fração conferida): conferência registro por registro dos contratos do PNCP com os "
           f"empenhos do portal (sem tolerância; contrato é valor global e empenho é execução do ano, por isso "
           f"empenhado parcial ou acima não é divergência provada). {fmt_n(v['confere'])} de {fmt_n(v['universo'])} "
           f"contratos conferíveis conferem; {fmt_n(cats.get('empenhado_parcial') or 0)} empenhado parcial, "
           f"{fmt_n(cats.get('empenhado_acima') or 0)} empenhado acima do contrato (sinal de atenção), "
           f"{fmt_n(cats.get('contrato_sem_empenho') or 0)} sem empenho no portal, "
           f"{fmt_n(cats.get('ambiguo') or 0)} com soma igual ambígua. O detalhe por cidade está na página de cada "
           f"{'prefeitura' if ente == 'prefeitura' else 'câmara'}.")
    divs = v["divergenciasProvadas"]
    if divs:
        casos = "; ".join(f"{d['cidade']}, empenho {d['empenho']}: PNCP R$ {d['valorPncp']:,.2f} × portal "
                          f"R$ {d['valorPortal']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
                          for d in divs[:6])
        txt += (f" Divergência provada entre as duas publicações do próprio município (problema na fonte, sinal de "
                f"atenção, sem dizer qual número está certo; não conta como conferido e não dispara o teto de "
                f"divergência): {len(divs)} caso(s) — {casos}.")
    else:
        txt += " Nenhuma divergência provada (mesmo empenho nas duas fontes com valores diferentes)."
    return txt


def cobertura_camaras():
    """Câmaras do interior: quantas das acompanhadas estão no ar (regra de 02/12/2026). Fonte: dados/camaras_status.json
    (job coletar_camaras_ms) + Dourados (SAPL, coletada em coletar_dados). Sem o arquivo de status (antes da 1ª coleta
    do job), vale a data de cada arquivo de câmara: no ar = coletada nos últimos 2 dias."""
    st = (gm.J("camaras_status.json") or {}).get("camaras") or {}
    situ = {}
    for sl, v in st.items():
        situ[v.get("cidade") or sl] = v.get("situacao") or ("no_ar" if v.get("status") == "ok" else "sem_resposta")
    for p in sorted((DADOS / "camaras").glob("*.json")):
        d = gm.J(f"camaras/{p.name}") or {}
        nome = d.get("cidade") or p.stem
        if nome in situ:
            continue
        try:
            dias = (AGORA - datetime.fromisoformat(str(d.get("ultimaAtualizacao"))[:19])).days
        except Exception:
            dias = 999
        situ[nome] = "no_ar" if dias <= 2 else ("fora_do_ar" if dias >= 7 else "sem_resposta")
    if not situ:
        return None
    fora = sorted(n for n, s_ in situ.items() if s_ != "no_ar")
    return {"total": len(situ), "noAr": len(situ) - len(fora), "fora": fora,
            "foraDoAr": sorted(n for n, s_ in situ.items() if s_ == "fora_do_ar")}


def serie_historica(nota_atual=None, em_atual=None, n_bases=None):
    """Nota geral de cada geração registrada em icp_notas_historico.jsonl, recalculada só com as bases que o ICP tem hoje
    (as notas por base são as registradas; os pesos de importância, os atuais). O arquivo bruto não muda (só acrescenta).
    Uma base que voltou (VOLTA) só entra nas gerações a partir da data da volta."""
    out = []
    for h in jsonl("icp_notas_historico.jsonl"):
        em = (h.get("em") or "")[:10]
        xs = [(b["nota"], EXTRA[k][1]) for k, b in (h.get("bases") or {}).items()
              if k in EXTRA and b.get("nota") is not None and em >= VOLTA.get(k, "")]
        out.append({"em": h.get("em"), "metodologia": h.get("metodologia"),
                    "nota": round(sum(n * w for n, w in xs) / sum(w for _, w in xs)) if xs else None, "bases": len(xs)})
    # a geração atual entra na série mesmo quando o histórico ainda não a registrou
    # (recálculo pós-conferência da mesma coleta não acrescenta linha no .jsonl)
    if nota_atual is not None and (not out or out[-1]["nota"] != nota_atual):
        out.append({"em": em_atual, "metodologia": met.VERSAO, "nota": nota_atual, "bases": n_bases if n_bases is not None else len(EXTRA)})  # bases calculadas, não definidas (16/12/2026)
    return out


def gm_classificar():
    """Roda a classificação do monitoramento (gerar_monitoramento.main) e devolve o resultado, sem a página antiga."""
    gm.pagina = lambda mon, rev: None
    gm.main()
    return gm.J("monitoramento.json")


# ─────────────────────────────────────────── páginas ───────────────────────────────────────────
def paginas(icp):
    from gerar_paginas_parlamentares import RODAPE, cabecalho, e, escreve_se_mudou, brl
    pasta = ROOT / "confiabilidade"
    pasta.mkdir(exist_ok=True)
    dt = lambda iso: datetime.fromisoformat(iso[:19]).strftime("%d/%m/%Y %H:%M") if iso else "—"
    dd = lambda iso: datetime.fromisoformat(iso[:10]).strftime("%d/%m/%Y") if iso else "—"
    num = lambda n: "—" if n is None else f"{n:,}".replace(",", ".")
    selo = lambda b: f"<span class='selo {b['statusCor']}'>{e(b['statusRotulo'])}</span>"
    nota_txt = lambda n: "Não avaliado" if n is None else str(n)
    est = """<style>
.w{max-width:1180px;margin:0 auto;padding:22px 16px 40px}.w h1{font-size:clamp(1.6rem,4vw,2.3rem);margin:.2em 0}.w h2{margin-top:34px}
.lead{color:var(--ink-soft,#c9cfdb);max-width:820px}.aviso{border:1px solid var(--border,#2a2a2a);border-left:4px solid #7b8494;border-radius:10px;padding:10px 14px;font-size:.88rem;margin:14px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:14px 0}
.card{border:1px solid var(--border,#2a2a2a);border-radius:12px;padding:14px;background:var(--surface,#11141c)}
.card b{display:block;font-size:1.7rem;font-variant-numeric:tabular-nums}.card span{font-size:.78rem;color:var(--ink-caption,#8a93a6)}
.card.verde{border-top:3px solid #1f9d6b}.card.amarelo{border-top:3px solid #c98500}.card.vermelho{border-top:3px solid #d9363e}.card.cinza{border-top:3px solid #7b8494}
.nota{display:flex;gap:22px;align-items:center;flex-wrap:wrap}.nota .n{font-size:4rem;font-weight:800;line-height:1}.dim{flex:1;min-width:260px}
.bar{display:flex;align-items:center;gap:8px;margin:5px 0;font-size:.85rem}.bar i{flex:1;height:8px;border-radius:6px;background:var(--border,#2a2a2a);overflow:hidden}
.bar i b{display:block;height:100%;background:#1f9d6b}.bar em{font-style:normal;width:84px;text-align:right;font-variant-numeric:tabular-nums}
.selo{display:inline-block;color:#fff;border-radius:999px;padding:2px 10px;font-size:.74rem;font-weight:700;max-width:100%;box-sizing:border-box}
.selo.verde{background:#1f9d6b}.selo.amarelo{background:#c98500}.selo.vermelho{background:#d9363e}.selo.cinza{background:#7b8494}
table{width:100%;border-collapse:collapse;font-size:.86rem}td,th{border-bottom:1px solid var(--border,#2a2a2a);padding:8px;text-align:left;vertical-align:top}
th{font-size:.72rem;text-transform:uppercase;letter-spacing:.05em;color:var(--ink-caption,#8a93a6)}.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.tw{overflow-x:auto;max-width:100%}small{color:var(--ink-caption,#8a93a6)}.crit{border:1px solid #d9363e;background:rgba(217,54,62,.08);border-radius:12px;padding:12px 16px;margin:16px 0}
.filtros{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}.filtros input,.filtros select{background:var(--surface,#11141c);color:inherit;border:1px solid var(--border,#2a2a2a);border-radius:8px;padding:8px 10px;font:inherit}
.filtros input{flex:1;min-width:200px}tr.base{cursor:pointer}tr.base:hover td{background:rgba(255,255,255,.03)}
.w li,.w dd,.w p{overflow-wrap:anywhere}td{overflow-wrap:break-word}
dl{display:grid;grid-template-columns:minmax(150px,240px) minmax(0,1fr);gap:6px 14px;font-size:.9rem}dt{color:var(--ink-caption,#8a93a6)}dd{margin:0}
@media(max-width:640px){dl{grid-template-columns:1fr}dt{margin-top:8px}.nota .n{font-size:3rem}.esconde-cel{display:none}}
</style>"""
    # a página principal do ICP é a aba do painel (com o menu lateral); /confiabilidade/ leva para lá
    escreve_se_mudou(pasta / "index.html", "<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
                     "<title>Confiabilidade dos Dados — ICP | Cofre Aberto MS</title><meta name='description' content='ICP — Índice de Confiabilidade Pública do Cofre Aberto MS: o que foi conferido na fonte oficial, o que está atualizado e o que tem pendência.'>"
                     "<meta http-equiv='refresh' content='0; url=/cofre-aberto-ms.html#aba=confiabilidade'><link rel='canonical' href='https://cofreabertoms.com.br/cofre-aberto-ms.html#aba=confiabilidade'></head>"
                     "<body><p>Abrindo <a href='/cofre-aberto-ms.html#aba=confiabilidade'>Confiabilidade dos Dados (ICP)</a> no painel…</p>"
                     "<script>var m=location.hash.match(/status=([a-z_]+)/);location.replace('/cofre-aberto-ms.html#aba=confiabilidade');</script></body></html>")
    # uma página por base
    for fid, b in icp["bases"].items():
        d = b["dimensoes"]
        dimtab = "".join(f"<div class='bar'><span style='width:210px'>{e(icp['nomeDimensoes'][k])}</span><i><b style='width:{v or 0}%'></b></i><em>{'Não avaliado' if v is None else v}</em></div>" for k, v in d.items())
        uv = b["ultimaVerificacao"]
        comp = "".join(f"<tr><td>{e(str(c['item']))}</td><td class='n'>{brl(c['site']) if abs(c['site']) >= 100 else c['site']}</td><td class='n'>{brl(c['fonte']) if abs(c['fonte']) >= 100 else c['fonte']}</td>"
                       f"<td class='n'>{'0' if abs(c['diferenca']) < 0.005 else brl(c['diferenca'])}</td></tr>" for c in (uv or {}).get("comparados") or [])
        tst = "".join(f"<li class='{x['nivel']}'>{'✅' if x['nivel'] == 'ok' else '⚠️' if x['nivel'] == 'aviso' else '❌'} {e(x['texto'])}</li>" for x in b["testesItens"][:80])
        hv = "".join(f"<tr><td class='n'>{dt(h['em'])}</td><td>{e(h['resultado'])}</td><td class='n'>{h.get('conferidos', 0)}</td><td class='n'>{len(h.get('divergentes') or [])}</td>"
                     f"<td><small>{e(h.get('nota') or '')}{('<br><b>Anotação:</b> ' + e(h['anotacao'])) if h.get('anotacao') else ''}</small></td></tr>"
                     for h in b["historicoVerificacoes"][::-1])
        cor = "".join(f"<li><b>{dd(c['data'])}</b> — {e(c['texto'])}</li>" for c in b["correcoes"]) or "<li>Nenhuma correção registrada para esta base.</li>"
        div = "".join(f"<li>{dt(h['em'])}: {len(h.get('divergentes') or [])} item(ns) — {e(', '.join(str(x['item']) for x in (h.get('divergentes') or [])[:5]))}"
                      f"{('<br><b>Anotação:</b> ' + e(h['anotacao'])) if h.get('anotacao') else ''}</li>" for h in b["divergencias"]) or "<li>Nenhuma divergência registrada nas conferências.</li>"
        # 17/12/2026: pedidos de esclarecimento à fonte (config/esclarecimentos_fonte.json) junto das divergências da base
        try:
            _pedidos = [x for x in json.load(open(ROOT / "config" / "esclarecimentos_fonte.json", encoding="utf-8")).get("pedidos") or []
                        if x.get("base") == fid]
        except (OSError, ValueError):
            _pedidos = []
        if _pedidos:
            div += "".join(
                f"<li><b>Pedido de esclarecimento à fonte</b> — {e(x.get('assunto') or x.get('item') or '')}. "
                + (f"Enviado em {dd(x['enviadoEm'])} (protocolo {e(x['protocolo'])}" + (f", prazo {dd(x['prazo'])}" if x.get('prazo') else "") + ")"
                   if x.get("protocolo") else "Pedido em preparação")
                + (f"; resposta: {e(x['resposta'])}" if x.get("resposta") else "; sem resposta até agora") + ".</li>"
                for x in _pedidos)
        pend = "".join(f"<li>{e(p)}</li>" for p in b["pendencias"]) or "<li>Nenhuma pendência.</li>"
        lim = "".join(f"<li>{e(x)}</li>" for x in b["limitacoes"]) or "<li>Nenhuma limitação específica registrada além das gerais da metodologia.</li>"
        verificado_txt = (f"Conferida em {dt(uv['em'])} ({e(uv.get('metodo') or '')}): resultado <b>{e(uv['resultado'])}</b>, {uv.get('conferidos', 0)} itens comparados."
                          if uv else "<b>Esta base ainda não foi conferida diretamente na fonte oficial.</b> As contas internas são testadas a cada coleta, mas isso prova só que os números fecham entre si.")
        corpo_b = f"""<main class='w'><p><small><a href='/cofre-aberto-ms.html#aba=confiabilidade'>Confiabilidade dos Dados</a> › base · <a href='/cofre-aberto-ms.html#aba=confiabilidade&p={fid}'>abrir no painel</a></small></p>
<h1>{e(b['nome'])}</h1><p>{selo(b)} <span style='font-size:1.4rem;font-weight:800;margin-left:10px'>{nota_txt(b['nota'])}</span><small> / 100</small></p>
<p class='lead'>{e(b['motivo'])}</p>
{evid_html(b, e, num, dt)}
<h2>O que foi verificado</h2><p>{verificado_txt}</p>
{f"<div class='tw'><table><thead><tr><th>Item comparado</th><th class='n'>No site</th><th class='n'>Na fonte oficial</th><th class='n'>Diferença</th></tr></thead><tbody>{comp}</tbody></table></div>" if comp else ""}
<h2>Notas por dimensão</h2>{dimtab}
<h2>Transparência técnica</h2><dl>
<dt>Órgão / governo</dt><dd>{e(b['orgao'])}</dd>
<dt>Fonte oficial</dt><dd>{e(b['fonteOficial'] or '—')}{f" — <a href='{e(b['url'])}' target='_blank' rel='noopener'>{e(b['url'])}</a>" if b.get('url') else ''}</dd>
<dt>Origem (endpoint / arquivo)</dt><dd>{e(b['endpoint'])}</dd>
<dt>Método de coleta e processamento</dt><dd>{e(b['metodo'])}</dd>
<dt>Frequência de atualização</dt><dd>coleta a cada {b['intervaloColetaDias']} dia(s); atraso normal de publicação da fonte: até {b['atrasoNormalDias']} dias</dd>
<dt>Última coleta bem-sucedida</dt><dd>{dt(b['ultimaColeta'])} (última tentativa {dt(b['ultimaTentativa'])})</dd>
<dt>Período coberto</dt><dd>{e(b['periodoReferencia'])} · dado mais recente: {e(b['dadoMaisRecente'] or '—')}</dd>
<dt>Registros</dt><dd>{num(b['registros'])}{f" · total {brl(b['total'])}" if isinstance(b['total'], (int, float)) and b['total'] > 1000 else ''}</dd>
<dt>Identificador do registro original</dt><dd>{e(b['identificadorOriginal'])}</dd>
<dt>Arquivos de dados</dt><dd>{' · '.join(f"<a href='/{e(a)}'>{e(a)}</a>" for a in b['arquivos'])}</dd>
<dt>Última verificação oficial</dt><dd>{dt((uv or {}).get('em')) if uv else 'nunca'}{' — <b>vencida</b> (mais de 30 dias: a base não conta como conferida)' if b.get('conferenciaVencida') else ''}{f" · última tentativa {dt(b['tentativaConferencia']['em'])}: <b>{e(b['tentativaConferencia']['rotulo'])}</b>" if b.get('tentativaConferencia') else ''}</dd></dl>
{(lambda u: f"<h2>Última execução do robô</h2><p><b>{e(u.get('rotulo') or 'não registrada')}</b>" + (f" — coleta {e(str(u.get('runId')))}, {dt(u.get('inicio'))}" if u.get('runId') else "") + "</p>")(b.get('ultimaExecucao') or {})}
<h2>Pendências</h2><ul>{pend}</ul>
<h2>Testes matemáticos executados ({b['testes']['ok']} aprovados · {b['testes']['avisos']} avisos · {b['testes']['erros']} erros)</h2><ul style='font-size:.85rem'>{tst or '<li>Nenhum teste específico desta base.</li>'}</ul>
<h2>Histórico de verificações na fonte</h2>{f"<div class='tw'><table><thead><tr><th class='n'>Quando</th><th>Resultado</th><th class='n'>Itens</th><th class='n'>Divergentes</th><th>Observação</th></tr></thead><tbody>{hv}</tbody></table></div>" if hv else "<p>Nenhuma conferência registrada.</p>"}
<h2>Histórico de divergências</h2><ul>{div}</ul>
<h2>Histórico de correções</h2><ul>{cor}</ul>
<h2>Limitações conhecidas</h2><ul>{lim}</ul>
<p><small>O ICP é uma metodologia independente do Cofre Aberto MS, não uma certificação oficial. <a href='/cofre-aberto-ms.html#aba=confiabilidade'>Ver todas as bases</a> ·
<a href='/dados/icp.json'>dados do índice</a></small></p></main>"""
        (pasta / fid).mkdir(exist_ok=True)
        # 24/12/2026: schema WebPage + BreadcrumbList gerado aqui (antes saía "null" e a coleta apagava o remendo do SEO)
        _url_b, _nome_b, _base = f"https://cofreabertoms.com.br/confiabilidade/{fid}/", f"{b['nome']} — confiabilidade dos dados (ICP)"[:120], "https://cofreabertoms.com.br"
        ld_b = {"@context": "https://schema.org", "@graph": [
            {"@type": "WebPage", "name": _nome_b, "url": _url_b, "inLanguage": "pt-BR",
             "isPartOf": {"@type": "WebSite", "name": "Cofre Aberto MS", "url": _base + "/"}},
            {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Início", "item": _base + "/"},
                {"@type": "ListItem", "position": 2, "name": "Confiabilidade dos dados (ICP)", "item": _base + "/cofre-aberto-ms.html#aba=confiabilidade"},
                {"@type": "ListItem", "position": 3, "name": _nome_b, "item": _url_b}]}]}
        tit_b, desc_b = (f"{b['nome']} — confiabilidade dos dados (ICP) | Cofre Aberto MS",
                         f"Status de verificação, nota ICP, origem, testes e histórico de conferências da base {b['nome']}.")
        if fid == "doems" and b.get("registros"):  # 26/12/2026 (SEO, aprovado pelo dono em 26/12/2026): a busca "doems" cai aqui
            n_b = f"{b['registros']:,}".replace(",", ".")
            tit_b = f"DOEMS: {n_b} atos do Diário Oficial de MS — confiabilidade"
            desc_b = (f"Diário Oficial de MS (DOEMS): {n_b} atos lidos pelo Cofre Aberto MS. Para buscar contratos e dispensas por empresa "
                      f"ou órgão, abra a página do DOEMS.")
        html_b = cabecalho(tit_b, desc_b,
                           f"/confiabilidade/{fid}/", None, ld_b, tipo="website").replace("</head>", est + "</head>") + corpo_b + RODAPE
        escreve_se_mudou(pasta / fid / "index.html", html_b)
    # /monitoramento/ continua funcionando: leva para a página nova
    (ROOT / "monitoramento").mkdir(exist_ok=True)
    escreve_se_mudou(ROOT / "monitoramento" / "index.html", "<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><title>Confiabilidade dos Dados — Cofre Aberto MS</title>"
                     "<meta http-equiv='refresh' content='0; url=/cofre-aberto-ms.html#aba=confiabilidade'></head>"
                     "<body><p>Esta página mudou para <a href='/cofre-aberto-ms.html#aba=confiabilidade'>Confiabilidade dos Dados (ICP)</a>.</p>"
                     "<script>var h=location.hash.replace('#','');location.replace('/cofre-aberto-ms.html#aba=confiabilidade'+(h==='camara-cg'?'&p=camara':h?'&p='+h:''));</script></body></html>")


def evid_html(b, e, num, dt):
    """Bloco 'Evidência que sustenta a nota' das páginas próprias de cada base."""
    c = b.get("cobertura")
    pct = lambda v: ("não calculada" if v is None else (f"{v:.2f}" if 0 < v < 1 else f"{round(v, 1):g}").replace(".", ",") + "%")
    linhas = [("Nível de evidência", f"<b>{b['nivel']} · {e(b['nivelNome'])}</b>"), ("Total de registros da base", num(b.get("registros")))]
    if c:
        linhas += [("Registros cobertos pela conferência", f"{num(c['registrosAbrangidos'])} de {num(c['registrosBase'])} — <b>{pct(c['percentual'])}</b>" if c["calculavel"] else "cobertura não calculada (total desconhecido)"),
                   ("Unidades conferidas", f"{num(c['unidadesConferidas'])} de {num(c['unidadesBase'])} {e(c.get('unidade') or '')}"),
                   ("Seleção", e(c.get("selecao") or "—")), ("Resultado", e(c["resultado"]) + (f" · {c['divergentes']} com divergência" if c["divergentes"] else " · nenhuma divergência")),
                   ("Data da conferência", dt(c["em"])), ("Fonte usada", e(c.get("fonteUrl") or "—")), ("Responsável", e(c.get("responsavel") or "—"))]
    else:
        linhas.append(("Conferência na fonte oficial", "nenhuma nos últimos 30 dias"))
    linhas.append(("Testes internos", f"{b['testes']['ok']} aprovados · {b['testes']['erros']} erros · tipos cobertos: {e(', '.join(b.get('categoriasTeste') or []) or 'nenhum')} ({len(b.get('categoriasTeste') or [])} de {met.N_CATEGORIAS})"))
    linhas.append(("Metodologia", f"ICP {met.VERSAO} · pela metodologia 1.0 a nota era {b['notaV1'] if b.get('notaV1') is not None else 'não avaliada'}"))
    return ("<h2>Evidência que sustenta a nota</h2><dl>" + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in linhas) + "</dl><ul>"
            + "".join(f"<li>{e(a)}</li>" for a in b.get("avisosMetodologicos") or []) + "</ul>")


def sitemap():
    """Antes acrescentava /confiabilidade/ ao sitemap. Desde 02/12/2026 o sitemap é montado só por gerar_sitemap.py."""
    print("ℹ️ gerar_icp.py --sitemap não faz mais nada: o sitemap é montado por scripts/gerar_sitemap.py")


if __name__ == "__main__":
    sitemap() if "--sitemap" in sys.argv else main()
