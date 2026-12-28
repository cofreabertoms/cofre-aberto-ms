#!/usr/bin/env python3
"""Cofre Aberto MS — layout padrão das páginas de político e de órgão (melhorias de layout aprovadas pelo dono em 27/12/2026).

Peças comuns, sempre iguais em todo o site:
  * frase-resumo no topo, gerada dos dados (texto neutro, sem adjetivo) + números principais com comparação com a média do grupo;
  * mesmo modelo de seções, na mesma ordem e com os mesmos nomes (MODELO_POLITICO e MODELO_ORGAO); seção sem dado mostra "não verificado";
  * cores fixas: vermelho = sinal de atenção; cinza com "?" = não verificado (motivo em 1 linha ao tocar/passar o mouse);
    verde = conferido na fonte — nenhuma outra cor com esses significados;
  * avisos longos e metodologia vão para o fim da página, recolhidos ("ver detalhes"); no topo fica só 1 linha curta quando o aviso
    muda a leitura do número (correção datada ou divergência);
  * botão Compartilhar com imagem 1080×1350 pré-gerada no build (sem CPF, sem nome de servidor, sem matrícula).
Piloto: páginas dos 29 vereadores de Campo Grande e hub da Câmara de CG.
"""
import html as _h
import re

# ------------------------------------------------------------------ modelo de seções (documentado no CLAUDE.md)
MODELO_POLITICO = [
    ("resumo", "Resumo"), ("custo", "Salário e custo"), ("equipe", "Equipe do gabinete"), ("gastos", "Gastos do mandato"),
    ("diarias", "Diárias"), ("emendas", "Emendas"), ("atividade", "Atividade"), ("presenca", "Presença e votos"),
    ("patrimonio", "Patrimônio declarado"), ("sinais", "Sinais de atenção"), ("condenacoes", "Condenações ligadas ao cargo"),
    ("honrarias", "Honrarias"), ("fontes", "Fontes, avisos e metodologia")]
MODELO_ORGAO = [
    ("resumo", "Resumo"), ("membros", "Membros"), ("equipe", "Equipe e folha"), ("gastos", "Gastos"), ("diarias", "Diárias"),
    ("emendas", "Emendas"), ("receitas", "Receitas e repasses"), ("atividade", "Atividade"), ("sinais", "Sinais de atenção"),
    ("fontes", "Fontes, avisos e metodologia")]

# ------------------------------------------------------------------ cores fixas (contraste conferido no tema escuro, tests/test_layout_padrao.py)
COR_SINAL, COR_NV, COR_OK = "#ff7a7a", "#a3a9b3", "#4cd68f"
CSS = ("<style>"
       ".frase-resumo{font-size:1.05rem;color:var(--ink);line-height:1.6;margin:10px 0 12px;max-width:760px}"
       ".frase-resumo strong{color:var(--ink)}"
       ".resumo-item .comp{font-size:.74rem;color:var(--ink-soft);margin-top:6px;line-height:1.4}"
       ".kpis-principais{grid-template-columns:repeat(auto-fit,minmax(160px,1fr))}.kpis-principais .resumo-val{font-size:1.2rem;white-space:nowrap}"
       ".resumo-item .comp .st-nv{white-space:normal}"
       # 28/12/2026 (pedido do dono): barra de seções em destaque — painel próprio com título, botões maiores e em negrito
       "nav.secnav,nav.abas{display:flex;flex-wrap:wrap;justify-content:flex-start;gap:8px;position:relative;margin:14px 0 22px;padding:14px 14px 12px;background:var(--surface,#11151f);"
       "border:1px solid rgba(244,200,65,.45);border-radius:14px;box-shadow:0 6px 22px rgba(0,0,0,.28)}"
       "nav.secnav::before,nav.abas::before{content:'Seções desta página';flex:0 0 100%;font-size:.72rem;font-weight:700;letter-spacing:.08em;"
       "text-transform:uppercase;color:#F4C841;margin:0 0 2px 2px}"
       "nav.secnav a,nav.abas a{font-size:.95rem!important;font-weight:700!important;padding:10px 16px!important;border:1.5px solid #3a4258!important;"
       "border-radius:999px!important;background:#1a2030;color:var(--ink)!important;text-decoration:none!important;transition:border-color .15s,background .15s}"
       "nav.secnav a:hover,nav.abas a:hover,nav.secnav a:focus-visible,nav.abas a:focus-visible{border-color:#F4C841!important;background:#232a3d}"
       "nav.abas a.on,nav.secnav a.on{background:#F4C841!important;color:#111!important;border-color:#F4C841!important}"
       "@media(max-width:640px){.secnav,nav.abas{flex-wrap:nowrap!important;overflow-x:auto;-webkit-overflow-scrolling:touch;padding-bottom:4px}"
       ".secnav a,nav.abas a{white-space:nowrap;flex:0 0 auto}nav.secnav,nav.abas{padding:36px 10px 10px}nav.secnav::before,nav.abas::before{content:'Seções desta página · arraste para o lado →';position:absolute;top:11px;left:14px;margin:0}nav.secnav a,nav.abas a{font-size:.86rem!important;padding:8px 13px!important}.kpis-principais .resumo-val{font-size:1.05rem}.frase-resumo{font-size:1rem}}"
       ".aviso-curto{font-size:.8rem;color:var(--ink-soft);margin:0 0 8px;border-left:3px solid var(--border);padding:2px 0 2px 10px}"
       ".aviso-curto a{color:var(--ink-soft);text-decoration:underline}"
       f".st-sinal{{color:{COR_SINAL};font-weight:700}}.st-sinal-borda{{border-left:3px solid {COR_SINAL}!important}}"
       f".st-ok{{color:{COR_OK};font-weight:600;white-space:nowrap}}.st-ok::before{{content:'✓ '}}"
       f".st-nv{{color:{COR_NV};font-style:italic;position:relative;cursor:help;white-space:nowrap;outline:none}}"
       f".st-nv i{{font-style:normal;display:inline-flex;align-items:center;justify-content:center;width:1.15em;height:1.15em;border-radius:50%;"
       f"border:1px solid {COR_NV};font-size:.72em;font-weight:700;margin-right:4px;vertical-align:.08em}}"
       ".st-nv[data-motivo]:hover::after,.st-nv[data-motivo]:focus::after{content:attr(data-motivo);position:absolute;left:0;top:calc(100% + 4px);z-index:20;"
       "background:var(--surface-2);color:var(--ink);border:1px solid var(--border);border-radius:8px;padding:6px 9px;font-size:.76rem;font-style:normal;"
       "line-height:1.4;white-space:normal;width:max-content;max-width:min(320px,80vw);box-shadow:0 6px 18px rgba(0,0,0,.4)}"
       ".legenda-cores{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:.76rem;color:var(--ink-soft);margin:6px 0 14px}"
       ".detalhes-fim>summary{font-size:.92rem;color:var(--ink);font-weight:600;padding:8px 0}"
       ".detalhes-fim .aviso{margin:8px 0}.detalhes-fim .origem{font-size:.68rem;text-transform:uppercase;letter-spacing:.05em;color:var(--ink-caption);margin-top:12px}"
       ".btn.compartilhar{cursor:pointer;font-family:inherit}.comp-alt{display:none;gap:8px;flex-wrap:wrap;margin:8px 0}.comp-alt.on{display:flex}"
       "</style>")
