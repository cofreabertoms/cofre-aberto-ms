#!/usr/bin/env python3
"""
Cofre Aberto MS — Página própria de cada órgão: /orgao/<sigla>/

Junta o que o site já coleta sobre cada órgão público de MS:
  - Judiciário (TJMS, TRT24) e TCE-MS: remunerações, quantos recebem acima do
    teto, penduricalhos item por item, evolução mensal e os maiores salários
  - Câmara Municipal de Campo Grande: maiores salários da folha
  - cada órgão do Governo do Estado (secretarias, polícias, autarquias):
    folha (média, acima do teto, maiores salários), diárias de viagem, membros
    do primeiro escalão e despesas pagas no ano

Gera /orgao/<slug>/index.html, o índice /orgao/ (o sitemap é montado por gerar_sitemap.py).
Roda depois de gerar_paginas_empresas.py.
"""

import json, re, unicodedata
from pathlib import Path

import bloco_diogrande  # noqa: E402  atos do DIOGRANDE pela sigla do órgão (17/12/2026)
import anonimizar_servidores as an  # noqa: E402  (nome fora da aba Supersalários: só magistrado e membro)
from cartoes import cartao  # noqa: E402
from gerar_paginas_parlamentares import (ANO, DADOS, HOJE, ROOT, RODAPE, SITE, brl, cabecalho, compacto, data_br, e,  # noqa: E402
                                         escreve_se_mudou, milhar)

PASTA = ROOT / "orgao"
CSS_EXTRA = """
.lst td:first-child a{color:var(--ink);font-weight:600}
.busca{width:100%;padding:10px 14px;margin:6px 0 16px;border:1px solid var(--border);border-radius:9px;background:var(--surface-2);color:var(--ink);font-size:.9rem}
.citar{overflow-wrap:anywhere}
"""
NOMES = {"tjms": "Tribunal de Justiça de Mato Grosso do Sul (TJMS)", "trt24": "Tribunal Regional do Trabalho da 24ª Região (TRT24)",
         "tce": "Tribunal de Contas do Estado de Mato Grosso do Sul (TCE-MS)", "camara-cg": "Câmara Municipal de Campo Grande"}


def carregar(nome):
    try:
        return json.load(open(DADOS / nome, encoding="utf-8"))
    except Exception:
        return {}


def slug(t):
    t = unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def norm(t):
    t = unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z ]", " ", re.sub(r"\([^)]*\)", " ", t)).split()


def grade(itens):
    return "<div class='resumo-grid'>" + "".join(
        f"<div class='resumo-item'><div class='resumo-val'>{e(v)}</div><div class='resumo-label'>{e(l)}</div></div>" for v, l in itens) + "</div>"


def tabela(cab, linhas):
    th = "".join(f"<th{' class=num' if c.startswith('#') else ''}>{e(c.lstrip('#'))}</th>" for c in cab)
    return f"<div class='tabela-wrap'><table><thead><tr>{th}</tr></thead><tbody>{''.join(linhas)}</tbody></table></div>"


def bloco_salarios(o, pessoas, teto, nota=""):
    lin = [f"<tr><td class='f'>{e(an.nome_fora_da_aba(p) or 'Servidor(a) — nome não publicado')}<small>{e(p.get('cargo') or '')}{' · ' + e(p['situacao']) if p.get('situacao') and p['situacao'] != 'Ativo' else ''}</small></td>"
           f"<td class='num'>{brl(p['bruto'])}</td><td class='num'>{brl(p['liquido'])}</td></tr>" for p in pessoas]
    return (f"<h2>Remunerações</h2><p>Folha de <strong>{e(o['mes'])}</strong>: {milhar(o['pessoas'])} pessoas, média bruta de "
            f"<strong>{brl(o['mediaBruta'])}</strong>. <strong>{milhar(o.get('liquidoAcimaTeto', 0))}</strong> receberam líquido acima do teto "
            f"constitucional ({brl(teto)}) e {milhar(o['acimaTeto'])} tiveram bruto acima dele.{nota}</p>"
            + (f"<h2 style='font-size:1rem'>Maiores remunerações do mês</h2>" + tabela(["Nome", "#Bruto", "#Líquido"], lin) if lin else "")
            + ("<p class='correcao' style='font-size:.82rem;color:var(--ink-soft,#9aa0a6);border-left:3px solid var(--border,#3a3f47);padding:4px 10px'>"
               "Correção em 16/12/2026: a lista mostrava o nome de servidores; agora o nome aparece só para magistrados e membros do Ministério "
               "Público e do Tribunal de Contas. As diárias deixaram de mostrar nome e CPF mascarado.</p>" if str(HOJE) <= "2027-03-16" and lin else "")
            + "<p class='aviso' style='margin-top:12px'>Acima do teto não é sinônimo de irregular: verbas indenizatórias (auxílios, diárias, "
              "indenização de férias) ficam fora do teto por lei, e pagamentos atrasados podem inflar um único mês.</p>")


