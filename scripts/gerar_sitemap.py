#!/usr/bin/env python3
"""
Cofre Aberto MS — sitemap.xml montado a partir de TODAS as páginas publicadas (fonte única, desde 02/12/2026).

Roda como passo final de qualquer workflow que gera páginas (coleta diária, releitura da Câmara CG e outros),
depois de todos os geradores e antes do commit. Nenhum outro script escreve o sitemap: antes, cada gerador
acrescentava as suas páginas e o gerador dos parlamentares reescrevia o arquivo do zero; quando só ele rodava
(releitura da Câmara CG) o sitemap ficava com ~150 endereços.

O que entra: toda página .html que vai para o ar (.github/site.txt), lida do disco (inclui as recém-geradas).
O que fica fora: página com <meta name="robots" content="noindex"> ou com redirecionamento (<meta http-equiv="refresh">),
as pastas de dados e imagens e a /apoie/ enquanto o interruptor de apoie-config.js estiver desligado. Prioridade e frequência por seção (as mesmas de antes).
lastmod: hoje para a página nova ou que mudou desde o último commit; senão, a data que já estava no sitemap.

Também grava dados/sitemap_resumo.json (total e endereços que saíram, com o motivo), lido pelo teste do site.
Uso: python3 scripts/gerar_sitemap.py
"""

import sys as _sys_cg, pathlib as _pl_cg  # noqa: E401
_sys_cg.path.insert(0, str(_pl_cg.Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg, agora as _agora_cg, agora_local as _agora_local_cg  # noqa: E402,F401 — datas em Campo Grande
import json, re, subprocess
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://cofreabertoms.com.br"
SAIDA = ROOT / "sitemap.xml"
RESUMO = ROOT / "dados" / "sitemap_resumo.json"
HOJE = _hoje_cg().isoformat()
FORA = {"dados", "cartoes", "fotos", "fonts", "vendor", "instagram", "capa", ".well-known"}  # pastas sem páginas para buscadores
NOINDEX = re.compile(r"<meta[^>]+name=[\"']robots[\"'][^>]+content=[\"'][^\"']*noindex", re.I)
REFRESH = re.compile(r"<meta[^>]+http-equiv=[\"']refresh[\"']", re.I)

# (prefixo do caminho, frequência, prioridade) — a primeira regra que casa vale
FIXAS = {"/": ("daily", "1.0"), "/cofre-aberto-ms.html": ("daily", "0.9"), "/metodologia.html": ("weekly", "0.7"), "/press.html": ("monthly", "0.5"),
         "/camara-municipal/campo-grande/": ("daily", "0.8"), "/deputados-estaduais-ms.html": ("daily", "0.8"), "/senadores-ms.html": ("daily", "0.8")}
SECOES = [("/empresa/", "weekly", "0.5"), ("/orgao/", "weekly", "0.6"), ("/municipio/", "weekly", "0.6"), ("/camara-municipal/", "weekly", "0.5"), ("/prefeitura-municipal/", "weekly", "0.5"),
          ("/cache/", "weekly", "0.6"), ("/boletim/", "weekly", "0.6"), ("/confiabilidade/", "daily", "0.4"), ("/perguntas/", "daily", "0.8"),
          ("/vereador/", "daily", "0.7"), ("/servidor/", "weekly", "0.6"), ("/servidores/", "daily", "0.7"), ("/prefeito/", "weekly", "0.6"), ("/deputado-estadual/", "daily", "0.7"), ("/deputado-federal/", "daily", "0.7"), ("/senador/", "daily", "0.5")]
INDICES = {"/empresa/": ("daily", "0.7"), "/boletim/": ("daily", "0.7"), "/vereador/": ("daily", "0.8"), "/deputado-estadual/": ("daily", "0.8"),
           "/deputado-federal/": ("daily", "0.8"), "/senador/": ("daily", "0.8")}


def itens_publicados():
    lst = ROOT / ".github" / "site.txt"
    return [l.strip() for l in lst.read_text(encoding="utf-8").splitlines() if l.strip() and not l.lstrip().startswith("#")]


def paginas():
    """(url, arquivo) de cada .html publicado, lido do disco."""
    out = []
    for item in itens_publicados():
        if item.split("/")[0] in FORA:
            continue
        p = ROOT / item
        arqs = [p] if p.is_file() else sorted(p.rglob("*.html")) if p.is_dir() else []
        for a in arqs:
            if a.suffix != ".html" or any(parte in FORA for parte in a.relative_to(ROOT).parts[:-1]):
                continue
            rel = a.relative_to(ROOT).as_posix()
            url = "/" if rel == "index.html" else ("/" + rel[: -len("index.html")] if rel.endswith("/index.html") else "/" + rel)
            out.append((url, a))
    return out


def senadores_ms():
    """Páginas de senador de MS têm prioridade maior que as dos outros estados."""
    try:
        idx = json.load(open(ROOT / "dados" / "paginas_index.json", encoding="utf-8"))
        nomes = {s.get("nome") for s in json.load(open(ROOT / "dados" / "senadores_ms.json", encoding="utf-8")).get("senadores") or []}
        return {u for k, u in idx.items() if k.startswith("senador|") and k.split("|", 1)[1] in nomes}
    except Exception:
        return set()


def apoie_ligado():
    try:
        return bool(re.search(r"apoie:\s*true", (ROOT / "apoie-config.js").read_text(encoding="utf-8")))
    except Exception:
        return False


def regra(url, sen_ms):
    if url in FIXAS:
        return FIXAS[url]
    if url in INDICES:
        return INDICES[url]
    if url in sen_ms:
        return ("daily", "0.7")
    for pre, f, p in SECOES:
        if url.startswith(pre):
            return (f, p)
    return ("daily", "0.8")  # páginas de tema e institucionais na raiz (/governo-ms/, /termos/, ...)


def mudados():
    """Arquivos alterados ou novos em relação ao último commit (lastmod de hoje)."""
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "-uall", "--", "."], capture_output=True, text=True, check=True).stdout
        return {l[3:].strip().strip('"') for l in out.splitlines() if l}
    except Exception:
        return None  # sem git: tudo com a data de hoje


