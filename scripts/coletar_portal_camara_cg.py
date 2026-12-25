#!/usr/bin/env python3
"""Coleta do portal novo de transparência da Câmara Municipal de Campo Grande (http://45.225.6.90), 24/12/2026.

Fonte aprovada pelo dono em 24/12/2026 ("pode usar o portal novo"). Telas lidas (Scriptcase, uma sessão por tela):
  /grid_diarias/            diárias (empenho, data, nome, cargo, quantidade, empenhado, liquidado, pago)
  /grid_despesa_v2/         despesas (empenho, data, CPF/CNPJ, natureza, elemento, subelemento, credor, valores)
  /grid_repasse_duodecimo/  transferências do duodécimo (ano, mês, tipo, pagadora, recebedora, previsto, valor)

Fluxo da sessão (descoberto em 24/12/2026): GET /index/ → menu → POST /homepage_blank/ → POST /set_grid_session/
(grid) → POST /set_ano_session/ (ano) → POST /<grade>/ (nmgp_start=SC) → páginas seguintes por POST
/<grade>/index.php (nmgp_opcao=ajax_navigate, opc=rec, parm=<registro inicial>), 10 linhas por página.

Dados pessoais (regras do projeto), aplicados na leitura, antes de gravar:
  - nunca CPF: o documento só é guardado quando é CNPJ (14 dígitos); pessoa física vira "pessoa física";
  - diárias: nome só de vereador (cargo de vereador); servidor comum fica sem nome (só cargo e valores);
  - despesas: a descrição do empenho não é guardada (pode citar pessoas); pessoa física sem nome.
Ritmo: 1 pedido a cada 1,5 s, sem paralelo. Uso: python3 scripts/coletar_portal_camara_cg.py [anos...] [--saida ARQ]
"""
import argparse
import html
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone

import requests

BASE = "http://45.225.6.90"
RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SAIDA = os.path.join(RAIZ, "dados", "camara_cg_portal.json")
GRADES = {"diarias": "/grid_diarias/", "despesas": "/grid_despesa_v2/", "transferencias": "/grid_repasse_duodecimo/"}
PAUSA = 1.5
CG = timezone(timedelta(hours=-4))


def log(m):
    print(m, flush=True)


def norm(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9 ]", " ", re.sub(r"\s+", " ", t)).strip()


def valor(t):
    t = (t or "").replace("R$", "").strip()
    if not re.fullmatch(r"-?[\d.]+,\d{1,2}", t):
        return None
    return round(float(t.replace(".", "").replace(",", ".")), 2)


def data_iso(t):
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", (t or "").strip())
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None


def so_digitos(t):
    return re.sub(r"\D", "", t or "")


def sem_cpf(t):
    t = re.sub(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}", "", t or "")
    return re.sub(r"\b\d{11}\b", "", t).strip()


def cnpj_valido(d):
    if len(d) != 14 or len(set(d)) == 1:
        return False
    def dv(base, pesos):
        r = sum(int(x) * w for x, w in zip(base, pesos)) % 11
        return "0" if r < 2 else str(11 - r)
    return d[12] == dv(d[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) and d[13] == dv(d[:13], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])


def cpf_valido(d):
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for n in (9, 10):
        r = sum(int(d[i]) * (n + 1 - i) for i in range(n)) * 10 % 11 % 10
        if r != int(d[n]):
            return False
    return True


def e_empresa(doc, nome=None):
    """24/12/2026 (erro nosso): o portal completa o CPF com zeros até 14 dígitos. Só é empresa o número que é CNPJ
    válido e cujos últimos 11 dígitos não formam um CPF válido; na dúvida, pessoa física (nunca publicar CPF).
    25/12/2026: a regra única de scripts/regra_cnpj.py (mesma lógica, com o desempate do Banco do Brasil)."""
    from regra_cnpj import e_empresa as _e
    return _e(doc, nome)


def cnpj_fmt(d):
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"