def bloco_cargos_cg():
    """Servidores da Câmara CG por cargo (16/12/2026): agregado da folha já coletada,
    sem nome de servidor. Sem dado agregado, o bloco não aparece."""
    d = (carregar("camara_municipal.json").get("servidoresPorCargo") or {})
    lista = d.get("lista") or []
    if not lista:
        return ""
    total = d.get("servidores") or sum(x["quantidade"] for x in lista)
    lin = []
    for x in lista:
        pct = x["quantidade"] / total * 100 if total else 0
        lin.append(f"<tr><td class='f'>{e(x['cargo'])}</td><td class='num'>{milhar(x['quantidade'])}</td>"
                   f"<td class='num'>{pct:.1f}%</td><td class='num'>{brl(x['totalBruto'])}</td>"
                   f"<td class='num'>{brl(x['mediaBruta'])}</td></tr>")
    sem = sum(x.get("semProventos") or 0 for x in lista)
    nota_sem = (f" {milhar(sem)} registros da folha vieram sem proventos informados na fonte e entram na contagem "
                f"com valor zero na soma." if sem else "")
    return (f"<h2>Servidores por cargo</h2><p>Folha de <strong>{e(d.get('referencia') or '')}</strong>: "
            f"<strong>{milhar(total)} servidores</strong> em <strong>{milhar(d.get('cargos') or len(lista))} cargos</strong>, "
            f"com proventos brutos somando <strong>{brl(d.get('totalBruto') or 0)}</strong> no mês. "
            f"A tabela é o agregado por cargo da folha do portal da Câmara, sem nome de servidor.{nota_sem}</p>"
            + tabela(["Cargo", "#Servidores", "#% da folha", "#Custo mensal (bruto)", "#Média bruta"], lin)
            + "<p class='aviso' style='margin-top:12px'>Fonte: Portal da Transparência da Câmara Municipal de "
              "Campo Grande (Fiorilli SCPI, folha de servidores). A lotação publicada na folha não separa os "
              "gabinetes neste mês, por isso o recorte é só por cargo.</p>")

def bloco_estrutura_cg():
    """Funcionários da estrutura da Câmara CG (aprovado pelo dono em 19/12/2026):
    71 identificáveis pelo cargo com nome/cargo/bruto; 120 em cargos mistos só com
    total por cargo, pessoa não verificada; lotação não verificada com motivo."""
    d = (carregar("camara_municipal.json").get("estruturaCamara") or {})
    ident = d.get("identificaveis") or []
    if not ident:
        return ""
    lin = [f"<tr><td class='f'>{e(x['nome'])}</td><td>{e(x['cargo'])}</td>"
           f"<td class='num'>{brl(x['bruto'])}</td></tr>" for x in ident]
    if d.get("naoVerificado"):
        # 21/12/2026: sem a folha do mesmo mês da composição dos gabinetes, a divisão por gabinete e cargo é
        # "não verificado" — não mostra contagem de gabinete/estrutura nem cargos mistos (nem zero).
        return (f"<h2 id='funcionarios-estrutura'>Funcionários da estrutura da Câmara</h2><p>Folha de "
                f"<strong>{e(d.get('referencia') or '')}</strong>: {milhar(d.get('folha') or 0)} registros. "
                f"<strong>Divisão entre gabinetes e estrutura: não verificado</strong> — {e(d['naoVerificado'])}. "
                f"{milhar(len(ident))} pessoas estão em cargos que não aparecem em nenhum gabinete e entram nome a nome "
                "abaixo, sem CPF nem matrícula; quantas pessoas dos cargos que também existem nos gabinetes são da "
                "estrutura fica <strong>não verificado</strong>.</p>"
                + "<div id='estrutura-nome-a-nome' style='scroll-margin-top:80px'></div>"
                + tabela(["Nome", "Cargo", "#Salário bruto"], lin)
                + "<p class='aviso' style='margin-top:12px'>Fonte: Portal da Transparência da Câmara Municipal de "
                  "Campo Grande (Fiorilli SCPI, folha de servidores).</p>")
    mistos = d.get("cargosMistos") or []
    lin_m = [f"<tr><td class='f'>{e(x['cargo'])}</td><td class='num'>{milhar(x['foraGabinetes'])}</td>"
             "<td>cargo misto — pessoa não verificada</td></tr>" for x in mistos]
    n_misto = sum(x["foraGabinetes"] for x in mistos)
    return (f"<h2 id='funcionarios-estrutura'>Funcionários da estrutura da Câmara</h2><p>Folha de <strong>{e(d.get('referencia') or '')}</strong>: "
            f"{milhar(d.get('folha') or 0)} registros = {milhar(d.get('vereadores') or 0)} vereadores + "
            f"{milhar(d.get('gabinetes') or 0)} nos gabinetes + <strong>{milhar(d.get('foraGabinetes') or 0)} fora "
            f"dos gabinetes</strong>. <strong id='estrutura-lotacao' style='scroll-margin-top:80px'>Lotação não verificada:</strong> {e(d.get('lotacaoNaoVerificada') or '')}. "
            f"{milhar(len(ident))} pessoas estão em cargos que não aparecem em nenhum gabinete e entram nome a nome "
            f"abaixo, sem CPF nem matrícula. Outras {milhar(n_misto)} estão em cargos mistos, que também existem "
            "nos gabinetes: o total por cargo é conhecido, mas quem é da estrutura fica <strong>não verificado</strong> "
            "até a Câmara publicar a lotação.</p>"
            + "<div id='estrutura-nome-a-nome' style='scroll-margin-top:80px'></div>"
            + tabela(["Nome", "Cargo", "#Salário bruto"], lin)
            + "<h3 id='estrutura-mistos' style='font-size:1rem;scroll-margin-top:80px'>Cargos mistos fora dos gabinetes (pessoa não verificada)</h3>"
            + tabela(["Cargo", "#Fora dos gabinetes", "Situação"], lin_m)
            + "<p class='aviso' style='margin-top:12px'>Fonte: Portal da Transparência da Câmara Municipal de "
              "Campo Grande (Fiorilli SCPI, folha de servidores).</p>")