def anterior():
    try:
        t = SAIDA.read_text(encoding="utf-8")
    except Exception:
        return {}
    return {u: m for u, m in re.findall(r"<loc>" + re.escape(SITE) + r"([^<]*)</loc>(?:<lastmod>([^<]*)</lastmod>)?", t)}


def main():
    ant, mud, sen_ms = anterior(), mudados(), senadores_ms()
    entram, fora = [], {}
    for url, arq in paginas():
        h = arq.read_text(encoding="utf-8", errors="ignore")[:20000]
        if NOINDEX.search(h):
            fora[url] = "noindex"
            continue
        if REFRESH.search(h):
            fora[url] = "redirecionamento"
            continue
        if url == "/apoie/" and not apoie_ligado():
            fora[url] = "Apoie desligado (apoie-config.js)"
            continue
        rel = arq.relative_to(ROOT).as_posix()
        lastmod = HOJE if (mud is None or rel in mud or not ant.get(url)) else ant[url]
        entram.append((url, lastmod) + regra(url, sen_ms))
    # páginas leves de fornecedor (geradas na publicação, fora do repositório): lastmod = data de entrada na lista
    try:
        from gerar_fornecedores_leves import urls_leves
        ja = {e[0] for e in entram}
        for url, desde in urls_leves():
            if url not in ja:
                entram.append((url, ant.get(url) or desde) + regra(url, sen_ms))
    except FileNotFoundError:
        pass
    ordem = lambda e: (0 if e[0] in FIXAS else 1, e[0])
    entram.sort(key=ordem)
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
           + "\n".join(f"  <url><loc>{SITE}{u}</loc><lastmod>{m}</lastmod><changefreq>{f}</changefreq><priority>{p}</priority></url>" for u, m, f, p in entram)
           + "\n</urlset>\n")
    urls = {e[0] for e in entram}
    saiu = sorted(set(ant) - urls)
    existentes = {u for u, _ in paginas()} | urls

    motivo = {u: fora.get(u) or ("arquivo removido" if u not in existentes else "sem motivo") for u in saiu}
    if not SAIDA.exists() or SAIDA.read_text(encoding="utf-8") != xml:
        SAIDA.write_text(xml, encoding="utf-8")
    resumo = {"total": len(entram), "anterior": len(ant), "foraDoSitemap": {"noindex": sum(1 for v in fora.values() if v == "noindex"),
              "redirecionamento": sum(1 for v in fora.values() if v == "redirecionamento")},
              "sairam": [{"url": u, "motivo": motivo[u]} for u in saiu][:500]}
    RESUMO.write_text(json.dumps(resumo, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✅ sitemap.xml — {len(entram)} endereços (antes {len(ant)}; fora: {resumo['foraDoSitemap']}; saíram {len(saiu)})")


if __name__ == "__main__":
    main()
