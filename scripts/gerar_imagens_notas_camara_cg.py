#!/usr/bin/env python3
"""Gera a imagem pública da página oficial de cada nota da Câmara CG.

Fonte: os PDFs de prestação de contas (Atos 027/028) do portal oficial, os
mesmos que o coletor baixa para pdfs_camara_cg/ (fora do Git). Para cada
página citada em origem.pdf/origem.pagina das notas publicadas, renderiza só
aquela página em WebP leve em notas-camara-cg/.

Limites honestos:
- a página mostrada é a discriminação da despesa na prestação de contas; o
  PDF oficial não traz a nota fiscal digitalizada em si;
- CPF detectado na camada de texto é tarjado na imagem (retângulo sobre o
  número, localizado pelas coordenadas da palavra); se não der para localizar
  e tarjar, a página NÃO vira imagem pública e fica registrada como bloqueada
  no manifesto, com "não verificado" e o motivo na página da nota;
- sem chave/sessão do portal em nenhum arquivo público.

Uso: python3 scripts/gerar_imagens_notas_camara_cg.py [--force]
"""
import hashlib, json, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from notas_camara_cg import PASTA_IMAGENS, ROOT, slug  # noqa: E402

DADOS = ROOT / "dados"
PASTA_PDFS = ROOT / "pdfs_camara_cg"
MANIFESTO = DADOS / "notas_camara_cg_imagens.json"
CPF_RE = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|(?<!\d)\d{11}(?!\d)")


def paginas_desejadas():
    cam = json.loads((DADOS / "camara_municipal.json").read_text(encoding="utf-8"))
    desejadas = {}
    for v in cam.get("vereadores") or []:
        for nota in v.get("despesas") or []:
            origem = nota.get("origem") or {}
            if origem.get("pdf") and origem.get("pagina"):
                desejadas.setdefault(origem["pdf"], set()).add(int(origem["pagina"]))
    return desejadas


def baixar_pdf(hash_curto):
    """Baixa o PDF oficial cujo hash começa com hash_curto (confere o hash)."""
    manifesto = json.loads((DADOS / "camara_cg_pdfs.json").read_text(encoding="utf-8"))
    alvo_info = next((v for k, v in manifesto.items() if k.startswith(hash_curto)), None)
    if not alvo_info:
        return None, "PDF fora do manifesto da coleta"
    import coletar_verba_camara_cg as coletor
    import requests
    sessao = requests.Session()
    lista = coletor.obter_lista_relatorios(sessao)
    chave = "ato027" if alvo_info["ato"] == "027" else "ato028"
    alvo = next((x for x in lista[chave] if slug(x["nome"]) == slug(alvo_info["vereador"])), None)
    if not alvo:
        return None, "vereador não encontrado na lista atual do portal"
    sessao = coletor.sessao_da_thread()
    r1 = sessao.post(f"{coletor.BASE_URL}/HomeDocumentosPublicados.aspx/SalvarCodigoLinhaRelatorio",
                     json={"strCodigoLinhaRelatorio": alvo["codigoLinhaPDF"],
                           "strChaveAcesso": alvo["chaveAcesso"]},
                     headers=coletor.HEADERS_AJAX, timeout=30)
    if r1.status_code != 200:
        return None, f"portal recusou selecionar o PDF ({r1.status_code})"
    r2 = sessao.get(f"{coletor.BASE_URL}/MostrarPDF.aspx", timeout=180)
    if r2.status_code != 200 or "pdf" not in r2.headers.get("Content-Type", ""):
        return None, f"PDF indisponível no portal ({r2.status_code})"
    if not hashlib.sha256(r2.content).hexdigest().startswith(hash_curto):
        return None, "o PDF do portal mudou desde a coleta (hash diferente); imagem não gerada"
    PASTA_PDFS.mkdir(exist_ok=True)
    caminho = PASTA_PDFS / f"{hash_curto}.pdf"
    caminho.write_bytes(r2.content)
    return caminho, None


