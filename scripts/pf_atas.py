#!/usr/bin/env python3
"""Pente-fino — leitura das atas de sessão do PNCP (piloto aprovado pelo dono em 17/12/2026, decisão 2).

A API do PNCP publica só os vencedores; a lista de concorrentes está na ata da sessão (PDF em /arquivos). Este script,
para as cidades piloto, baixa cada ata, extrai o texto (pdftotext), guarda os CNPJs citados (sem o do órgão) e apaga o
PDF — nada do documento é guardado além dos CNPJs de empresas e do link da ata. Serve às trilhas LIC-01 (concorrente
único), LIC-03 (concorrentes ligados) e LIC-04 (rodízio de vencedores).

Cidades piloto (18/12/2026): Naviraí, Três Lagoas, São Gabriel do Oeste, Sidrolândia e Inocência (reserva: Ponta Porã).
Limitações: a ata do Compras.gov.br identifica os concorrentes só como "Licitante 01, 02..." (sem nome nem CNPJ):
dela sai o NÚMERO de concorrentes e quem deu lance (LIC-01), não a identidade (LIC-03/04 só onde a ata traz CNPJ).

Uso: pf_atas.py [--cidades slug,slug] [--threads 8] [--minutos 35]   (PF_PNCP_DIR com compras.jsonl; saída PF_PNCP_DIR/atas.jsonl)
"""
import json, os, re, subprocess, sys, tempfile, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError as FuturoTimeout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import pf_motor  # noqa: E402

DIR = Path(os.environ.get("PF_PNCP_DIR", ROOT / "pente_fino_tmp" / "pncp"))
PILOTO = ["navirai", "tres-lagoas", "sao-gabriel-do-oeste", "sidrolandia", "inocencia"]
API = "https://pncp.gov.br/api/pncp/v1/orgaos/{o}/compras/{a}/{s}/arquivos"
CNPJ = re.compile(r"(?<!\d)(\d{2})\.?(\d{3})\.?(\d{3})/?(\d{4})-?(\d{2})(?!\d)")
ATA = re.compile(r"ata|sess[aã]o|julgamento|disputa|propostas?|lances?", re.I)
UA = {"User-Agent": "cofre-aberto-ms (dados abertos)"}
_lock = threading.Lock()


def _get(url, binario=False):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        b = r.read()
    return b if binario else json.loads(b or b"null")


def _cnpj_valido(c):
    if len(set(c)) == 1:
        return False
    def dv(base, pesos):
        s = sum(int(x) * p for x, p in zip(base, pesos)) % 11
        return "0" if s < 2 else str(11 - s)
    p1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    return c[12] == dv(c[:12], p1) and c[13] == dv(c[:13], [6] + p1)


def ler_compra(c):
    arqs = _get(API.format(o=c["_orgao"], a=c["anoCompra"], s=c["sequencialCompra"])) or []
    atas = [a for a in arqs if ATA.search(f"{a.get('titulo')} {a.get('tipoDocumentoNome')}") and a.get("url")]
    cnpjs, lidos, participantes, com_lance = set(), [], [], []
    for a in atas[:4]:
        with tempfile.TemporaryDirectory() as t:
            pdf = Path(t) / "ata.pdf"
            try:
                b = _get(a["url"], binario=True)
            except OSError:
                continue
            if b[:4] != b"%PDF":
                continue  # zip/doc: fica para uma próxima versão
            pdf.write_bytes(b)
            r = subprocess.run(["pdftotext", "-q", str(pdf), "-"], capture_output=True, timeout=60)
            txt = r.stdout.decode("utf-8", "ignore")
        # atas do Compras.gov.br: concorrentes anônimos ("Licitante 01") — conta participantes e quem deu lance
        lic = set(re.findall(r"Licitante\s+(\d{1,3})\b", txt))
        lances = set(re.findall(r"Licitante\s+(\d{1,3})\s+.{0,40}?Lance", txt))
        if lic:
            participantes.append(len(lic))
            com_lance.append(len(lances))
        for m in CNPJ.finditer(txt):
            d = "".join(m.groups())
            if _cnpj_valido(d) and d != c["_orgao"]:
                cnpjs.add(d)
        lidos.append({"titulo": a.get("titulo"), "url": a.get("url"), "comTexto": bool(txt.strip())})
    return {"numeroControlePNCP": c["numeroControlePNCP"], "slug": c["_slug"], "ente": c["_ente"], "orgao": c["_orgao"],
            "atas": lidos, "cnpjsCitados": sorted(cnpjs), "semAta": not atas,
            "licitantes": max(participantes) if participantes else None,
            "licitantesComLance": max(com_lance) if com_lance else None,
            "semTexto": bool(lidos) and not any(x["comTexto"] for x in lidos)}


def main(a):
    cidades = a[a.index("--cidades") + 1].split(",") if "--cidades" in a else PILOTO
    threads = int(a[a.index("--threads") + 1]) if "--threads" in a else 8
    minutos = float(a[a.index("--minutos") + 1]) if "--minutos" in a else 10
    i2s = pf_motor.ibge_slug()
    compras = [json.loads(l) for l in (DIR / "compras.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    for c in compras:
        c["_slug"] = i2s.get(str(c.get("_slug")), c.get("_slug"))
    saida = DIR / "atas.jsonl"
    feitos = {json.loads(l)["numeroControlePNCP"] for l in saida.read_text().splitlines()} if saida.exists() else set()
    alvo = [c for c in compras if c["_slug"] in cidades and c.get("modalidadeId") in (4, 5, 6, 7) and c["numeroControlePNCP"] not in feitos]
    print(f"atas do PNCP: {len(alvo)} licitações competitivas nas cidades piloto ({', '.join(cidades)})")
    n = {"ok": 0, "erro": 0}

    def um(c):
        try:
            r = ler_compra(c)
        except Exception as e:
            n["erro"] += 1
            return
        with _lock:
            with open(saida, "a", encoding="utf-8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n["ok"] += 1
    ex = ThreadPoolExecutor(threads)
    futuros = [ex.submit(um, c) for c in alvo]
    try:
        for _ in as_completed(futuros, timeout=minutos * 60):
            pass
    except FuturoTimeout:
        print(f"⚠️ atas: prazo de {minutos} min atingido — segue com o que foi lido")
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
    print(f"✅ atas: {n['ok']} licitações lidas, {n['erro']} com erro (tenta de novo na próxima execução)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
