#!/usr/bin/env python3
"""Sinais de alerta (Pente-fino interno) Fase 6: principal, casos aprovados e Como funciona.

Só publica caso aprovado pelo dono. EMP-02 exige verificacaoDocumento
confirmada; placeholder/erro da fonte aparece como problema na fonte /
não verificado, sem afirmar irregularidade. Sem CPF.
"""
import json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from gerar_paginas_temas import ROOT, brl, data_br, e, escreve_se_mudou, kpis, milhar, pagina, pagina_redireciona, resumo

CFG = ROOT / "config"
CASOS = json.loads((CFG / "pente_fino_casos_aprovados.json").read_text(encoding="utf-8"))
TRILHAS = json.loads((CFG / "pente_fino_trilhas.json").read_text(encoding="utf-8"))
ATIVAS = [t for t in TRILHAS["trilhas"] if t["status"] == "ativa"]
POR_COD = {t["codigo"]: t for t in TRILHAS["trilhas"]}
PUBLICAVEIS = [c for c in CASOS["casos"] if c.get("verificacaoDocumento") not in ("pendente", "problema-na-fonte")]
PROBLEMAS = [c for c in CASOS["casos"] if c.get("verificacaoDocumento") == "problema-na-fonte"]

CSS = """<style>.pf-caso{border:1px solid var(--border);border-left:3px solid #f5c842;border-radius:10px;padding:14px 16px;margin:10px 0;background:var(--surface)}.pf-caso h3{margin:0 0 6px}.pf-meta{color:var(--ink-soft);font-size:.88rem}.pf-tag{display:inline-block;border:1px solid var(--border);border-radius:999px;padding:2px 8px;margin:2px 4px 2px 0;font-size:.78rem}.pf-busca{width:100%;box-sizing:border-box;padding:12px;border-radius:10px;border:1px solid var(--border);background:var(--surface);color:var(--ink);margin:12px 0}.pf-fontes{padding-left:20px}.pf-fontes li{margin:8px 0}.pf-fontes span{display:block;color:var(--ink-soft);font-size:.92rem}</style>"""

def tags(c):
    return "".join(f"<span class='pf-tag'>{e(x)} · {e(POR_COD.get(x,{}).get('nome',''))}</span>" for x in c["trilhas"])

def fontes(c):
    itens = []
    for f in c["fontes"]:
        nome = e(f["nome"])
        titulo = f"<a href='{e(f['url'])}' target='_blank' rel='noopener'>{nome} ↗</a>" if f.get("url") else f"<b>{nome} — não verificado</b>"
        itens.append(f"<li>{titulo}<span>{e(f.get('detalhe',''))}</span></li>")
    return "<ul class='pf-fontes'>" + "".join(itens) + "</ul>"

def selo(c):
    if c.get("verificacaoDocumento") == "problema-na-fonte":
        return "<p class='aviso'><b>Problema na fonte / não verificado:</b> o CNPJ publicado pelo portal tem padrão de placeholder ou não foi confirmado no documento de pagamento. Não afirmamos irregularidade da empresa.</p>"
    if "EMP-02" in c["trilhas"]:
        return f"<p class='aviso'><b>CNPJ conferido no documento de pagamento</b> em {data_br(c.get('verificadoEm',''))}: {e(c.get('verificacaoNota',''))}</p>"
    return ""

def caso_url(c): return f"/pente-fino/caso/{c['id']}/"

def principal():
    total = sum(c["pago"] for c in PUBLICAVEIS)
    corpo = CSS + kpis([(str(len(PUBLICAVEIS)), "casos aprovados publicados"), (str(len(PROBLEMAS)), "problema na fonte"), (str(len(ATIVAS)), "trilhas ativas"),
                        (brl(total), "pagos nos casos publicados"), ("18/12/2026", "aprovação dos casos")])
    corpo += ("<p>Sinais de alerta cruza pagamentos de prefeituras e câmaras de Mato Grosso do Sul com Receita Federal, TSE, PNCP e listas de sanções. "
              "<strong>Sinal de atenção não é acusação</strong>: cada caso traz o motivo, a explicação inocente possível, a prova e o link da fonte oficial. "
              "Só entram casos aprovados um a um. <a href='/pente-fino/como-funciona/'>Como funciona</a>.</p>")
    corpo += "<input class='pf-busca' id='pf-busca' type='search' placeholder='Buscar empresa, órgão, cidade ou trilha' aria-label='Buscar casos'>"
    for c in PUBLICAVEIS:
        busca = e(f"{c['empresa']} {c['orgao']} {' '.join(c['trilhas'])}".lower())
        corpo += (f"<section class='pf-caso' data-busca='{busca}'><h3><a href='{caso_url(c)}'>{e(c['empresa'])}</a> × {e(c['orgao'])}</h3>"
                  f"<p class='pf-meta'>{c['pontuacao']} pontos · nível {e(c['nivel'])} · {brl(c['pago'])} em {c['empenhos']} empenho(s) · {data_br(c['inicio'])} a {data_br(c['fim'])}</p>"
                  f"<p>{tags(c)}</p><p>{e(resumo(c['texto'], 360))}</p>{selo(c)}<p><a href='{caso_url(c)}'>Ver caso, prova e fontes →</a></p></section>")
    if PROBLEMAS:
        corpo += "<h2>Problema na fonte / não verificado</h2><p>Estes aprovados não viraram sinal contra empresa: o documento oficial mostra credor público, folha ou encargo com CNPJ placeholder ou de terceiro no portal. Nome do terceiro cruzado não é publicado.</p>"
        for c in PROBLEMAS:
            corpo += f"<section class='pf-caso'><h3>{e(c['orgao'])}</h3><p class='pf-meta'>{brl(c['pago'])} · {c['empenhos']} empenho(s)</p><p><b>Credor no documento:</b> {e(c.get('credorDocumento',''))}. {e(c.get('verificacaoNota',''))}.</p><p>{fontes(c)}</p></section>"
    corpo += "<script>document.getElementById('pf-busca').addEventListener('input',function(){var q=this.value.toLowerCase();document.querySelectorAll('.pf-caso').forEach(function(x){x.style.display=x.dataset.busca.includes(q)?'':'none'})});</script>"
    return pagina("/pente-fino/", "Sinais de alerta nos gastos públicos de MS | Cofre Aberto MS",
                  "Casos aprovados de Sinais de alerta em prefeituras e câmaras de MS, com prova, fonte oficial e explicação inocente possível.",
                  "Sinais de alerta nos gastos públicos de MS", corpo)

