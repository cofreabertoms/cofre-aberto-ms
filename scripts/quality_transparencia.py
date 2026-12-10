"""Cofre Aberto MS — leitor do Portal Quality Sistemas (web.qualitysistemas.com.br).

A página do portal busca os dados numa API JSON (/api/v1/<módulo>/<entidade>?ano=&mes=) que só responde com a sessão
que a própria página abre (cookie). Este módulo abre a página no navegador (Playwright) e faz as chamadas com a mesma
sessão. Sem login. Entidade confirmada pelo nome, cidade e CNPJ devolvidos pela API antes de qualquer leitura.

Uso (diagnóstico, só formato e totais): python3 scripts/quality_transparencia.py --resumo SLUG [SLUG ...]
"""
import json, re, sys
from playwright.sync_api import sync_playwright

BASE = "https://web.qualitysistemas.com.br"
CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")


def forma(x, n=0):
    """Esqueleto de um JSON (chaves e tipos), sem valores — para o log não levar nomes."""
    if isinstance(x, dict):
        return {k: forma(v, n + 1) for k, v in list(x.items())[:40]} if n < 4 else "{…}"
    if isinstance(x, list):
        return [forma(x[0], n + 1), f"… {len(x)} itens"] if x else []
    return type(x).__name__


def resumo(slug, ano=2026, mes=10):
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(locale="pt-BR")
        pg = ctx.new_page()
        pg.goto(f"{BASE}/portal/transparencia_publica/{slug}", wait_until="networkidle", timeout=90000)
        api = lambda caminho: ctx.request.get(f"{BASE}/api/v1/{caminho}", headers={"accept": "application/json", "referer": pg.url})
        print(f"\n================ {slug}")
        r = api(f"entidade/{slug}")
        if not r.ok:
            print(f"  ⚠️ entidade: HTTP {r.status} {r.text()[:120]}")
            b.close()
            return
        ent = r.json()
        e = ent.get("entidade") or {}
        print(f"  entidade: {e.get('nome')} · {e.get('cidade')}/{e.get('uf')} · id {e.get('id')}")
        print("  módulos:", ", ".join(sorted((ent.get("links") or {}).keys()))[:1500])
        idx = e.get("id")
        for cam in [f"folha-de-pagamento/{idx}/orgaos?ano={ano}&mes={mes}", f"contratos/{idx}?ano={ano}&mes={mes}&tipo=0",
                    f"despesas/{idx}?ano={ano}&mes={mes}", f"diarias/{idx}?ano={ano}&mes={mes}",
                    f"diarias-e-passagens/{idx}?ano={ano}&mes={mes}", f"despesas/{idx}/empenhos?ano={ano}&mes={mes}"]:
            rr = api(cam)
            corpo = rr.text()
            print(f"  · {cam}: HTTP {rr.status} · {len(corpo)} bytes")
            if rr.ok:
                try:
                    j = rr.json()
                    print("      forma:", CPF.sub("***", json.dumps(forma(j), ensure_ascii=False))[:900])
                    if isinstance(j, dict):
                        tot = {k: v for k, v in j.items() if isinstance(v, (int, float)) or k in ("total", "totalValor", "ano", "mes")}
                        print("      números:", json.dumps(tot, ensure_ascii=False)[:300])
                except Exception:
                    print("      (não é JSON)", CPF.sub("***", corpo[:200]))
        b.close()


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--resumo":
        for s in a[1:]:
            try:
                resumo(s)
            except Exception as ex:
                print(f"\n================ {s}\n  ⚠️ erro: {str(ex)[:200]}")
