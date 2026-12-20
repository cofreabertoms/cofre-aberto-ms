#!/usr/bin/env python3
"""Interface comum das páginas de diário oficial (decisão do dono em 17/12/2026):
abas Sinais de atenção | Com valor | Pessoal | Todos, tabela dimensionada com
cabeçalho grudado, rolagem horizontal em cima e embaixo sincronizada e cartão
no celular. Nomeação/exoneração não tem valor no ato; contrato/aditivo/dispensa
sem valor lido fica não verificado, com motivo e link da página oficial."""
import html

PESSOAL = ("nomeacao", "exoneracao")


def e(x):
    return html.escape(str(x or ""), quote=True)


def grupos(a):
    g = []
    if a.get("sinais"):
        g.append("sinais")
    if a.get("valor"):
        g.append("com-valor")
    if a.get("tipo") in PESSOAL:
        g.append("pessoal")
    return " ".join(g)


def contagens(atos):
    return {
        "sinais": sum(1 for a in atos if a.get("sinais")),
        "com-valor": sum(1 for a in atos if a.get("valor")),
        "pessoal": sum(1 for a in atos if a.get("tipo") in PESSOAL),
        "todos": len(atos),
    }


def classe_linha(a):
    return " class='com-sinal'" if a.get("sinais") else ""


def sinais_html(a):
    """Motivo específico de cada sinal, como gravado no dado, em destaque."""
    itens = []
    for s in a.get("sinais") or []:
        motivo = str(s)
        for prefixo in ("sinal de atenção: ", "sinal de atenção - "):
            if motivo.lower().startswith(prefixo):
                motivo = motivo[len(prefixo):]
                break
        itens.append(f"<li>{e(motivo[:1].upper() + motivo[1:])}</li>")
    if not itens:
        return ""
    return ("<div class='sinal-desc'><b>⚠ Sinal de atenção — por quê:</b>"
            f"<ul>{''.join(itens)}</ul></div>")


def valor_html(a, brl):
    if a.get("valor"):
        return brl(a["valor"])
    if a.get("tipo") in PESSOAL:
        return "sem valor no ato"
    return ("não verificado<br><small>motivo: valor não rotulado no extrato coletado · "
            f"<a href='{e(a.get('link'))}' target='_blank' rel='noopener'>ver p. {a.get('pagina')}</a></small>")


def abas_html(atos):
    c = contagens(atos)
    # Aba inicial útil (19/12/2026): sem sinal, abre em Todos, nunca em tabela vazia.
    inicial = "sinais" if c["sinais"] else "todos"
    botoes = "".join(
        f"<button type='button' class='diario-aba{' ativa' if chave == inicial else ''}' "
        f"data-aba='{chave}' aria-pressed='{'true' if chave == inicial else 'false'}'>"
        f"{rotulo} ({c[chave]})</button>"
        for chave, rotulo in [("sinais", "Sinais de atenção"), ("com-valor", "Com valor"),
                              ("pessoal", "Pessoal"), ("todos", "Todos")])
    return f"<div class='diario-abas' role='group' aria-label='Filtrar atos'>{botoes}</div>"


ESTILO = """
<style>
.diario-abas{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
.diario-aba{padding:9px 14px;border:1px solid var(--border);border-radius:999px;background:var(--surface);color:var(--ink);cursor:pointer;font:inherit}
.diario-aba.ativa{background:var(--accent,#f4c841);color:#111;border-color:transparent;font-weight:700}
.diario-rolagem{display:none;overflow-x:auto;overflow-y:hidden;height:18px}
.diario-rolagem>div{height:1px}
.diario-tabela-wrap{overflow-x:auto;scrollbar-width:none}
.diario-tabela-wrap::-webkit-scrollbar{display:none}
table.diario-tabela{min-width:0;width:100%;table-layout:fixed;border-collapse:collapse}
table.diario-tabela th{position:sticky;top:0;z-index:2;background:var(--surface)}
table.diario-tabela th{white-space:nowrap;font-size:.82em}
table.diario-tabela td{overflow-wrap:anywhere;vertical-align:top}
table.diario-tabela td:first-child{white-space:nowrap}
table.diario-tabela td:first-child small{white-space:normal}
table.diario-tabela td.valor{text-align:right;white-space:nowrap}
table.diario-tabela td.valor small{white-space:normal}
table.diario-tabela tr.com-sinal td:first-child{box-shadow:inset 5px 0 0 #d97706}
.sinal-desc{margin-top:8px;padding:8px 10px;border-left:4px solid #d97706;border-radius:6px;background:rgba(217,119,6,.18);white-space:normal}
.sinal-desc ul{margin:4px 0 0;padding-left:18px}
@media (max-width:700px){
 .diario-rolagem{display:none}
 .diario-tabela-wrap{overflow-x:visible}
 table.diario-tabela{min-width:0}
 table.diario-tabela thead{display:none}
 table.diario-tabela tr{display:block;border:1px solid var(--border);border-radius:12px;padding:10px;margin:0 0 12px;background:var(--surface)}
 table.diario-tabela tr.com-sinal{border:2px solid #d97706}
 table.diario-tabela tr.com-sinal td{background:transparent;box-shadow:none}
 table.diario-tabela td{display:block;width:auto!important;padding:4px 0;border:0}
 table.diario-tabela td::before{content:attr(data-rotulo);display:block;font-size:.78em;font-weight:700;opacity:.75;text-transform:uppercase}
 table.diario-tabela td.valor{text-align:left}
}
</style>
"""