def _cpf_valido(d):
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for n in (9, 10):
        soma = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        if (soma * 10) % 11 % 10 != int(d[n]):
            return False
    return True


def caixas_cpf(pdf, pagina):
    """(caixas, achou_sem_caixa): coordenadas das palavras com CPF na página.

    CPF formatado sempre conta; 11 dígitos sem pontuação só com dígito
    verificador válido (número de documento comum não é tarjado à toa, mas
    tarjar um número de documento também não esconde dado da nota: a coluna
    do documento continua legível nas outras linhas)."""
    try:
        bbox = subprocess.run(["pdftotext", "-f", str(pagina), "-l", str(pagina), "-bbox",
                               str(pdf), "-"], capture_output=True, text=True, timeout=60).stdout
        texto = subprocess.run(["pdftotext", "-f", str(pagina), "-l", str(pagina), "-layout",
                                str(pdf), "-"], capture_output=True, text=True, timeout=60).stdout
    except Exception:
        return [], False
    pagina_m = re.search(r'<page width="([\d.]+)" height="([\d.]+)"', bbox or "")
    if not pagina_m:
        return [], bool(CPF_RE.search(texto or ""))
    largura, altura = float(pagina_m.group(1)), float(pagina_m.group(2))
    caixas, achados = [], 0
    for m in re.finditer(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]+)</word>', bbox):
        palavra = m.group(5)
        digitos = re.sub(r"\D", "", palavra)
        if re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}", palavra) or (
                re.search(r"(?<!\d)\d{11}(?!\d)", palavra)
                and _cpf_valido(re.search(r"(?<!\d)(\d{11})(?!\d)", palavra).group(1))):
            achados += 1
            caixas.append((float(m.group(1)) / largura, float(m.group(2)) / altura,
                           float(m.group(3)) / largura, float(m.group(4)) / altura))
    no_texto = len(re.findall(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", texto or "")) + \
        sum(1 for d in re.findall(r"(?<!\d)\d{11}(?!\d)", texto or "") if _cpf_valido(d))
    return caixas, no_texto > achados


def tem_cpf_ocr(imagem_png):
    if not shutil.which("tesseract"):
        return False
    try:
        ocr = subprocess.run(["tesseract", str(imagem_png), "stdout", "-l", "por"],
                             capture_output=True, text=True, timeout=120).stdout
        # OCR confunde CNPJ com CPF: só o formato com pontuação conta aqui.
        return bool(re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", ocr or ""))
    except Exception:
        return False


def gerar_pagina(pdf, pagina, destino):
    from PIL import Image
    with tempfile.TemporaryDirectory() as tmp:
        prefixo = Path(tmp) / "pagina"
        subprocess.run(["pdftoppm", "-f", str(pagina), "-l", str(pagina), "-r", "130",
                        "-gray", "-png", "-singlefile", str(pdf), str(prefixo)],
                       check=True, capture_output=True, timeout=120)
        png = Path(str(prefixo) + ".png")
        caixas, sem_caixa = caixas_cpf(pdf, pagina)
        if sem_caixa or (not caixas and tem_cpf_ocr(png)):
            return "bloqueada-cpf"
        imagem = Image.open(png).convert("L")
        if caixas:  # tarja sobre o CPF: a página sai, o número não
            from PIL import ImageDraw
            desenho = ImageDraw.Draw(imagem)
            for x0, y0, x1, y1 in caixas:
                desenho.rectangle([x0 * imagem.width - 4, y0 * imagem.height - 3,
                                   x1 * imagem.width + 4, y1 * imagem.height + 3], fill=0)
        if imagem.width > 1500:
            imagem = imagem.resize((1500, round(imagem.height * 1500 / imagem.width)))
        destino.parent.mkdir(parents=True, exist_ok=True)
        imagem.save(destino, "WEBP", quality=62, method=4)
    return "ok"


def main():
    force = "--force" in sys.argv
    desejadas = paginas_desejadas()
    manifesto = {}
    if MANIFESTO.exists():
        try:
            manifesto = json.loads(MANIFESTO.read_text(encoding="utf-8"))
        except Exception:
            manifesto = {}
    faltam_pdf = [h for h, pags in desejadas.items()
                  if not (PASTA_PDFS / f"{h}.pdf").exists()
                  and any(force or not (PASTA_IMAGENS / f"{h}-p{p:03d}.webp").exists() for p in pags)]
    if faltam_pdf:
        print(f"baixando {len(faltam_pdf)} PDFs oficiais que faltam…")
        with ThreadPoolExecutor(max_workers=4) as pool:
            futuros = {pool.submit(baixar_pdf, h): h for h in faltam_pdf}
            for futuro in as_completed(futuros):
                h = futuros[futuro]
                try:
                    caminho, erro = futuro.result()
                except Exception as exc:  # portal fora do ar etc.: registra e segue
                    caminho, erro = None, f"falha ao baixar: {exc}"
                print(f"  {h}: {'ok' if caminho else erro}")
                if erro:
                    manifesto[h] = {"status": "sem-pdf", "motivo": erro}
    geradas = bloqueadas = existentes = sem_pdf = 0
    tarefas = []
    for hash_curto, paginas in sorted(desejadas.items()):
        pdf = PASTA_PDFS / f"{hash_curto}.pdf"
        for pagina in sorted(paginas):
            destino = PASTA_IMAGENS / f"{hash_curto}-p{pagina:03d}.webp"
            chave = f"{hash_curto}-p{pagina:03d}"
            if destino.exists() and not force:
                existentes += 1
                manifesto[chave] = {"status": "ok", "bytes": destino.stat().st_size}
            elif not pdf.exists():
                sem_pdf += 1
                manifesto.setdefault(chave, {"status": "sem-pdf",
                                              "motivo": "PDF oficial não baixado nesta execução"})
            else:
                tarefas.append((pdf, pagina, destino, chave))
    def _gerar(tarefa):
        pdf, pagina, destino, chave = tarefa
        try:
            return chave, destino, gerar_pagina(pdf, pagina, destino)
        except Exception as exc:
            return chave, destino, f"erro: {exc}"
    with ThreadPoolExecutor(max_workers=4) as pool:
        for chave, destino, resultado in pool.map(_gerar, tarefas):
            if resultado == "ok":
                geradas += 1
                manifesto[chave] = {"status": "ok", "bytes": destino.stat().st_size}
            elif resultado == "bloqueada-cpf":
                bloqueadas += 1
                destino.unlink(missing_ok=True)
                manifesto[chave] = {"status": "bloqueada-cpf",
                                    "motivo": "CPF detectado na página oficial; imagem não publicada"}
            else:
                sem_pdf += 1
                manifesto[chave] = {"status": "erro", "motivo": resultado}
    # imagem de página que não é mais citada por nenhuma nota sai do site
    validas = {f"{h}-p{p:03d}.webp" for h, pags in desejadas.items() for p in pags}
    removidas = 0
    if PASTA_IMAGENS.exists():
        for arquivo in PASTA_IMAGENS.glob("*.webp"):
            if arquivo.name not in validas:
                arquivo.unlink()
                removidas += 1
    manifesto = {k: v for k, v in manifesto.items()
                 if k.rsplit("-p", 1)[0] in desejadas or v.get("status") == "sem-pdf"}
    MANIFESTO.write_text(json.dumps(manifesto, ensure_ascii=False, indent=1, sort_keys=True),
                         encoding="utf-8")
    total = sum(p.stat().st_size for p in PASTA_IMAGENS.glob("*.webp")) if PASTA_IMAGENS.exists() else 0
    print(f"imagens de notas CG: {geradas} geradas, {existentes} já existiam, "
          f"{bloqueadas} bloqueadas por CPF, {sem_pdf} sem PDF/erro, {removidas} removidas; "
          f"{total / 1e6:.1f} MB no total")


if __name__ == "__main__":
    main()