JS_COMPARTILHAR = """<script>
(function(){document.querySelectorAll('.compartilhar').forEach(function(b){b.addEventListener('click',function(){
 var img=b.dataset.img,url=b.dataset.url,txt=b.dataset.texto,alt=document.getElementById(b.dataset.alt);
 function plano(){if(alt)alt.classList.toggle('on');}
 if(navigator.share&&window.fetch&&window.File){fetch(img).then(function(r){return r.blob();}).then(function(bl){
   var f=new File([bl],img.split('/').pop(),{type:bl.type||'image/jpeg'});
   if(navigator.canShare&&navigator.canShare({files:[f]}))return navigator.share({files:[f],text:txt+' '+url});
   return navigator.share({text:txt,url:url});}).catch(function(e){if(!e||e.name!=='AbortError')plano();});}
 else plano();});});})();
</script>"""


def e(t):
    return _h.escape(str(t if t is not None else ""), quote=True)


def brl(v):
    return "R$ " + f"{float(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def nv(motivo, texto="não verificado"):
    """Não verificado: cinza + "?", motivo em 1 linha ao tocar/passar o mouse (title para leitor de tela e toque longo)."""
    m = re.sub(r"\s+", " ", str(motivo or "")).strip() or "A fonte oficial ainda não publica este dado."
    return f"<span class='st-nv' tabindex='0' role='note' data-motivo='{e(m)}' title='{e(m)}'><i aria-hidden='true'>?</i>{e(texto)}</span>"


def ok(texto="conferido na fonte"):
    return f"<span class='st-ok'>{e(texto)}</span>"


def sinal(texto="sinal de atenção"):
    return f"<span class='st-sinal'>⚠ {e(texto)}</span>"


def legenda():
    m = "Campo que a fonte oficial ainda não publica ou que ainda não foi conferido um a um; o motivo aparece ao tocar."
    return f"<div class='legenda-cores' aria-label='Legenda das cores'>{sinal()}<span>{nv(m)}</span>{ok()}</div>"


# ------------------------------------------------------------------ comparação com a média do grupo
def posicao(valor, valores):
    """Posição de cima para baixo (1º = maior valor); empate divide a mesma posição."""
    return 1 + sum(1 for v in valores if v > valor + 1e-9)