SCRIPT = """
<script>
document.querySelectorAll('.diario-wrap').forEach(function(wrap){
 var topo=wrap.querySelector('.diario-rolagem-topo'), baixo=wrap.querySelector('.diario-tabela-wrap'), rodape=wrap.querySelector('.diario-rolagem-baixo');
 var tabela=wrap.querySelector('table.diario-tabela'), aba=(wrap.querySelector('.diario-aba.ativa')||{}).dataset.aba||'todos';
 function largura(){var precisa=tabela.scrollWidth>baixo.clientWidth+1;topo.style.display=precisa?'block':'none';rodape.style.display=precisa?'block':'none';topo.firstElementChild.style.width=tabela.scrollWidth+'px';rodape.firstElementChild.style.width=tabela.scrollWidth+'px';}
 var sincronizando=false;
 [topo,baixo,rodape].forEach(function(origem){
  origem.addEventListener('scroll',function(){
   if(sincronizando)return; sincronizando=true;
   [topo,baixo,rodape].forEach(function(d){if(d!==origem)d.scrollLeft=origem.scrollLeft;});
   requestAnimationFrame(function(){sincronizando=false;});});});
 function filtrar(){
  var q=wrap.querySelector('.diario-busca').value.normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toUpperCase();
  var t=wrap.querySelector('.diario-tipo').value;
  var v=parseFloat(wrap.querySelector('.diario-valor-min').value||'0');
  tabela.querySelectorAll('tbody tr').forEach(function(tr){
   var ok=(aba==='todos'||tr.dataset.grupos.split(' ').indexOf(aba)>-1)
     &&tr.dataset.busca.indexOf(q)>-1&&(!t||tr.dataset.tipo===t)
     &&(parseFloat(tr.dataset.valor)>=v);
   tr.style.display=ok?'':'none';});
  largura();}
 wrap.querySelectorAll('.diario-aba').forEach(function(b){
  b.addEventListener('click',function(){
   aba=b.dataset.aba;
   wrap.querySelectorAll('.diario-aba').forEach(function(x){
    x.classList.toggle('ativa',x===b); x.setAttribute('aria-pressed',x===b?'true':'false');});
   filtrar();});});
 ['.diario-busca','.diario-tipo','.diario-valor-min'].forEach(function(s){
  wrap.querySelector(s).addEventListener('input',filtrar);});
 window.addEventListener('resize',largura);
 filtrar();
});
</script>
"""


def tabela_html(cabecalhos, linhas, larguras=(135, 120, 370, 145, 140, 110)):
    total = sum(larguras) or 1
    cols = "".join(f"<col style='width:{100*w/total:.2f}%'>" for w in larguras)
    ths = "".join(f"<th>{e(c)}</th>" for c in cabecalhos)
    return ("<div class='diario-rolagem diario-rolagem-topo' aria-hidden='true'><div></div></div>"
            "<div class='diario-tabela-wrap'><table class='diario-tabela'>"
            f"<colgroup>{cols}</colgroup><thead><tr>{ths}</tr></thead>"
            f"<tbody>{linhas}</tbody></table></div>"
            "<div class='diario-rolagem diario-rolagem-baixo' aria-hidden='true'><div></div></div>")