def tabela_contratos_cg(cab, linhas):
    """Tabela de contratos vigentes com rolagem em cima e embaixo sincronizada,
    mesmo padrão dos diários oficiais (diario_ui.py): barra nativa escondida,
    barras só aparecem quando a tabela transborda e somem no celular (cartões)."""
    th = "".join(f"<th{' class=num' if c.startswith('#') else ''}>{e(c.lstrip('#'))}</th>" for c in cab)
    return ("""<style>
.contratos-rolagem{display:none;overflow-x:auto;overflow-y:hidden;height:18px}
.contratos-rolagem>div{height:1px}
.contratos-tabela-wrap{overflow-x:auto;scrollbar-width:none}
.contratos-tabela-wrap::-webkit-scrollbar{display:none}
.contratos-tabela-wrap table{min-width:1020px}
@media(max-width:640px){
 .contratos-rolagem{display:none!important}
 .contratos-tabela-wrap table{min-width:0}
}
</style>
<div class='contratos-rolagem-wrap'>
<div class='contratos-rolagem contratos-rolagem-topo' aria-hidden='true'><div></div></div>
"""
            f"<div class='tabela-wrap contratos-tabela-wrap'><table><thead><tr>{th}</tr></thead>"
            f"<tbody>{''.join(linhas)}</tbody></table></div>"
            """<div class='contratos-rolagem contratos-rolagem-baixo' aria-hidden='true'><div></div></div>
</div>
<script>
document.querySelectorAll('.contratos-rolagem-wrap').forEach(function(wrap){
 var topo=wrap.querySelector('.contratos-rolagem-topo'), meio=wrap.querySelector('.contratos-tabela-wrap'),
     baixo=wrap.querySelector('.contratos-rolagem-baixo'), tabela=wrap.querySelector('table');
 function largura(){var precisa=tabela.scrollWidth>meio.clientWidth+1;
  topo.style.display=precisa?'block':'none'; baixo.style.display=precisa?'block':'none';
  topo.firstElementChild.style.width=tabela.scrollWidth+'px';
  baixo.firstElementChild.style.width=tabela.scrollWidth+'px';}
 var sincronizando=false;
 [topo,meio,baixo].forEach(function(origem){
  origem.addEventListener('scroll',function(){
   if(sincronizando)return; sincronizando=true;
   [topo,meio,baixo].forEach(function(d){if(d!==origem)d.scrollLeft=origem.scrollLeft;});
   requestAnimationFrame(function(){sincronizando=false;});});});
 window.addEventListener('resize',largura);
 wrap.addEventListener('toggle',largura,true);
 largura();
});
</script>""")