def comparacao(valor, valores, grupo):
    """ "Z% acima da média dos N {grupo} · Nº de N" — média simples do mesmo grupo."""
    vals = [float(v) for v in valores if v is not None]
    if not vals or valor is None:
        return nv("Sem o valor de todos do grupo para comparar.", "comparação não verificada")
    media = sum(vals) / len(vals)
    if not media:
        return f"média dos {len(vals)} {grupo}: {brl(0)} · {posicao(valor, vals)}º de {len(vals)}"
    pct = (float(valor) / media - 1) * 100
    if abs(pct) < 0.05:
        rel = f"igual à média dos {len(vals)} {grupo}"
    else:
        rel = f"{str(round(abs(pct), 1)).replace('.', ',')}% {'acima' if pct > 0 else 'abaixo'} da média dos {len(vals)} {grupo}"
    return f"{rel} · {posicao(valor, vals)}º de {len(vals)}"


def ordinal_maior(pos, n):
    return "o maior" if pos == 1 else ("o menor" if pos == n else f"o {pos}º maior")


def frase(html_txt):
    return f"<p class='frase-resumo' data-gerada='dados'>{html_txt}</p>"


def kpis(itens):
    """itens: (valor já formatado, rótulo, comparação em HTML ou '')."""
    return ("<div class='resumo-grid kpis-principais'>" + "".join(
        f"<div class='resumo-item'><div class='resumo-val'>{e(v)}</div><div class='resumo-label'>{e(r)}</div>"
        + (f"<div class='comp'>{c}</div>" if c else "") + "</div>" for v, r, c in itens) + "</div>")


# ------------------------------------------------------------------ avisos para o fim
_AVISO = re.compile(r"<p class=['\"](?:aviso|correcao)['\"][^>]*>.*?</p>", re.S)


def _texto(h):
    return re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def _linha_curta(h, limite=150):
    t = _texto(h)
    if len(t) > limite:
        t = t[:limite].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return t


def recolher(secoes):
    """secoes: lista de (id, titulo, html). Tira os avisos de cada seção e devolve (secoes_sem_avisos, avisos, linhas_curtas).
    No topo fica no máximo 1 linha por tipo que muda a leitura do número: correções datadas (todas juntas) e divergência."""
    avisos, saida, corr, div = [], [], [], []
    for i, t, h in secoes:
        def tira(m):
            k = len(avisos) + 1
            avisos.append((t, f"aviso-{k}", m.group(0)))
            txt = _texto(m.group(0))
            ds = re.findall(r"Correç(?:ão|ões) em (\d\d/\d\d/\d{4})", txt)
            if ds:
                corr.append((ds[0], t, k))
            elif re.search(r"diverg|não verificado na dupla extração", txt, re.I):
                div.append((t, k))
            return ""
        saida.append((i, t, _AVISO.sub(tira, h)))
    curtas = []
    if corr:
        datas = sorted({d for d, _, _ in corr}, key=lambda d: d[6:] + d[3:5] + d[:2])
        onde = list(dict.fromkeys(t for _, t, _ in corr))
        dd = ", ".join(datas[:-1]) + (" e " if len(datas) > 1 else "") + datas[-1]
        curtas.append(f"<p class='aviso-curto'><b>Correção em {e(dd)}</b> ({e(', '.join(onde))}): números ou nomes corrigidos nesta página, "
                      f"com o valor anterior visível. <a href='#aviso-{corr[0][2]}' data-abre-detalhes>ver detalhes</a></p>")
    if div:
        onde = list(dict.fromkeys(t for t, _ in div))
        curtas.append(f"<p class='aviso-curto'><b>Divergência visível</b> ({e(', '.join(onde))}): a soma lida e a da fonte não batem em tudo; "
                      f"nada foi ajustado. <a href='#aviso-{div[0][1]}' data-abre-detalhes>ver detalhes</a></p>")
    return saida, avisos, curtas


def bloco_detalhes(avisos, extra=""):
    if not avisos and not extra:
        return ""
    corpo = "".join(f"<div class='origem'>{e(t)}</div><div id='{i}'>{h}</div>" for t, i, h in avisos)
    return (f"<details class='detalhes-fim' id='detalhes'><summary>Ver detalhes: avisos, conferências e metodologia ({len(avisos)})</summary>"
            f"{corpo}{extra}</details><script>document.querySelectorAll('[data-abre-detalhes]').forEach(function(a){{a.addEventListener('click',"
            "function(){var d=document.getElementById('detalhes');if(d)d.open=true;});});if(/^#aviso-/.test(location.hash)){var d=document.getElementById('detalhes');if(d)d.open=true;}</script>")


# ------------------------------------------------------------------ compartilhar
def botao_compartilhar(img, url, texto, rotulo="Compartilhar", chave="c"):
    alt = f"comp-{re.sub(r'[^a-z0-9-]', '', chave.lower())}"
    zap = "https://wa.me/?text=" + _h.escape(__import__("urllib.parse").parse.quote(f"{texto} {url}"), quote=True)
    return (f"<button type='button' class='btn compartilhar' data-img='{e(img)}' data-url='{e(url)}' data-texto='{e(texto)}' data-alt='{alt}'>"
            f"📤 {e(rotulo)}</button><span class='comp-alt' id='{alt}'><a class='btn' href='{e(img)}' download>Baixar imagem</a>"
            f"<a class='btn zap' href='{zap}' target='_blank' rel='noopener'>WhatsApp</a></span>")
