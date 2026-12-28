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
EMAIL = "cofreabertoms@gmail.com"  # contato público do projeto (autorizado pelo dono via WhatsApp em 20/12/2026 às 18h58)
GRUPOS = [
    ("Parlamentares", "#3987e5", [("Senado MS", P + "senadores"), ("Dep. Federais MS", P + "deputados"), ("Dep. Estaduais MS", P + "deputados-estaduais"), ("Assembleia (ALEMS)", P + "assembleia"),
                                  ("Câmara CG", "/camara-municipal/campo-grande/"), ("Atividade vereadores CG", "/camara-municipal/campo-grande/#vereadores"), ("Câmaras MS", P + "camaras-ms"), ("Vereadores MS", "/vereadores/"), ("Todas as notas MS", "/todas-as-notas-da-cota-ms/")]),
    ("Executivo", "#199e70", [("Governo MS", P + "governo-ms"), ("Governo MS completo", "/governo-ms/"), ("Agências e estatais", "/agencias-e-estatais/"), ("Prefeitura CG", P + "prefeitura"), ("Prefeituras MS", "/prefeitura-municipal/"), ("Primeiro escalão prefeituras", "/primeiro-escalao-prefeituras/"), ("Contratos CG", P + "contratos-cg"), ("Arrecadação", P + "arrecadacao"), ("Contador da arrecadação", "/contador-da-arrecadacao-ms/")]),
    ("Emendas", "#d95926", [("Emendas Parlamentares", P + "emendas"), ("Emendas Municípios", P + "pg-municipios"), ("Emendas vereadores CG", "/emendas-vereadores-campo-grande/"), ("Emendas vereadores interior", "/emendas-vereadores-interior/")]),
    ("Justiça e salários", "#9085e9", [("Judiciário MS", P + "judiciario"), ("Supersalários", P + "supersalarios")]),
    ("Fiscalização", "#c98500", [("Sinais de alerta", "/pente-fino/"), ("Conexões", P + "conexoes"), ("Obras atrasadas", P + "obras"), ("Shows", P + "shows"), ("Aluguéis", P + "alugueis"), ("Publicidade", P + "publicidade"), ("ONGs e entidades", P + "entidades"), ("Votos e projetos", P + "votacoes"),
                                 ("Eleições e patrimônio", P + "eleicoes"), ("Evolução", P + "evolucao"), ("Fiscalização do interior", "/fiscalizacao-do-interior-ms/"),
                                 ("Planos de compras", "/planos-de-compras-ms/"), ("Gastos por tema", "/gastos-por-tema-ms/"),
                                 ("Advocacia e consultoria", "/advocacia-e-consultoria-ms/"), ("Ranking das cidades", "/ranking-das-cidades-ms/"),
                                 ("Receita dos municípios", "/receita-dos-municipios-ms/"), ("Termômetro", "/termometro-da-transparencia/"), ("Diário Oficial CG", "/diario-oficial-campo-grande/"), ("Diário Municípios MS", "/diario-oficial-assomasul/"), ("Diário do Estado MS", "/diario-oficial-estado-ms/"), ("Diário da ALEMS", "/diario-oficial-alems/")]),
    ("Brasil", "#2bb3a3", [("Presidência", P + "presidencia"), ("STF", P + "stf"), ("Cartão do presidente", "/cartao-corporativo-presidente/")]),
    ("Publicações", "#e0679f", [("Boletim semanal", P + "pg-boletim"), ("Empresas", P + "pg-empresas"), ("Órgãos", P + "pg-orgaos"), ("Perguntas", "/perguntas/")]),
    ("Sobre o projeto", "#7aa2c8", [("Início", "/"), ("Painel", "/cofre-aberto-ms.html"), ("Sobre", P + "sobre"), ("Metodologia e dados", P + "pg-metodologia"), ("Confiabilidade dos Dados", P + "confiabilidade"),
                                    ("Imprensa", "/press.html"), ("Termos de uso", "/termos/"), ("Privacidade e LGPD", "/privacidade/"),
                                    ("Apoie", "APOIE"), ("Contato", "CONTATO")]),
]

