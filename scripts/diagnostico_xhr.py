"""Cofre Aberto MS — diagnóstico de chamadas internas de dados (só leitura).

Abre cada URL num navegador (Playwright/Chromium) a partir do runner do GitHub e lista as chamadas que a página faz
para buscar dados (XHR/fetch com resposta JSON): endereço, status, tamanho e o começo da resposta. Serve para saber se
portais que só funcionam no navegador (Betha Cloud, Quality Sistemas) têm uma chamada interna legível sem login.

Não grava nada no repositório. O log do Actions é público: CPF (com ou sem pontuação) e tokens são mascarados antes de
imprimir, e o corpo das respostas é cortado.

Uso: python3 scripts/diagnostico_xhr.py URL [URL ...]   (ou URLS="..." no ambiente)
"""
import os, re, sys, json
from playwright.sync_api import sync_playwright

CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")
TOKEN = re.compile(r"(?i)(authorization|token|bearer|access_token|jwt)([\"'=:\s]+)[A-Za-z0-9._\-]{12,}")
JWT = re.compile(r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}")


def limpa(t, n=None):
    t = CPF.sub("***.***.***-**", t or "")
    t = TOKEN.sub(r"\1\2[mascarado]", t)
    t = JWT.sub("[jwt mascarado]", t)
    return t[:n] if n else t


def diagnosticar(pg, url):
    print(f"\n================ {url}")
    vistas = []

    def resp(r):
        try:
            ct = (r.headers or {}).get("content-type", "")
            tipo = r.request.resource_type
            if tipo in ("xhr", "fetch") or "json" in ct:
                corpo = ""
                try:
                    corpo = r.text()
                except Exception:
                    pass
                req = r.request
                extra = ""
                cheio = os.environ.get("CHEIO")
                if cheio and re.search(cheio, r.url):  # cabeçalhos e corpo do pedido (tokens mascarados)
                    hs = {k: (v if len(v) < 40 else v[:6] + "…[mascarado]") for k, v in (req.headers or {}).items()
                          if k.lower() not in ("cookie", "user-agent", "accept-language", "sec-ch-ua", "sec-ch-ua-platform", "sec-ch-ua-mobile")}
                    extra = f"\n       cabeçalhos: {limpa(json.dumps(hs, ensure_ascii=False), 1500)}\n       corpo do pedido: {limpa(req.post_data or '', 1500)}"
                vistas.append((req.method, r.url + extra, r.status, ct.split(";")[0], len(corpo or ""), corpo))
        except Exception:
            pass

    pg.on("response", resp)
    try:
        pg.goto(url, wait_until="networkidle", timeout=90000)
    except Exception as e:
        print("  ⚠️ carregamento:", str(e)[:200])
    pg.wait_for_timeout(8000)
    try:
        print("  título:", limpa(pg.title(), 150))
        txt = re.sub(r"\s+", " ", pg.inner_text("body"))
        print("  texto visível:", limpa(txt, 900))
    except Exception as e:
        print("  ⚠️ texto:", str(e)[:150])
    print(f"  chamadas de dados: {len(vistas)}")
    cheio = os.environ.get("CHEIO")  # regex: chamadas cujo corpo sai inteiro (até 20 mil caracteres)
    for m, u, st, ct, n, corpo in vistas[:60]:
        print(f"  · {m} {st} {ct} {n} bytes  {limpa(u, 3500)}")
        if corpo and n:
            print("      ", limpa(corpo.replace("\n", " "), 1500 if cheio and re.search(cheio, u) else 400))
    pg.remove_listener("response", resp)


def main():
    urls = sys.argv[1:] or (os.environ.get("URLS") or "").split()
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36 CofreAbertoMS",
                            locale="pt-BR")
        for u in urls:
            pg = ctx.new_page()
            try:
                diagnosticar(pg, u)
            finally:
                pg.close()
        b.close()


if __name__ == "__main__":
    main()
