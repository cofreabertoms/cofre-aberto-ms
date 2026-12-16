#!/usr/bin/env python3
"""Cofre Aberto MS — "mapa do site" do rodapé, com os mesmos grupos e cores do menu do painel.

Fonte única: as páginas geradas usam MAPA_HTML no RODAPE; index.html e cofre-aberto-ms.html recebem o mesmo bloco
entre <!--MAPA--> e <!--/MAPA--> (injetar()).

A aba lateral das páginas soltas é montada pelo embutido.js a partir de mapa-site.json (gerado daqui,
gerar_json()), um arquivo único publicado — assim uma mudança de menu vale para todas as páginas sem
reescrever as ~3.100 cópias embutidas no rodapé (15/12/2026: subir as cópias pela API do GitHub estourava
o limite de chamadas). Se o JSON falhar, o embutido.js usa a cópia do rodapé da própria página. As cópias
do rodapé continuam sincronizadas por sincronizar() na coleta diária dentro do Actions.
"""
import json
import re
from pathlib import Path

P = "/cofre-aberto-ms.html#aba="
WHATS = "https://wa.me/5567982095384?text=Ol%C3%A1!%20Vim%20pelo%20Cofre%20Aberto%20MS%20e%20gostaria%20de%20saber%20mais."
GRUPOS = [
    ("Parlamentares", "#3987e5", [("Senado MS", P + "senadores"), ("Dep. Federais MS", P + "deputados"), ("Dep. Estaduais MS", P + "deputados-estaduais"),
                                  ("Câmara CG", P + "camara"), ("Câmaras MS", P + "camaras-ms"), ("Vereadores MS", "/vereadores/"), ("Todas as notas MS", "/todas-as-notas-da-cota-ms/")]),
    ("Executivo", "#199e70", [("Governo MS", P + "governo-ms"), ("Governo MS completo", "/governo-ms/"), ("Agências e estatais", "/agencias-e-estatais/"), ("Prefeitura CG", P + "prefeitura"), ("Prefeitos MS", "/prefeitos/"), ("Contratos CG", P + "contratos-cg"), ("Arrecadação", P + "arrecadacao"), ("Contador da arrecadação", "/contador-da-arrecadacao-ms/")]),
    ("Emendas", "#d95926", [("Emendas Parlamentares", P + "emendas"), ("Emendas Municípios", P + "pg-municipios")]),
    ("Justiça e salários", "#9085e9", [("Judiciário MS", P + "judiciario"), ("Supersalários", P + "supersalarios")]),
    ("Fiscalização", "#c98500", [("Auditoria", P + "auditoria"), ("Conexões", P + "conexoes"), ("Obras atrasadas", P + "obras"), ("Shows", P + "shows"), ("Aluguéis", P + "alugueis"), ("Publicidade", P + "publicidade"), ("ONGs e entidades", P + "entidades"), ("Votos e projetos", P + "votacoes"),
                                 ("Eleições e patrimônio", P + "eleicoes"), ("Evolução", P + "evolucao"), ("Fiscalização do interior", "/fiscalizacao-do-interior-ms/"), ("Alertas de contratos", "/alertas-de-contratos-ms/"),
                                 ("Planos de compras", "/planos-de-compras-ms/"), ("Gastos por tema", "/gastos-por-tema-ms/"),
                                 ("Advocacia e consultoria", "/advocacia-e-consultoria-ms/"), ("Ranking das cidades", "/ranking-das-cidades-ms/"),
                                 ("Receita dos municípios", "/receita-dos-municipios-ms/"), ("Termômetro", "/termometro-da-transparencia/")]),
    ("Brasil", "#2bb3a3", [("Presidência", P + "presidencia"), ("STF", P + "stf"), ("Cartão do presidente", "/cartao-corporativo-presidente/"), ("Salário do STF", "/salario-ministros-stf/")]),
    ("Publicações", "#e0679f", [("Boletim semanal", P + "pg-boletim"), ("Empresas", P + "pg-empresas"), ("Órgãos", P + "pg-orgaos"), ("Perguntas", "/perguntas/")]),
    ("Sobre o projeto", "#7aa2c8", [("Início", "/"), ("Painel", "/cofre-aberto-ms.html"), ("Sobre", P + "sobre"), ("Metodologia e dados", P + "pg-metodologia"), ("Confiabilidade dos Dados", P + "confiabilidade"),
                                    ("Imprensa", "/press.html"), ("Termos de uso", "/termos/"), ("Privacidade e LGPD", "/privacidade/"),
                                    ("Apoie", "APOIE"), ("Contato", "CONTATO")]),
]