class Sessao:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": "Mozilla/5.0 (CofreAbertoMS; coleta de transparencia publica)"})
        self.ultimo = 0.0

    def req(self, metodo, caminho, **kw):
        espera = PAUSA - (time.time() - self.ultimo)
        if espera > 0:
            time.sleep(espera)
        for tentativa in range(4):
            try:
                r = self.s.request(metodo, BASE + caminho, timeout=120, **kw)
                self.ultimo = time.time()
                if r.status_code == 200:
                    return r.text
                log(f"   {caminho}: HTTP {r.status_code} (tentativa {tentativa + 1})")
            except requests.RequestException as e:
                log(f"   {caminho}: {type(e).__name__} (tentativa {tentativa + 1})")
            time.sleep(5 * (tentativa + 1))
        raise RuntimeError(f"sem resposta de {caminho}")

    def abrir(self, grade, ano):
        self.req("GET", "/index/")
        self.req("GET", "/index/menu_form_php.php?sc_item_menu=menu&sc_apl_menu=homepage_blank&sc_apl_link=%2F&sc_usa_grupo=")
        self.req("POST", "/homepage_blank/", data={"nmgp_parms": "nm_run_menu?#?1?@?nm_apl_menu?#?menu?@?script_case_init?#?1",
                                                    "script_case_init": "1", "nm_apl_menu": "menu"})
        self.req("POST", "/set_grid_session/", data={"grid": grade})
        self.req("POST", "/set_ano_session/", data={"ano": str(ano)})
        return self.req("POST", grade, data={"nmgp_start": "SC"})


def linhas(h):
    """Linhas da grade: {campo: texto} a partir dos spans id_sc_field_<campo>_<n>."""
    h = h.replace("\\/", "/").replace('\\"', '"')
    h = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), h)  # texto vindo do ajax em JSON
    por = {}
    for m in re.finditer(r"id=[\"']id_sc_field_([a-z0-9_]+?)_(\d+)[\"'][^>]*>(.*?)</span>", h, re.S | re.I):
        campo, n, txt = m.group(1), int(m.group(2)), m.group(3)
        txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", txt))).strip()
        por.setdefault(n, {})[campo] = txt
    return [por[k] for k in sorted(por)]


def total_registros(h):
    m = re.search(r"\[\s*\d+\s*a\s*\d+\s*de\s*(\d+)\s*\]", re.sub(r"<[^>]+>", " ", h.replace("\\/", "/")))
    return int(m.group(1)) if m else None


def total_geral(h):
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h.replace("\\/", "/"))))
    m = re.search(r"Total Geral\s*-\s*Soma\s+([\d.,]+)\s+([\d.,]+)\s+([\d.,]+)", t)
    return [valor(x) for x in m.groups()] if m else None


def ler_grade(chave, ano):
    grade = GRADES[chave]
    s = Sessao()
    h = s.abrir(grade, ano)
    init = re.search(r"script_case_init[\"']?\s*[:=,]\s*[\"']?(\d+)", h)
    init = init.group(1) if init else None
    n = total_registros(h)
    tot = total_geral(h)
    todas = linhas(h)
    log(f"   {chave} {ano}: {n} registros na fonte; página 1 com {len(todas)} linhas; sessão {'ok' if init else 'sem script_case_init'}")
    if n and init:
        inicio = len(todas) + 1
        while inicio <= n:
            r = s.req("POST", grade + "index.php", data={"nmgp_opcao": "ajax_navigate", "script_case_init": init, "opc": "rec", "parm": str(inicio)})
            pag = linhas(r)
            if not pag:
                log(f"   {chave} {ano}: página a partir de {inicio} veio vazia — parando")
                break
            todas.extend(pag)
            inicio += len(pag)
            if len(todas) % 200 < len(pag):
                log(f"   {chave} {ano}: {len(todas)}/{n}")
    return todas, n, tot


def vereadores():
    d = json.load(open(os.path.join(RAIZ, "dados", "camara_municipal.json"), encoding="utf-8"))
    m = {}
    for v in d.get("vereadores", []):
        for k in (v.get("nome"), v.get("nomeCompleto"), v.get("nomeCivil")):
            if k:
                m[norm(k)] = v["nome"]
    return m


def limpar_diarias(rows, mapa):
    out = []
    for r in rows:
        cargo = (r.get("cargo") or "").strip()
        nome = r.get("nomecredor") or ""
        e_ver = norm(cargo).startswith("VEREADOR")
        item = {"empenho": r.get("numdocumentoempenho"), "data": data_iso(r.get("dataempenho")), "cargo": cargo.capitalize() or None,
                "quantidade": valor(r.get("qtd_diarias")) if valor(r.get("qtd_diarias")) is not None else (float(r["qtd_diarias"]) if re.fullmatch(r"\d+", r.get("qtd_diarias") or "") else None),
                "empenhado": valor(r.get("valorempenho")), "liquidado": valor(r.get("valorliquidado")), "pago": valor(r.get("valorpagamento"))}
        if e_ver:
            item["vereador"] = mapa.get(norm(nome)) or sem_cpf(nome).title()
            item["vereadorNoSite"] = norm(nome) in mapa
        else:
            item["beneficiario"] = "servidor (nome não publicado)"
        out.append(item)
    return out