def bloco_contratos_cg():
    """Contratos clicáveis da Câmara CG (16/12/2026): lista do portal Fiorilli,
    vigentes de fato, alertas nossos e termos de aditivo não verificados."""
    d = carregar("camara_cg_contratos.json")
    contratos = d.get("contratos") or []
    if not contratos:
        return ""
    r = d.get("resumo") or {}
    vig = [c for c in contratos if c.get("vigente")]
    ano = (r.get("referencia") or "")[:4]
    linhas_ano = sum(1 for c in contratos if c.get("exercicioConsulta") == int(ano)) if ano.isdigit() else 0
    def link_empresa(c):
        digitos = "".join(ch for ch in (c.get("cnpj") or "") if ch.isdigit())
        nome = e(c.get("fornecedor") or "Fornecedor não informado na fonte")
        if len(digitos) == 14 and (ROOT / "empresa" / digitos[:8] / "index.html").exists():
            return f"<a href='/empresa/{digitos[:8]}/'>{nome}</a>"
        return nome
    lin = []
    for c in vig:
        alertas = "".join(f"<small><b>{e(a)}</b></small>" for a in c.get("alertas") or [])
        det = (f"<details><summary>Detalhe do contrato {e(c['codigo'])}</summary>"
               f"<p style='font-size:.82rem;margin:6px 0 0'>Objeto: {e(c.get('objeto') or 'não informado na fonte')}<br>"
               f"Forma: {e(c.get('forma') or 'não informada na fonte')}"
               + (f" · processo {e(c['processo'])}" if c.get("processo") else "")
               + (f" · nº da modalidade {e(c['numeroModalidade'])}" if c.get("numeroModalidade") else "")
               + f"<br>Assinatura: {data_br(c.get('assinatura'))} · vigência original: "
                 f"{data_br(c.get('vigenciaInicial'))} a {data_br(c.get('vigenciaFinalOriginal'))} · "
                 f"vencimento atual: {data_br(c.get('vencimentoAtual'))}<br>"
                 f"Inicial {brl(c.get('valorInicial'))} + aditivos {brl(c.get('aditado'))} = {brl(c.get('valorTotal'))}. "
                 f"Termos de aditivo um a um: <b>{e(c.get('termosAditivos') or 'não verificado')}</b>.</p></details>")
        lin.append(f"<tr><td class='f'>{e(c['codigo'])}{det}</td>"
                   f"<td class='f'>{link_empresa(c)}<small>CNPJ {e(c.get('cnpj') or 'não informado na fonte')}</small>{alertas}</td>"
                   f"<td>{e((c.get('objeto') or '')[:180])}</td>"
                   f"<td>{e(c.get('forma') or 'não informada')}</td>"
                   f"<td>{data_br(c.get('vigenciaInicial'))} a {data_br(c.get('vencimentoAtual'))}</td>"
                   f"<td class='num'>{brl(c.get('valorInicial'))}</td>"
                   f"<td class='num'>{brl(c.get('aditado'))}</td>"
                   f"<td class='num'>{brl(c.get('valorTotal'))}</td></tr>")
    fora = [c for c in contratos if c.get("problemaNaFonte") or c.get("foraListagemExercicioAtual")]
    fora_html = ""
    if fora:
        itens = "".join(
            f"<li>Contrato {e(c['codigo'])} — {e(c.get('fornecedor') or '')}: "
            + ("<b>problema na fonte</b> (total de aditivos implausível em exercício anterior da "
               "própria fonte), fora das somas." if c.get("problemaNaFonte") else
               "<b>sinal de atenção</b>: vencimento futuro, mas fora da listagem do exercício "
               "corrente; não somado aos vigentes (não verificado se continua).")
            + "</li>" for c in fora)
        fora_html = f"<h3 style='font-size:1rem'>Fora das somas, visível</h3><ul>{itens}</ul>"
    n_aditivo_alerta = sum(1 for c in vig if any("25%" in a for a in c.get("alertas") or []))
    n_ceis = sum(1 for c in vig if any("CEIS" in a for a in c.get("alertas") or []))
    return (f"<h2>Contratos da Câmara</h2><p>Listagem oficial de contratos do portal da Câmara "
            f"(exercício de {e(ano)}: {milhar(linhas_ano)} linhas; <b>{milhar(r.get('vigentes') or len(vig))} vigentes de fato</b> "
            f"em {data_br(r.get('referencia'))} — vencimento atual a partir de hoje, sem encerramento nem anulação; "
            f"as demais linhas já venceram ou foram encerradas/anuladas). Os vigentes somam "
            f"<b>{brl(r.get('valorTotalVigentes'))}</b> (inicial {brl(r.get('valorInicialVigentes'))} + "
            f"aditivos {brl(r.get('aditadoVigentes'))}); {milhar(r.get('comAditivoVigentes') or 0)} têm aditivo e "
            f"{milhar(r.get('dispensaInexigibilidadeVigentes') or 0)} são de dispensa ou inexigibilidade "
            f"({brl(r.get('dispensaInexigibilidadeValor'))}). Clique no detalhe de cada contrato para objeto, "
            f"forma, vigência e valores. Termos de aditivo um a um: <b>não verificado</b> — o portal publica "
            f"só o total de aditivos, sem número, data e valor de cada termo.</p>"
            f"<p class='aviso'><b>Sinais de atenção nossos</b> (critério objetivo, não é conclusão de "
            f"irregularidade): {milhar(n_aditivo_alerta)} contratos vigentes com aditivos de 25% ou mais do "
            f"inicial — o portal não separa acréscimo de prorrogação de serviço contínuo, que renova o valor "
            f"do período; {milhar(r.get('dispensaInexigibilidadeVigentes') or 0)} por dispensa ou "
            f"inexigibilidade; {milhar(n_ceis)} com fornecedor em CEIS/CNEP da CGU.</p>"
            + tabela_contratos_cg(["Contrato", "Fornecedor", "Objeto", "Forma", "Vigência (início a vencimento atual)",
                      "#Inicial", "#Aditado", "#Total"], lin)
            + fora_html
            + "<p class='aviso' style='margin-top:12px'>Fonte: Portal da Transparência da Câmara Municipal "
              "de Campo Grande (Fiorilli SCPI, listagem JSON de contratos). Nome de fiscal e CPF não são "
              "publicados. Coletado em " + data_br((d.get("ultimaAtualizacao") or "")[:10]) + ".</p>")