# Ícones do menu do painel (foto certa de 15/12/2026): o mesmo desenho ao lado de cada item
# em TODAS as páginas. Extraídos da lateral de cofre-aberto-ms.html; item novo sem ícone aqui
# entra com o genérico do embutido.js — o teste do menu cobra ícone para todo item do painel.
ICONES = {
    "Home": "<path d=\"M3 11 12 4l9 7\"/><path d=\"M5 10v10h14V10\"/>",
    "Apoie": "<path fill=\"#e11d2e\" d=\"M12 21.6 10.3 20C4.2 14.5 0 10.7 0 6.1 0 2.7 2.7 0 6.1 0c1.9 0 3.8.9 5 2.3C12.1.9 14 0 15.9 0 19.3 0 22 2.7 22 6.1c0 4.6-4.2 8.4-10.3 13.9z\" transform=\"translate(1 0)\"/>",
    "Panorama": "<path d=\"M4 20V10M10 20V4M16 20v-7M22 20H2\"/>",
    "Senado MS": "<path d=\"M3 21h18M5 21V10l7-5 7 5v11M9 21v-6h6v6\"/>",
    "Dep. Federais MS": "<path d=\"M3 21h18M5 21V10l7-5 7 5v11M9 21v-6h6v6\"/>",
    "Dep. Estaduais MS": "<path d=\"M3 21h18M5 21V10l7-5 7 5v11M9 21v-6h6v6\"/>",
    "Assembleia (ALEMS)": "<path d=\"M3 21h18M4 10h16M12 3l8 5H4z\"/><path d=\"M6 10v8M10 10v8M14 10v8M18 10v8\"/>",
    "Atividade vereadores CG": "<rect x=\"4\" y=\"4\" width=\"16\" height=\"16\" rx=\"2\"/><path d=\"m8 12 3 3 5-6\"/>",
    "Câmara CG": "<path d=\"M3 21h18M5 21V10l7-5 7 5v11M9 21v-6h6v6\"/>",
    "Câmaras MS": "<path d=\"M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z\"/><circle cx=\"12\" cy=\"10\" r=\"2.5\"/>",
    "Vereadores MS": "<path d=\"M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2\"/><circle cx=\"9\" cy=\"7\" r=\"4\"/><path d=\"M22 21v-2a4 4 0 0 0-3-3.87\"/><path d=\"M16 3.13a4 4 0 0 1 0 7.75\"/>",
    "Todas as notas MS": "<path d=\"M5 3h14v18l-2-1.5L15 21l-2-1.5L11 21l-2-1.5L7 21l-2-1.5z\"/><path d=\"M9 8h6M9 12h6\"/>",
    "Governo MS": "<rect x=\"4\" y=\"3\" width=\"16\" height=\"18\" rx=\"2\"/><path d=\"M8 7h8M8 11h8M8 15h5\"/>",
    "Governo MS completo": "<rect x=\"4\" y=\"3\" width=\"16\" height=\"18\" rx=\"2\"/><path d=\"M8 7h2M8 11h2M8 15h2M14 7h2M14 11h2M14 15h2\"/>",
    "Agências e estatais": "<path d=\"M3 21h18\"/><path d=\"M5 21V10l7-5 7 5v11\"/><path d=\"M9 21v-6h6v6\"/>",
    "Prefeitura CG": "<rect x=\"4\" y=\"3\" width=\"16\" height=\"18\" rx=\"2\"/><path d=\"M8 7h8M8 11h8M8 15h5\"/>",
    "Primeiro escalão prefeituras": "<circle cx=\"12\" cy=\"8\" r=\"4\"/><path d=\"M4 21v-1a8 8 0 0 1 16 0v1\"/>",
    "Prefeituras MS": "<path d=\"M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2\"/><circle cx=\"9\" cy=\"7\" r=\"4\"/><path d=\"M22 21v-2a4 4 0 0 0-3-3.87\"/><path d=\"M16 3.13a4 4 0 0 1 0 7.75\"/>",
    "Contratos CG": "<path d=\"M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z\"/><path d=\"M14 3v6h6\"/>",
    "Arrecadação": "<circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M15 9.5c-.5-1-1.6-1.5-3-1.5-1.7 0-3 .8-3 2s1.3 1.7 3 2 3 .8 3 2-1.3 2-3 2c-1.4 0-2.5-.5-3-1.5M12 6v2M12 16v2\"/>",
    "Contador da arrecadação": "<circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M12 7v5l3 3\"/>",
    "Emendas vereadores CG": "<path d=\"M4 12h16M14 6l6 6-6 6\"/>",
    "Emendas vereadores interior": "<path d=\"M4 12h16M14 6l6 6-6 6\"/>",
    "Emendas Parlamentares": "<path d=\"M4 12h16M14 6l6 6-6 6\"/>",
    "Emendas Municípios": "<path d=\"M9 4 3 6v14l6-2 6 2 6-2V4l-6 2z\"/><path d=\"M9 4v14M15 6v14\"/>",
    "Judiciário MS": "<path d=\"M12 3v18M5 7h14M7 7l-3 7h6zM17 7l-3 7h6z\"/>",
    "Supersalários": "<circle cx=\"12\" cy=\"8\" r=\"4\"/><path d=\"M4 21c0-4 3.6-7 8-7s8 3 8 7\"/>",
    "Sinais de alerta": "<path d=\"M9 12l2 2 4-4\"/><path d=\"M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z\"/>",
    "Conexões": "<circle cx=\"6\" cy=\"6\" r=\"2.5\"/><circle cx=\"18\" cy=\"8\" r=\"2.5\"/><circle cx=\"10\" cy=\"18\" r=\"2.5\"/><path d=\"M8.2 7.2 15.6 7.6M7 8.3l2.2 7.4M16.6 10l-4.7 6.2\"/>",
    "Obras atrasadas": "<path d=\"M2 20h20M4 20V9l5-3v14M13 20V4l7 4v12\"/>",
    "Shows": "<path d=\"M9 18V5l11-2v13\"/><circle cx=\"6.5\" cy=\"18\" r=\"2.5\"/><circle cx=\"17.5\" cy=\"16\" r=\"2.5\"/>",
    "Aluguéis": "<circle cx=\"8\" cy=\"15\" r=\"4\"/><path d=\"m11 12 9-9M17 6l3 3M14 9l2 2\"/>",
    "Publicidade": "<path d=\"M3 11v2a1 1 0 0 0 1 1h3l6 4V6L7 10H4a1 1 0 0 0-1 1z\"/><path d=\"M17 9a4 4 0 0 1 0 6\"/>",
    "ONGs e entidades": "<circle cx=\"9\" cy=\"8\" r=\"3.5\"/><path d=\"M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6\"/><path d=\"M16 4.5a3.5 3.5 0 0 1 0 7M18.5 14.5c1.8.8 3 2.7 3 5.5\"/>",
    "Votos e projetos": "<rect x=\"4\" y=\"4\" width=\"16\" height=\"16\" rx=\"2\"/><path d=\"m8 12 3 3 5-6\"/>",
    "Eleições e patrimônio": "<path d=\"M4 10h16v10H4z\"/><path d=\"M8 10V4h8v6M10 7h4\"/>",
    "Evolução": "<path d=\"M3 17l6-6 4 4 8-8\"/><path d=\"M15 7h6v6\"/>",
    "Fiscalização do interior": "<path d=\"M8 6h13M8 12h13M8 18h13M3.5 6h.5M3.5 12h.5M3.5 18h.5\"/>",
    "Alertas de contratos": "<path d=\"M12 3 2 20h20z\"/><path d=\"M12 10v4M12 17.5v.5\"/>",
    "Planos de compras": "<path d=\"M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z\"/><path d=\"M14 3v6h6M9 13h6M9 17h6\"/>",
    "Gastos por tema": "<path d=\"M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z\"/>",
    "Advocacia e consultoria": "<path d=\"M12 3v18M5 7h14M7 7l-3 7h6zM17 7l-3 7h6zM8 21h8\"/>",
    "Ranking das cidades": "<path d=\"M4 20V10M10 20V4M16 20v-7M22 20H2\"/>",
    "Receita dos municípios": "<circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M12 7v10M15 9.5c-.6-1-1.7-1.5-3-1.5-1.7 0-3 .9-3 2.2 0 3 6 1.6 6 4 0 1.3-1.3 2.3-3 2.3-1.3 0-2.4-.6-3-1.6\"/>",
    "Diário Oficial CG": "<path d=\"M4 5h13v14H6a2 2 0 0 1-2-2z\"/><path d=\"M17 8h3v9a2 2 0 0 1-2 2M8 9h5M8 13h5M8 17h3\"/>",
    "Diário Municípios MS": "<path d=\"M4 5h13v14H6a2 2 0 0 1-2-2z\"/><path d=\"M8 9h5M8 13h5M8 17h3M17 8h3v9a2 2 0 0 1-2 2\"/>",
    "Diário do Estado MS": "<path d=\"M4 5h13v14H6a2 2 0 0 1-2-2z\"/><circle cx=\"11\" cy=\"11\" r=\"3\"/><path d=\"M17 8h3v9a2 2 0 0 1-2 2\"/>",
    "Diário da ALEMS": "<path d=\"M4 5h13v14H6a2 2 0 0 1-2-2z\"/><path d=\"M8 9h5M8 13h5M8 17h3M17 8h3v9a2 2 0 0 1-2 2\"/>",
    "Termômetro": "<path d=\"M10 4a2 2 0 0 1 4 0v9.3a4.5 4.5 0 1 1-4 0z\"/><path d=\"M12 9v7\"/>",
    "Presidência": "<path d=\"M5 21V4\"/><path d=\"M5 4h11l-2 4 2 4H5\"/>",
    "STF": "<path d=\"M3 21h18M4 10h16M12 3l8 5H4z\"/><path d=\"M6 10v8M10 10v8M14 10v8M18 10v8\"/>",
    "Cartão do presidente": "<rect x=\"3\" y=\"6\" width=\"18\" height=\"13\" rx=\"2\"/><path d=\"M3 10h18M7 15h4\"/>",
    "Boletim semanal": "<path d=\"M4 5h13v14H6a2 2 0 0 1-2-2z\"/><path d=\"M17 8h3v9a2 2 0 0 1-2 2M8 9h5M8 13h5\"/>",
    "Empresas": "<rect x=\"3\" y=\"7\" width=\"18\" height=\"13\" rx=\"2\"/><path d=\"M8 7V5a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2M3 13h18\"/>",
    "Órgãos": "<path d=\"M4 21V6l8-3 8 3v15\"/><path d=\"M9 9h1M14 9h1M9 13h1M14 13h1M10 21v-4h4v4\"/>",
    "Perguntas": "<circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M9.5 9.5A2.5 2.5 0 1 1 12 12v1M12 16.5v.5\"/>",
    "Sobre": "<circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M12 11v5M12 8h.01\"/>",
    "Metodologia e dados": "<path d=\"M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z\"/><path d=\"M8 7h7\"/>",
    "Confiabilidade dos Dados": "<path d=\"M12 3l2.4 1.6 2.9-.2 1 2.7 2.3 1.8-.9 2.7.9 2.7-2.3 1.8-1 2.7-2.9-.2L12 21l-2.4-1.6-2.9.2-1-2.7-2.3-1.8.9-2.7-.9-2.7 2.3-1.8 1-2.7 2.9.2z\"/><path d=\"m9 12 2 2 4-4\"/>"
}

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
       ".mapa-contato a{display:block;margin-top:3px;color:#25D366!important;overflow-wrap:anywhere}"
       ".mapa-contato a.mapa-email{color:#F4C841!important}")