def limpar_despesas(rows):
    out = []
    for r in rows:
        kdoc = next((k for k in r if "cpf" in k or "cnpj" in k), None)
        kcred = "nomecredor" if "nomecredor" in r else next((k for k in r if k.startswith("nome")), None)
        doc = so_digitos(r.get(kdoc) if kdoc else "")
        pj = e_empresa(doc)
        cred = r.get(kcred) if kcred else ""
        pega = lambda *ks: next((r[k] for k in r for x in ks if x in k), None)
        item = {"empenho": next((r[k] for k in r if "empenho" in k and not k.startswith(("valor", "data"))), None), "data": data_iso(pega("dataempenho", "data")),
                "natureza": pega("natureza"), "categoria": r.get("categoria"), "grupo": r.get("grupo"),
                "modalidade": r.get("modalidade"), "elemento": r.get("elemento"), "subelemento": r.get("subelemento"),
                "credor": sem_cpf(cred) if pj else "pessoa física ou documento não confirmado como CNPJ", "cnpj": cnpj_fmt(doc) if pj else None,
                # descrição não é guardada nesta fase: pode citar pessoas (24/12/2026)
                "empenhado": valor(pega("valorempenho")), "liquidado": valor(pega("valorliquidado")), "pago": valor(pega("valorpag"))}
        out.append(item)
    return out


def limpar_transferencias(rows):
    return [{k: (valor(v) if valor(v) is not None else v) for k, v in r.items()} for r in rows]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("anos", nargs="*", type=int, default=[2026, 2025])
    ap.add_argument("--saida", default=SAIDA)
    ap.add_argument("--telas", default="diarias,transferencias,despesas")
    a = ap.parse_args()
    try:
        atual = json.load(open(a.saida, encoding="utf-8"))
    except Exception:
        atual = {}
    atual.setdefault("anos", {})
    mapa = vereadores()
    agora = datetime.now(CG).isoformat(timespec="seconds")
    for ano in a.anos:
        reg = atual["anos"].setdefault(str(ano), {})
        for chave in a.telas.split(","):
            log(f"→ {chave} {ano}")
            try:
                rows, n, tot = ler_grade(chave, ano)
            except Exception as e:
                log(f"   ⚠️ {chave} {ano}: {e} — registro anterior mantido")
                continue
            campos = sorted({k for r in rows for k in r})
            itens = (limpar_diarias(rows, mapa) if chave == "diarias" else limpar_despesas(rows) if chave == "despesas" else limpar_transferencias(rows))
            completo = n is not None and len(rows) == n
            soma = [round(sum((i.get(k) or 0) for i in itens), 2) for k in ("empenhado", "liquidado", "pago")] if chave != "transferencias" else None
            reg[chave] = {"lidoEm": agora, "registrosNaFonte": n, "registrosLidos": len(rows), "completo": completo,
                          "totalGeralNaFonte": dict(zip(("empenhado", "liquidado", "pago"), tot)) if tot else None,
                          "somaDosItens": dict(zip(("empenhado", "liquidado", "pago"), soma)) if soma else None,
                          "camposDaFonte": campos, "itens": itens}
            bate = tot and soma and all(abs(x - y) < 0.005 for x, y in zip(tot, soma))
            log(f"   ✅ {chave} {ano}: {len(rows)}/{n} lidos · total da fonte {tot} · soma dos itens {soma} · {'bate' if bate else 'NÃO bate' if tot and soma else 'sem total'}")
            atual.update(fonte=BASE + "/index/ (Portal da Transparência da Câmara Municipal de Campo Grande, portal novo)",
                         aprovacao="fonte aprovada pelo dono em 24/12/2026", ultimaAtualizacao=agora)
            blob0 = json.dumps(atual, ensure_ascii=False, indent=1)
            docs = re.findall(r'"cnpj": "([^"]+)"', blob0)
            if re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", blob0) or any(not e_empresa(so_digitos(x)) for x in docs):
                log("❌ CPF ou documento que não é CNPJ válido no arquivo — nada gravado, dado anterior mantido")
                sys.exit(2)
            open(a.saida, "w", encoding="utf-8").write(blob0)
    blob = json.dumps(atual, ensure_ascii=False)
    if re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", blob) or re.search(r"\"(?:cnpj|credor|vereador|cargo|descricao)\": \"[^\"]*\b\d{11}\b", blob):
        log("❌ formato de CPF encontrado no arquivo — não gravar")
        sys.exit(2)
    log("fim")


if __name__ == "__main__":
    main()