def bloco_portal_cg():
    """Portal novo da Câmara CG (45.225.6.90), fonte aprovada pelo dono em 24/12/2026: pagamentos às agências de
    publicidade, diárias (nome só de vereador), repasse do duodécimo e despesas por elemento."""
    d = carregar("camara_cg_portal.json")
    anos = {a: r for a, r in (d.get("anos") or {}).items() if r.get("despesas") or r.get("diarias")}
    if not anos:
        return ""
    ordem = sorted(anos)
    # 24/12/2026: há meia diária (0,5; 1,5…); a quantidade não pode ser arredondada
    num = lambda x: "—" if x is None else (f"{x:,.0f}".replace(",", ".") if float(x).is_integer() else f"{x:.1f}".replace(".", ","))
    contratos = {re.sub(r"\D", "", c.get("cnpj") or ""): c for c in (carregar("camara_cg_contratos.json").get("contratos") or []) if c.get("vigente")}
    partes = ["<h2 id='portal-novo'>Despesas, diárias e repasses — portal novo da Câmara</h2>"]
    leit = []
    for a in ordem:
        for k, rot in (("despesas", "despesas"), ("diarias", "diárias")):
            x = anos[a].get(k) or {}
            if x:
                bate = x.get("totalGeralNaFonte") == x.get("somaDosItens")
                leit.append(f"{rot} {a}: {milhar(x['registrosLidos'])} de {milhar(x['registrosNaFonte'] or 0)} registros"
                            + (", soma igual ao total do portal" if bate else ", <b>soma diferente do total do portal</b>"))
    partes.append("<p>Lido no <a href='http://45.225.6.90/index/'>portal de transparência da Câmara</a> em "
                  + data_br((d.get("ultimaAtualizacao") or "")[:10]) + ": " + "; ".join(leit) + ". "
                  "Valores empenhados e pagos de cada empenho, como o portal publica. Nenhum CPF é guardado; "
                  "nas diárias, só vereador aparece com nome.</p>")
    # Agências de publicidade
    pub = {}
    for a in ordem:
        for i in (anos[a].get("despesas") or {}).get("itens") or []:
            if "PUBLICIDADE" in (i.get("subelemento") or "").upper() and i.get("cnpj"):
                q = pub.setdefault(i["cnpj"], {"nome": i["credor"], "anos": {}})
                y = q["anos"].setdefault(a, [0.0, 0.0, 0])
                y[0] += i.get("empenhado") or 0
                y[1] += i.get("pago") or 0
                y[2] += 1
    antigos = [i for i in ((anos.get("2025") or {}).get("despesas") or {}).get("itens") or []
               if "PUBLICIDADE" in (i.get("subelemento") or "").upper() and (i.get("data") or "") < "2025-05-01"]
    nota_ant = (f" Em 2025, {milhar(len(antigos))} empenhos de publicidade são de antes de 01/05/2025 "
                f"({brl(sum(i.get('pago') or 0 for i in antigos))} pagos), quando ainda valia o contrato de 2019." if antigos else "")
    if pub:
        cab = "<th>Agência</th>" + "".join(f"<th class=num>Empenhado {a}</th><th class=num>Pago {a}</th>" for a in ordem)
        lin, tot = [], {a: [0.0, 0.0] for a in ordem}
        for cnpj, q in sorted(pub.items(), key=lambda kv: -sum(v[1] for v in kv[1]["anos"].values())):
            c = contratos.get(re.sub(r"\D", "", cnpj))
            ref = f"<small>CNPJ {e(cnpj)}" + (f" · contrato {e(c['codigo'])}, total contratado {brl(c.get('valorTotal'))}" if c else "") + "</small>"
            cel = ""
            for a in ordem:
                y = q["anos"].get(a, [0, 0, 0])
                tot[a][0] += y[0]
                tot[a][1] += y[1]
                cel += f"<td class='num'>{brl(y[0])}</td><td class='num'>{brl(y[1])}</td>"
            lin.append(f"<tr><td class='f'>{e(q['nome'])}{ref}</td>{cel}</tr>")
        lin.append("<tr><td class='f'><b>Total</b></td>" + "".join(f"<td class='num'><b>{brl(tot[a][0])}</b></td><td class='num'><b>{brl(tot[a][1])}</b></td>" for a in ordem) + "</tr>")
        partes.append("<h3 style='font-size:1.05rem'>Agências de publicidade: quanto a Câmara empenhou e pagou</h3>"
                      "<p>Empenhos do subelemento Serviços de publicidade e propaganda, por agência. O contrato citado em "
                      "cada linha é o vigente hoje (assinado em 26/12/2024); parte dos pagamentos de 2025 pode ser do contrato "
                      "anterior, de 2019, que venceu em 01/05/2025. Qual contrato cada pagamento quita: <b>não verificado</b> — "
                      "o portal não liga o empenho ao contrato." + nota_ant + "</p>"
                      f"<div class='tabela-wrap'><table><thead><tr>{cab}</tr></thead><tbody>{''.join(lin)}</tbody></table></div>")
    # Diárias
    ver, srv, qtd = {}, {a: 0.0 for a in ordem}, {}
    for a in ordem:
        for i in (anos[a].get("diarias") or {}).get("itens") or []:
            if i.get("vereador"):
                v = ver.setdefault(i["vereador"], {"no_site": i.get("vereadorNoSite"), "anos": {}})
                y = v["anos"].setdefault(a, [0.0, 0.0])
                y[0] += i.get("quantidade") or 0
                y[1] += i.get("pago") or 0
            else:
                srv[a] += i.get("pago") or 0
    if ver or any(srv.values()):
        cab = "<th>Vereador</th>" + "".join(f"<th class=num>Diárias {a}</th><th class=num>Pago {a}</th>" for a in ordem)
        # 24/12/2026: os vereadores da página sem nenhuma diária no portal aparecem com zero (conferidos, não omitidos)
        for v0 in carregar("camara_municipal.json").get("vereadores") or []:
            ver.setdefault(v0["nome"], {"no_site": True, "anos": {}, "zero": True})
        lin = []
        for nome, v in sorted(ver.items(), key=lambda kv: (-sum(y[1] for y in kv[1]["anos"].values()), kv[0])):
            cel = "".join(f"<td class='num'>{num(v['anos'].get(a, [0, 0])[0])}</td><td class='num'>{brl(v['anos'].get(a, [0, 0])[1])}</td>" for a in ordem)
            obs = ("<small>nenhuma diária no portal em " + " e ".join(ordem) + "</small>" if not any(y[1] for y in v["anos"].values())
                   else "" if v["no_site"] else "<small>nome do portal; não está entre os 29 da página</small>")
            lin.append(f"<tr><td class='f'>{e(nome)}{obs}</td>{cel}</tr>")
        lin.append("<tr><td class='f'>Servidores (nomes não publicados)</td>" + "".join(f"<td class='num'>—</td><td class='num'>{brl(srv[a])}</td>" for a in ordem) + "</tr>")
        tot = {a: sum(i.get("pago") or 0 for i in (anos[a].get("diarias") or {}).get("itens") or []) for a in ordem}
        lin.append("<tr><td class='f'><b>Total</b></td>" + "".join(f"<td class='num'>—</td><td class='num'><b>{brl(tot[a])}</b></td>" for a in ordem) + "</tr>")
        partes.append("<h3 style='font-size:1.05rem'>Diárias pagas pela Câmara</h3>"
                      "<p>Diárias de viagem por empenho. Vereador aparece com nome; servidor comum entra só no total. "
                      "A consulta de diárias do portal antigo da Câmara vem vazia; estes números são do portal novo.</p>"
                      f"<div class='tabela-wrap'><table><thead><tr>{cab}</tr></thead><tbody>{''.join(lin)}</tbody></table></div>")
    # Duodécimo
    # 24/12/2026: devolução vai da Câmara para a Prefeitura e não entra como repassado (sentido lido na própria linha)
    lin, resumo = [], []
    for a in ordem:
        rep = dev = prev = 0.0
        for t in (anos[a].get("transferencias") or {}).get("itens") or []:
            mes = e(str(t.get("mes_extenso") or "").split(" - ")[-1].capitalize()) + "/" + e(a)
            para_camara = "CÂMARA" in str(t.get("entidade_recebedora") or "").upper()
            v = t.get("valor") or 0
            prev += t.get("valor_previsto") or 0
            if para_camara:
                rep += v
                lin.append(f"<tr><td class='f'>{mes}</td><td>Repasse da Prefeitura à Câmara</td>"
                           f"<td class='num'>{brl(t.get('valor_previsto'))}</td><td class='num'>{brl(v)}</td><td class='num'>—</td></tr>")
            else:
                dev += v
                lin.append(f"<tr><td class='f'>{mes}</td><td>{e(t.get('tipo_conta') or 'Transferência')} da Câmara à Prefeitura</td>"
                           f"<td class='num'>—</td><td class='num'>—</td><td class='num'>{brl(v)}</td></tr>")
        resumo.append(f"{e(a)}: previsto {brl(prev)}, repassado à Câmara {brl(rep)}" + (f", devolvido à Prefeitura {brl(dev)}" if dev else ""))
    if lin:
        partes.append("<h3 style='font-size:1.05rem'>Repasse do duodécimo da Prefeitura para a Câmara</h3>"
                      "<p>" + "; ".join(resumo) + ".</p>"
                      "<details><summary>Ver mês a mês</summary><div class='tabela-wrap'><table><thead><tr><th>Mês</th><th>Movimento</th>"
                      f"<th class=num>Previsto</th><th class=num>Repassado à Câmara</th><th class=num>Devolvido à Prefeitura</th></tr></thead><tbody>{''.join(lin)}</tbody></table></div></details>")
    # Despesas por elemento
    el = {}
    for a in ordem:
        for i in (anos[a].get("despesas") or {}).get("itens") or []:
            k = (i.get("elemento") or "não informado").strip()
            el.setdefault(k, {}).setdefault(a, 0.0)
            el[k][a] += i.get("pago") or 0
    if el:
        lin = [f"<tr><td class='f'>{e(k)}</td>" + "".join(f"<td class='num'>{brl(v.get(a, 0))}</td>" for a in ordem) + "</tr>"
               for k, v in sorted(el.items(), key=lambda kv: -kv[1].get(ordem[-1], 0))]
        partes.append("<h3 style='font-size:1.05rem'>Despesas da Câmara por elemento (valor pago)</h3>"
                      "<details><summary>Ver todos os elementos</summary><div class='tabela-wrap'><table><thead><tr><th>Elemento</th>"
                      + "".join(f"<th class=num>Pago {a}</th>" for a in ordem) + f"</tr></thead><tbody>{''.join(lin)}</tbody></table></div></details>")
    partes.append("<p class='aviso'>Fonte: Portal da Transparência da Câmara Municipal de Campo Grande (portal novo, telas Despesas, "
                  "Diárias e Transferências). Conferência: a soma das linhas lidas é comparada com o Total Geral que o portal mostra; "
                  "base nova, em implantação no ICP.</p>")
    return "".join(partes)

