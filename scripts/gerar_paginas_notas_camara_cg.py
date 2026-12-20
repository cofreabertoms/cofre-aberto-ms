#!/usr/bin/env python3
"""Página própria de cada nota da verba dos vereadores de Campo Grande.

/vereador/<slug>/nota/<id>/ — dados da nota e a imagem da página oficial da
prestação de contas onde ela está discriminada (notas-camara-cg/*.webp).
Nota sem origem registrada ou com imagem bloqueada (CPF) ganha a página com
"não verificado" e o motivo, sem inventar documento.
"""
import json, shutil, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gerar_paginas_parlamentares import RODAPE, brl, cabecalho, data_br, e, escreve_se_mudou, limpa_nome  # noqa: E402
from notas_camara_cg import ROOT, anotar_paginas, imagem_da_nota, slug  # noqa: E402

DADOS = ROOT / "dados"
PORTAL = "http://45.225.6.93:8079/transparencia/"


def pagina(v, nota):
    nome = v["nome"]
    fornecedor = limpa_nome(nota.get("fornecedor")) or "fornecedor não verificado"
    url = nota["paginaNota"]
    imagem = imagem_da_nota(nota)
    origem = nota.get("origem") or {}
    titulo = f"Nota de {nome}: {fornecedor} — {brl(nota.get('valor'))} | Cofre Aberto MS"
    descricao = (f"Nota da verba indenizatória de {nome} (vereador de Campo Grande) em "
                 f"{data_br(nota.get('data'))}: {fornecedor}, {brl(nota.get('valor'))}. "
                 "Página oficial da prestação de contas da Câmara.")
    if imagem:
        bloco_imagem = (
            f"<h2>Página oficial da prestação de contas</h2>"
            f"<p>É a página {e(origem.get('pagina'))} do PDF oficial do {e(nota.get('ato') or 'Ato 027/028')} "
            f"onde esta nota está discriminada. O PDF oficial da Câmara traz a discriminação das despesas; "
            f"a nota fiscal digitalizada em si não vem no documento publicado. CPF, quando aparece na página, está tarjado.</p>"
            f"<a href='{imagem}' target='_blank' rel='noopener'>"
            f"<img src='{imagem}' alt='Página oficial da prestação de contas de {e(nome)} com a nota de "
            f"{e(fornecedor)}' loading='lazy' style='width:100%;height:auto;border:1px solid var(--border);"
            f"border-radius:12px;background:#fff'/></a>"
            f"<p style='margin-top:8px'><a href='{imagem}' target='_blank' rel='noopener'>Abrir a página em tamanho maior ↗</a></p>")
    elif origem.get("pagina"):
        bloco_imagem = (
            "<h2>Página oficial da prestação de contas: não verificado</h2>"
            "<p>A imagem da página oficial não está publicada aqui (página ainda não gerada ou com dado "
            "pessoal detectado). A nota está na página "
            f"{e(origem.get('pagina'))} do PDF do {e(nota.get('ato') or 'Ato 027/028')} no portal oficial.</p>")
    else:
        bloco_imagem = (
            "<h2>Página oficial da prestação de contas: não verificado</h2>"
            "<p>Esta nota foi lida antes do registro da origem (PDF e página), então não dá para apontar "
            "a página exata sem inventar. O documento está no portal oficial, em Outros Documentos → "
            f"Verba Indenizatória - {e(nota.get('ato') or 'Ato 027/028')} → {e(nome)}.</p>")
    status = (nota.get("statusLeitura") or {}).get("status")
    status_txt = {"confere": "confere (dois extratores concordam)",
                  "nao_verificado": "não verificado na leitura do PDF"}.get(status, "não verificado")
    linhas = [
        ("Vereador", f"<a href='/vereador/{slug(nome)}/'>{e(nome)}</a>"),
        ("Data", e(data_br(nota.get("data")))),
        ("Fornecedor", e(fornecedor)),
        ("CNPJ", e(nota.get("cnpj") or "não verificado")),
        ("Valor", e(brl(nota.get("valor"))) if nota.get("valor") else "valor ilegível no PDF"),
        ("Documento", e(nota.get("nf") or "não verificado")),
        ("Descrição", e(nota.get("descricao") or "não verificado")),
        ("Ato", e(nota.get("ato") or "não verificado")),
        ("Competência", e(nota.get("competencia") or "não verificado")),
        ("Leitura", e(status_txt)),
    ]
    tabela = "".join(f"<tr><th style='text-align:left'>{k}</th><td>{val}</td></tr>" for k, val in linhas)
    corpo = f"""<p class="breadcrumb"><a href="/">Início</a> / <a href="/vereador/">Vereadores de Campo Grande</a> /
<a href="/vereador/{slug(nome)}/">{e(nome)}</a> / Nota</p>
<article>
<p><a class="btn" href="/vereador/{slug(nome)}/">← Voltar para {e(nome)}</a></p>
<h1 style="margin-top:16px">Nota de {e(nome)}</h1>
<p class="cargo">{e(fornecedor)} · {e(brl(nota.get('valor')))} · {e(data_br(nota.get('data')))}</p>
<div class='tabela-wrap'><table><tbody>{tabela}</tbody></table></div>
{bloco_imagem}
<h2>Fonte oficial</h2>
<p>Portal da Transparência da Câmara Municipal de Campo Grande: Outros Documentos →
Verba Indenizatória - {e(nota.get('ato') or 'Ato 027/028')} → {e(nome)} → PDF.
O portal não oferece link direto ao PDF (abre só dentro da sessão dele), por isso a página
oficial está reproduzida acima, sem chave de acesso.</p>
<p><a class="btn" href="{PORTAL}" target="_blank" rel="noopener">Abrir o portal oficial ↗</a></p>
</article>
"""
    return cabecalho(titulo, descricao, url, imagem, None, tipo="article") + corpo + RODAPE


def main():
    cam = json.loads((DADOS / "camara_municipal.json").read_text(encoding="utf-8"))
    vereadores = anotar_paginas(cam.get("vereadores") or [])
    validas = set()
    geradas = com_imagem = 0
    for v in vereadores:
        for nota in v.get("despesas") or []:
            destino = ROOT / nota["paginaNota"].strip("/") / "index.html"
            validas.add(destino.parent)
            geradas += escreve_se_mudou(destino, pagina(v, nota))
            com_imagem += bool(imagem_da_nota(nota))
    removidas = 0
    for pasta_nota in (ROOT / "vereador").glob("*/nota"):
        for d in pasta_nota.iterdir():
            if d.is_dir() and d not in validas:
                shutil.rmtree(d)
                removidas += 1
    total = sum(len(v.get("despesas") or []) for v in vereadores)
    print(f"páginas de notas CG: {total} notas ({com_imagem} com imagem da página oficial), "
          f"{geradas} alteradas, {removidas} removidas")


if __name__ == "__main__":
    main()