# Rodapé: a troca de layout segue a largura do próprio rodapé (container query), não a da tela — nas páginas
# estáticas o conteúdo tem ~850 px mesmo em tela larga. Até 960 px de rodapé: colunas de jornal (3; 2 até 520 px),
# sem buracos entre grupos de alturas diferentes; acima: 8 colunas iguais, uma por grupo (GRUPOS).
CSS = (".mapa-wrap{container-type:inline-size;width:100%;margin-top:24px}"
       ".mapa-site{display:block;width:100%;box-sizing:border-box;columns:3;column-gap:20px;border-top:1px solid var(--border,#2a2a2a);"
       "padding:18px 0 6px;font-size:.74rem;line-height:1.5}"
       ".mapa-site>div{break-inside:avoid;margin-bottom:14px}"
       "@container (max-width:520px){.mapa-site{columns:2;column-gap:16px}.mapa-site li{margin:3px 0}}"
       "@container (min-width:960px){.mapa-site{display:grid;grid-template-columns:repeat(8,minmax(0,1fr));gap:14px 18px;align-items:start}"
       ".mapa-site>div{margin-bottom:0}}"
       ".mapa-site h4{margin:0 0 6px;font-size:.64rem;letter-spacing:.06em;text-transform:uppercase;color:var(--cor);font-weight:700}"
       ".mapa-site ul{list-style:none;margin:0;padding:0}.mapa-site li{margin:2px 0}"
       ".mapa-site a{color:var(--ink-caption,#888);text-decoration:none}.mapa-site a:hover{color:var(--cor);text-decoration:underline}"
       ".mapa-site details,.mapa-site summary{font:inherit;margin:0;padding:0;border:0;background:none}"
       ".mapa-contato summary{cursor:pointer;color:var(--ink-caption,#888);list-style:none}.mapa-contato summary::-webkit-details-marker{display:none}"
       ".mapa-contato summary::after{content:\" ▾\";font-size:.8em}.mapa-contato[open] summary::after{content:\" ▴\"}.mapa-contato summary:hover{color:var(--cor)}"
       ".mapa-contato a{display:block;margin-top:3px;color:#25D366!important;overflow-wrap:anywhere}")

def item(n, u):
    if u == "CONTATO":  # só "Contato"; ao abrir, mostra o WhatsApp
        return (f'<li><details class="mapa-contato"><summary>{n}</summary>'
                f'<a href="{WHATS}" target="_blank" rel="noopener">💬 WhatsApp: (67) 98209-5384</a></details></li>')
    if u == "APOIE":  # escondido até ligar o interruptor em apoie-config.js
        return f'<li class="btn-apoie" style="display:none"><a href="/apoie/">{n}</a></li>'
    return f'<li><a href="{u}">{n}</a></li>'


MAPA_HTML = (f'<style>{CSS}</style><div class="mapa-wrap"><nav class="mapa-site" aria-label="Mapa do site">'
             + "".join(f'<div style="--cor:{cor}"><h4>{g}</h4><ul>' + "".join(item(n, u) for n, u in itens) + "</ul></div>"
                       for g, cor, itens in GRUPOS)
             + "</nav></div>")


def injetar(caminho):
    """Coloca (ou atualiza) o mapa antes do primeiro <footer da página."""
    p = Path(caminho)
    h = p.read_text(encoding="utf-8")
    bloco = f"<!--MAPA-->{MAPA_HTML}<!--/MAPA-->\n  "
    if "<!--MAPA-->" in h:
        novo = re.sub(r"<!--MAPA-->.*?<!--/MAPA-->\n  ", lambda m: bloco, h, count=1, flags=re.S)
    else:
        i = h.index("<footer")
        novo = h[:i] + bloco + h[i:]
    if novo != h:
        p.write_text(novo, encoding="utf-8")
        return True
    return False


_BLOCO = re.compile(r"<style>\.mapa-wrap.*?</nav></div>", re.S)


def sincronizar(raiz):
    """Troca o bloco do mapa embutido em TODAS as páginas pela versão atual da fonte única.

    A aba lateral das páginas soltas é montada pelo embutido.js a partir deste bloco; página
    gerada antes de uma mudança de menu ficava com a lateral antiga (bug de 15/12/2026:
    fiscalização mostrava "Todas as notas da cota" e a capa, "Todas as notas MS").
    Retorna (atualizadas, já iguais, sem mapa)."""
    atualizadas = iguais = sem = 0
    for p in sorted(Path(raiz).rglob("*.html")):
        if ".git" in p.parts:
            continue
        h = p.read_text(encoding="utf-8", errors="ignore")
        m = _BLOCO.search(h)
        if not m:
            sem += 1
            continue
        if m.group(0) == MAPA_HTML:
            iguais += 1
            continue
        p.write_text(h[:m.start()] + MAPA_HTML + h[m.end():], encoding="utf-8")
        atualizadas += 1
    return atualizadas, iguais, sem


def dados_json():
    """Grupos da aba lateral no formato do mapa-site.json (o que o embutido.js consome).

    Mesmo recorte que a lateral sempre teve a partir do rodapé: "Contato" fica fora (no rodapé é um
    <details> com o WhatsApp, nunca entrou na lateral) e "Apoie" vai marcado, para o embutido.js só
    mostrar quando o interruptor de apoie-config.js estiver ligado."""
    grupos = []
    for titulo, cor, itens in GRUPOS:
        lista = []
        for n, u in itens:
            if u == "CONTATO":
                continue
            if u == "APOIE":
                lista.append([n, "/apoie/", "apoie"])
            else:
                lista.append([n, u])
        grupos.append({"titulo": titulo, "cor": cor, "itens": lista})
    return {"grupos": grupos}


def gerar_json(raiz):
    """Grava mapa-site.json na raiz a partir de GRUPOS. Retorna True se mudou."""
    p = Path(raiz) / "mapa-site.json"
    novo = json.dumps(dados_json(), ensure_ascii=False, indent=1) + "\n"
    if p.exists() and p.read_text(encoding="utf-8") == novo:
        return False
    p.write_text(novo, encoding="utf-8")
    return True


if __name__ == "__main__":
    raiz = Path(__file__).parent.parent
    for f in ("index.html", "cofre-aberto-ms.html"):
        print(f, "atualizado" if injetar(raiz / f) else "sem mudança")
    print("mapa-site.json", "atualizado" if gerar_json(raiz) else "sem mudança")
    a, i, s = sincronizar(raiz)
    print(f"mapa sincronizado: {a} páginas atualizadas, {i} já iguais, {s} sem mapa")