def bloco_pendur(p):
    itens = [i for i in p["itens"] if i["valor"] > 0][:15]
    if not itens:
        return ""
    mx = itens[0]["valor"]
    return ("<h2>Penduricalhos, item por item</h2><p>O que foi pago além da remuneração base em " + e(p["mes"]) + ".</p><div class='bars'>" + "".join(
        f"<div class='bar'><span>{e(i['item'])} · {i['pessoas']} pessoas</span><b>{brl(i['valor'])}</b><div class='t'><i style='width:{i['valor'] / mx * 100:.1f}%'></i></div></div>"
        for i in itens) + "</div>")


def bloco_evol(ev):
    ms = ev.get("meses") or []
    if not ms:
        return ""
    return ("<h2>Mês a mês: base x outras remunerações</h2>" + tabela(["Mês", "#Pessoas", "#Remuneração base", "#Outras remunerações"],
            [f"<tr><td>{e(m['mes'])}</td><td class='num'>{m['pessoas']}</td><td class='num'>{brl(m['base'])}</td><td class='num'>{brl(m['outras'])}</td></tr>" for m in ms]))


def pagina(sl, nome, sigla, blocos, resumo_txt, fonte):
    url = f"/orgao/{sl}/"
    titulo = f"{nome}: salários, penduricalhos e gastos em {ANO} | Cofre Aberto MS"
    jsonld = {"@context": "https://schema.org", "@type": "GovernmentOrganization", "name": nome, "url": SITE + url,
              "areaServed": "Mato Grosso do Sul"}
    corpo = f"""<p class="breadcrumb"><a href="/">Início</a> / <a href="/orgao/">Órgãos</a> / {e(sigla)}</p>
<article><h1>{e(nome)}</h1>
<p class="cargo" style="margin-bottom:16px">{e(resumo_txt)}</p>
{''.join(blocos)}
{bloco_diogrande.do_orgao(sigla)}
<div class="acoes" style="margin-top:18px"><a class="btn prim" href="/cofre-aberto-ms.html#aba=supersalarios">Supersalários no painel</a>
<a class="btn" href="/dados/csv/supersalarios_ranking.csv" download>Baixar planilha (CSV)</a></div>
<h2>Como citar</h2>
<div class="citar">COFRE ABERTO MS. <i>{e(nome)} — remunerações e gastos em {ANO}</i>. Fonte dos dados: {e(fonte)}. Compilados em {data_br(HOJE.isoformat())}. Disponível em: {SITE}{url}.</div>
</article>"""
    img = cartao("orgao-" + sl, nome, f"Salários, penduricalhos e gastos em {ANO}")
    return (cabecalho(titulo, resumo_txt[:300], url, img, jsonld, tipo="website", voltar_para="/orgao/")  # ← Voltar (pedido do dono, 28/12/2026)
            .replace("</style>", CSS_EXTRA + "</style>", 1) + corpo + RODAPE)