def caso(c):
    corpo = CSS + kpis([(f"{c['pontuacao']} pts", f"nível {c['nivel']}"), (brl(c["pago"]), f"pago em {c['empenhos']} empenho(s)"),
                        (e(c["cnpj"]), "CNPJ publicado"), (f"{data_br(c['inicio'])} a {data_br(c['fim'])}", "período dos empenhos")])
    corpo += f"<p><a href='/pente-fino/'>← Todos os casos</a> · <a href='/pente-fino/como-funciona/'>Como funciona</a></p><h2>{e(c['empresa'])} × {e(c['orgao'])}</h2><p>{tags(c)}</p>{selo(c)}"
    corpo += f"<h2>Por que é sinal de atenção</h2><p>{e(c['texto'])}</p>"
    corpo += f"<h2>Prova e fontes oficiais</h2>{fontes(c)}"
    corpo += ("<p class='aviso'><b>Sinal de atenção não é acusação.</b> Se você representa a empresa ou o órgão, pode enviar explicação ou documento pelos "
              "<a href='/metodologia.html#correcoes'>canais de correção</a>; erro confirmado é corrigido com nota datada.</p>")
    return pagina(caso_url(c), f"{c['empresa']} × {c['orgao']}: sinal de atenção | Cofre Aberto MS",
                  resumo(c["texto"], 180), f"{c['empresa']} × {c['orgao']}", corpo, com_cartao=False)

def como():
    corpo = CSS + "<p>Sinais de alerta aponta onde olhar. Não acusa, não substitui órgão de controle e não publica caso sem aprovação um a um.</p>"
    corpo += "<h2>Princípios</h2><ul>" + "".join(f"<li>{e(x)}</li>" for x in TRILHAS["principios"]) + "</ul>"
    corpo += f"<h2>Pontuação</h2><p>{e(TRILHAS['pontuacao']['calculo'])}. Alto a partir de 60 pontos; médio a partir de 30.</p>"
    corpo += "<h2>As 17 trilhas ativas</h2>"
    for t in ATIVAS:
        corpo += (f"<section class='pf-caso'><h3>{e(t['codigo'])} · {e(t['nome'])}</h3><p class='pf-meta'>Peso {t['peso']} · {e(t['ambito'])}</p>"
                  f"<p><b>Cálculo:</b> {e(t['calculo'])}</p><p><b>Fontes:</b> {e('; '.join(t['fontes']))}</p>"
                  f"<p><b>Falsos positivos conhecidos:</b> {e('; '.join(t['falsosPositivosConhecidos']))}</p>"
                  + (f"<p><b>Antes de publicar:</b> {e(t['antesDePublicar'])}</p>" if t.get("antesDePublicar") else "") + "</section>")
    corpo += "<h2>Regras de publicação</h2><ul>" + "".join(f"<li>{e(r['regra'])} ({e(r['decidido'])})</li>" for r in TRILHAS["regrasPublicacao"]) + "</ul>"
    corpo += "<h2>Créditos</h2><ul>" + "".join(f"<li>{e(x)}</li>" for x in TRILHAS["creditos"]) + "</ul>"
    corpo += "<h2>Limitações</h2><p>Portal pode publicar CNPJ errado, inclusive placeholder. Nesses casos o caso fica como problema na fonte / não verificado. TCU/CNJ e itens do PNCP avançam em lotes; ausência de sinal não prova regularidade.</p>"
    return pagina("/pente-fino/como-funciona/", "Como funciona Sinais de alerta | Cofre Aberto MS",
                  "As 17 trilhas ativas, pontuação, fontes, falsos positivos e regras de publicação de Sinais de alerta.",
                  "Como funciona Sinais de alerta", corpo)

def main():
    paginas = {"/pente-fino/": principal(), "/pente-fino/como-funciona/": como()}
    paginas.update({caso_url(c): caso(c) for c in PUBLICAVEIS})
    for url, html in paginas.items():
        html = html.replace("{RELACIONADAS}", "")
        assert not re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", html), f"CPF formatado em {url}"
        escreve_se_mudou(ROOT / url.strip("/") / "index.html", html)
    for velho in ("/auditoria/", "/alertas-de-contratos-ms/"):
        escreve_se_mudou(ROOT / velho.strip("/") / "index.html", pagina_redireciona("/pente-fino/", "Sinais de alerta"))
    print(f"✅ Sinais de alerta: {len(PUBLICAVEIS)} casos, {len(ATIVAS)} trilhas ativas, redirects Auditoria/Alertas")

if __name__ == "__main__":
    main()
