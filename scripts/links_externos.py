#!/usr/bin/env python3
"""Links externos abrem em nova aba; links internos ficam na mesma aba (pedido do dono, 23/12/2026).

- <a href="http(s)://outro-site"> ganha target="_blank" rel="noopener noreferrer" e a classe "ext" (ícone ↗ pequeno),
  menos quando o link já mostra ↗ no texto ou é uma imagem/ícone;
- link interno para PÁGINA (relativo, /..., #... ou cofreabertoms.com.br) perde o target="_blank";
  link interno para ARQUIVO (imagem da nota, PDF, XML, CSV, JSON, ZIP) pode continuar abrindo em nova aba;
- o que está dentro de <script> não é tocado (links montados por JavaScript são tratados no navegador por
  embutido.js e pelo painel, com a mesma regra).

Roda em todas as páginas a cada coleta (chamado por scripts/mapa_site.py) e na montagem do site publicado
(scripts/montar_site.py). Uso: python3 scripts/links_externos.py [pasta ou arquivos...]
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOMINIO = "cofreabertoms.com.br"
ARQUIVO = re.compile(r"\.(webp|png|jpe?g|gif|svg|pdf|xml|csv|json|zip|xlsx?|txt)(\?|#|$)", re.I)
CSS = ('<style id="ext-css">a.ext::after{content:"\\2197";display:inline-block;margin-left:.15em;font-size:.78em;'
       'line-height:1;opacity:.7;text-decoration:none}</style>')
_SCRIPT = re.compile(r"(<script\b.*?</script>)", re.S | re.I)
_ANCORA = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.S | re.I)
_HREF = re.compile(r"""\bhref\s*=\s*(["']?)([^"'\s>]*)\1""", re.I)
_TARGET = re.compile(r"""\s+target\s*=\s*(["']?)[^"'\s>]*\1""", re.I)
_REL = re.compile(r"""\brel\s*=\s*(["'])(.*?)\1|\brel\s*=\s*([^\s>]+)""", re.I)
_CLASSE = re.compile(r"""\bclass\s*=\s*(["'])(.*?)\1""", re.I)


def externo(url):
    return bool(re.match(r"https?://", url, re.I)) and DOMINIO not in url.split("/")[2].lower()


def _ajustar_ancora(m):
    attrs, miolo = m.group(1), m.group(2)
    h = _HREF.search(attrs)
    if not h:
        return m.group(0)
    url = h.group(2)
    if re.match(r"(mailto|tel|javascript|data):", url, re.I) or "${" in url:
        return m.group(0)
    aspas = h.group(1) or '"'
    if externo(url):
        ja_rel = _REL.search(attrs)
        ja_vals = set(((ja_rel.group(2) if ja_rel.group(2) is not None else ja_rel.group(3)) if ja_rel else "").split())
        ja_icone = "↗" in miolo or re.search(r"<(img|svg)\b", miolo, re.I) or not miolo.strip() or \
            (_CLASSE.search(attrs) and "ext" in _CLASSE.search(attrs).group(2).split())
        if re.search(r"""\btarget\s*=\s*(["'])_blank\1""", attrs) and {"noopener", "noreferrer"} <= ja_vals and ja_icone:
            return m.group(0)  # já conforme: não reordena nada (o ajuste roda a cada coleta)
        novo = _TARGET.sub("", attrs)
        rel = _REL.search(novo)
        valores = set((rel.group(2) if rel and rel.group(2) is not None else (rel.group(3) if rel else "")).split())
        valores |= {"noopener", "noreferrer"}
        if rel:
            novo = novo[:rel.start()] + f"rel={aspas}{' '.join(sorted(valores))}{aspas}" + novo[rel.end():]
        else:
            novo += f" rel={aspas}noopener noreferrer{aspas}"
        novo += f" target={aspas}_blank{aspas}"
        icone = "↗" not in miolo and not re.search(r"<(img|svg)\b", miolo, re.I) and miolo.strip() != ""
        if icone:
            c = _CLASSE.search(novo)
            if c:
                if "ext" not in c.group(2).split():
                    novo = novo[:c.start()] + f"class={c.group(1)}{c.group(2)} ext{c.group(1)}" + novo[c.end():]
            else:
                novo += f" class={aspas}ext{aspas}"
        return f"<a{novo}>{miolo}</a>"
    # interno: página na mesma aba; arquivo pode abrir em nova aba
    if _TARGET.search(attrs) and not ARQUIVO.search(url):
        return f"<a{_TARGET.sub('', attrs)}>{miolo}</a>"
    return m.group(0)


def ajustar(html):
    partes = _SCRIPT.split(html)
    for i in range(0, len(partes), 2):   # índices pares: fora de <script>
        partes[i] = _ANCORA.sub(_ajustar_ancora, partes[i])
    novo = "".join(partes)
    if 'class="ext' in novo or "class='ext" in novo or ' ext"' in novo or " ext'" in novo:
        if 'id="ext-css"' not in novo:
            i = novo.lower().find("</head>")
            if i >= 0:
                novo = novo[:i] + CSS + novo[i:]
    return novo


def processar(alvos):
    mudadas = 0
    for alvo in alvos:
        p = Path(alvo)
        arquivos = [p] if p.is_file() else sorted(x for x in p.rglob("*.html") if ".git" not in x.parts)
        for f in arquivos:
            h = f.read_text(encoding="utf-8", errors="ignore")
            n = ajustar(h)
            if n != h:
                f.write_text(n, encoding="utf-8")
                mudadas += 1
    return mudadas


def processar_publicado(raiz=ROOT):
    """Só o que vai para o ar (lista de .github/site.txt)."""
    raiz = Path(raiz)
    itens = [l.strip() for l in (raiz / ".github" / "site.txt").read_text(encoding="utf-8").splitlines()
             if l.strip() and not l.lstrip().startswith("#")]
    return processar([raiz / i for i in itens if (raiz / i).exists() and (i.endswith(".html") or (raiz / i).is_dir())])


if __name__ == "__main__":
    if not sys.argv[1:]:
        print(f"✅ links externos em nova aba: {processar_publicado()} página(s) ajustada(s)")
        sys.exit(0)
    alvos = sys.argv[1:]
    print(f"✅ links externos em nova aba: {processar(alvos)} página(s) ajustada(s)")