def main():
    ss = carregar("supersalarios.json")
    if ss.get("ano") != ANO:
        print("⚠️ supersalarios.json ausente ou de outro ano — páginas de órgão não geradas")
        return
    teto = ss["teto"]
    gov = carregar("governo_ms.json")
    paginas = []

    # Judiciário e TCE
    for oid, chave_res in (("tjms", "TJMS"), ("trt24", "TRT24"), ("tce", "TCE-MS")):
        res = [o for o in ss.get("orgaos", []) if o["orgao"].startswith(chave_res)]
        if not res:
            continue
        gente = sorted((p for p in ss.get("ranking", []) if p.get("orgaoId") == oid), key=lambda p: -p["bruto"])[:25]
        blocos = []
        for o in res:
            sub = [p for p in gente if p["orgao"] == o["orgao"]] if oid == "tce" else gente
            blocos.append((f"<h2 style='font-size:1.05rem'>{e(o['orgao'].split(' — ')[-1].capitalize())}</h2>" if oid == "tce" else "")
                          + bloco_salarios(o, sub[:20], teto))
        p = (ss.get("penduricalhos") or {}).get(oid)
        if p:
            blocos.append(bloco_pendur(p))
        ev = (ss.get("evolucao") or {}).get(oid)
        if ev:
            blocos.append(bloco_evol(ev))
        comp = next((x for x in ss.get("comparacaoTJs", []) if x["orgao"] == "TJMS"), None) if oid == "tjms" else None
        if comp:
            blocos.insert(0, f"<p class='aviso'>Com média bruta de <strong>{brl(comp['mediaBruta'])}</strong> por magistrado ({e(comp['mes'])}), o TJMS tem a "
                             f"<strong>{comp['posicao']}ª maior remuneração média</strong> entre {len(ss['comparacaoTJs'])} tribunais de justiça estaduais com dados no DadosJusBr.</p>")
        o0 = res[0]
        resumo_txt = (f"{milhar(sum(o['pessoas'] for o in res))} contracheques analisados; {milhar(sum(o.get('liquidoAcimaTeto', 0) for o in res))} "
                      f"com líquido acima do teto em {o0['mes']}.")
        fonte = "DadosJusBr / Transparência Brasil (contracheques enviados ao CNJ)" if oid != "tce" else "Portal da Transparência do TCE-MS"
        paginas.append({"slug": oid if oid != "tce" else "tce-ms", "nome": NOMES[oid], "sigla": chave_res,
                        "html": pagina(oid if oid != "tce" else "tce-ms", NOMES[oid], chave_res, blocos, resumo_txt, fonte),
                        "pessoas": sum(o["pessoas"] for o in res), "acima": sum(o.get("liquidoAcimaTeto", 0) for o in res),
                        "media": o0["mediaBruta"], "grupo": "Judiciário e controle"})

    # Câmara de Campo Grande
    cg = [o for o in ss.get("orgaos", []) if o["orgao"].startswith("Câmara Municipal")]
    if cg:
        gente = sorted((p for p in ss.get("ranking", []) if p.get("orgaoId") == "camara-cg"), key=lambda p: -p["bruto"])[:20]
        o = cg[0]
        paginas.append({"slug": "camara-campo-grande", "nome": NOMES["camara-cg"], "sigla": "Câmara CG",
                        "html": pagina("camara-campo-grande", NOMES["camara-cg"], "Câmara CG", ["<p class='acoes' style='margin:0 0 18px'><a class='btn prim' href='#funcionarios-estrutura'>Funcionários da estrutura: nome e salário</a></p>", bloco_salarios(o, gente, teto, " Só os 60 maiores salários da folha entram na conta."), bloco_estrutura_cg(), bloco_cargos_cg(), bloco_portal_cg(), bloco_contratos_cg()],
                                       f"Maiores salários da folha de {o['mes']}.", "Portal da Transparência da Câmara Municipal de Campo Grande"),
                        "pessoas": o["pessoas"], "acima": o.get("liquidoAcimaTeto", 0), "media": o["mediaBruta"], "grupo": "Legislativo"})

    # Órgãos do Governo do Estado
    diar = {d["orgao"]: d for d in ((gov.get("diarias") or {}).get("porOrgao") or [])}
    diar_pessoas = (gov.get("diarias") or {}).get("maiores") or []
    escalao = ((gov.get("primeiroEscalao") or {}).get("pessoas")) or []
    nomes_gov = ss.get("siglasGoverno") or {}
    despesas = {" ".join(norm(o["orgao"])): o for o in gov.get("orgaos", [])}
    for o in ss.get("orgaosGoverno", []):
        sigla = o.get("sigla") or o["orgao"].replace("Governo MS — ", "")
        if o["pessoas"] < 20:
            continue
        nome = nomes_gov.get(sigla) or f"{sigla} — Governo do Estado de MS"
        blocos = [bloco_salarios(o, o.get("maiores", []), teto, " A folha do Estado não separa o corte do teto: quando os descontos são altos, parte do bruto foi cortada.")]
        esc = [p for p in escalao if p["orgao"] == sigla and p.get("ativo")]
        if esc:
            blocos.insert(0, "<h2>Primeiro escalão</h2>" + tabela(["Nome", "#Bruto no mês", "#Líquido"], [
                f"<tr><td class='f'>{e(p['nome'])}<small>{e(p['cargo'])}</small></td><td class='num'>{brl(p['bruto'])}</td><td class='num'>{brl(p['liquido'])}</td></tr>" for p in esc]))
        d = diar.get(sigla)
        if d and d["valor"]:
            top = [p for p in diar_pessoas if p["orgao"] == sigla][:10]
            blocos.append(f"<h2>Diárias de viagem</h2><p><strong>{brl(d['valor'])}</strong> em {milhar(d['trechos'])} trechos de viagem pagos em {ANO}.</p>"
                          + (tabela(["Cargo de quem recebeu (sem nome)", "#Trechos", "#Valor"], [f"<tr><td class='f'>{e(p.get('cargo') or '—')}<small>{e(p.get('tipo') or '')}</small></td><td class='num'>{p['trechos']}</td><td class='num'>{brl(p['valor'])}</td></tr>" for p in top]) if top else ""))
        desp = despesas.get(" ".join(norm(nome))) if nome else None
        if desp:
            blocos.append(f"<h2>Despesas</h2><p>{brl(desp['pago'])} pagos em {ANO}, com {brl(desp['empenhado'])} empenhados, segundo o Portal da Transparência do Estado. "
                          f"<a href='/cofre-aberto-ms.html#aba=governo-ms'>Ver no painel →</a></p>")
        sl = "governo-" + slug(sigla)
        paginas.append({"slug": sl, "nome": nome, "sigla": sigla, "pessoas": o["pessoas"], "acima": o.get("liquidoAcimaTeto", 0),
                        "media": o["mediaBruta"], "grupo": "Governo do Estado",
                        "html": pagina(sl, nome, sigla, blocos, f"{milhar(o['pessoas'])} pessoas na folha de {o['mes']}, média bruta de {brl(o['mediaBruta'])}.",
                                       "Portal da Transparência do Estado de MS")})

    PASTA.mkdir(exist_ok=True)
    validos, mudou = set(), 0
    for p in paginas:
        c = PASTA / p["slug"] / "index.html"
        validos.add(c.parent)
        mudou += escreve_se_mudou(c, p["html"])
    for d in PASTA.iterdir():
        if d.is_dir() and d not in validos:
            for f in d.iterdir():
                f.unlink()
            d.rmdir()
    grupos = {}
    for p in paginas:
        grupos.setdefault(p["grupo"], []).append(p)
    corpo_lista = ""
    for g in ("Judiciário e controle", "Legislativo", "Governo do Estado"):
        lst = sorted(grupos.get(g, []), key=lambda p: (-p["acima"], -p["media"]))
        if lst:
            corpo_lista += f"<h2>{e(g)}</h2>" + "<div class='tabela-wrap'><table class='lst'><thead><tr><th>Órgão</th><th class='num'>Pessoas</th><th class='num'>Média bruta</th><th class='num'>Líquido acima do teto</th></tr></thead><tbody>" + "".join(
                f"<tr><td><a href='/orgao/{p['slug']}/'>{e(p['sigla'])}</a><small style='display:block;color:var(--ink-caption);font-size:.74rem'>{e(p['nome'])}</small></td>"
                f"<td class='num'>{milhar(p['pessoas'])}</td><td class='num'>{brl(p['media'])}</td><td class='num'>{milhar(p['acima'])}</td></tr>" for p in lst) + "</tbody></table></div>"
    idx = cabecalho(f"Órgãos públicos de MS — salários e gastos {ANO} | Cofre Aberto MS",
                    f"{len(paginas)} órgãos de MS com remunerações, penduricalhos, diárias e despesas: Judiciário, TCE, Câmara de Campo Grande e secretarias do Estado.",
                    "/orgao/", None, {"@context": "https://schema.org", "@type": "CollectionPage", "name": "Órgãos", "url": SITE + "/orgao/"},
                    tipo="website").replace("</style>", CSS_EXTRA + "</style>", 1) + f"""<p class="breadcrumb"><a href="/">Início</a> / Órgãos</p>
<article><h1>Órgãos</h1><p class="cargo" style="margin-bottom:12px">{len(paginas)} órgãos públicos de MS com salários, quem recebe acima do teto, penduricalhos, diárias e despesas.</p>
{corpo_lista}</article>""" + RODAPE
    escreve_se_mudou(PASTA / "index.html", idx)
    # sitemap.xml: montado só por scripts/gerar_sitemap.py (passo final do robô), a partir de todas as páginas publicadas
    escreve_se_mudou(DADOS / "orgaos_index.json", json.dumps({p["sigla"]: {"url": f"/orgao/{p['slug']}/", "nome": p["nome"]} for p in paginas},
                                                             ensure_ascii=False, separators=(",", ":")))
    print(f"✅ {len(paginas)} páginas de órgãos ({mudou} alteradas) + índice /orgao/")


if __name__ == "__main__":
    main()