def item(n, u):
    if u == "CONTATO":  # só "Contato"; ao abrir, mostra WhatsApp e e-mail clicáveis
        return (f'<li><details class="mapa-contato"><summary>{n}</summary>'
                f'<a href="{WHATS}" target="_blank" rel="noopener">💬 WhatsApp: (67) 98209-5384</a>'
                f'<a class="mapa-email" href="mailto:{EMAIL}">✉️ E-mail: {EMAIL}</a></details></li>')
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
    """Menu lateral no formato do mapa-site.json (o que o embutido.js consome).

    Idêntico ao menu do painel (15/12/2026, foto certa de Fabricio): topo com
    Home, Apoie (coração, caixa dourada; só aparece com o interruptor de
    apoie-config.js ligado) e Panorama, título "Mato Grosso do Sul", grupos
    coloridos e ícone ao lado de cada item. O rodapé (MAPA_HTML) mantém o
    recorte maior (Início, Painel, Imprensa, Termos, Privacidade, Contato);
    na lateral valem só os itens do painel."""
    topo = [["Home", "/", ICONES["Home"]],
            ["Apoie", "/apoie/", ICONES["Apoie"], "apoie"],
            ["Panorama", P + "panorama", ICONES["Panorama"]]]
    fora_da_lateral = {"CONTATO", "APOIE", "/", "/cofre-aberto-ms.html",
                       "/press.html", "/termos/", "/privacidade/"}
    grupos = []
    for titulo, cor, itens in GRUPOS:
        lista = [[n, u, ICONES.get(n, "")] for n, u in itens if u not in fora_da_lateral]
        grupos.append({"titulo": titulo, "cor": cor, "itens": lista})
    return {"topo": topo, "grupos": grupos}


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
    # 23/12/2026: links externos em nova aba e internos na mesma aba, em todas as páginas publicadas
    import links_externos
    print(f"links externos em nova aba: {links_externos.processar_publicado(raiz)} página(s) ajustada(s)")
