#!/usr/bin/env python3
"""
Cofre Aberto MS — mascara CPF completo de pessoa física nos dados publicados (LGPD)

Várias fontes oficiais (cota parlamentar da Câmara e do Senado, notas da ALEMS, credores do Estado, despesas da
Prefeitura, PNCP, emendas) trazem o CPF inteiro de fornecedores, locadores e favorecidos pessoa física. Desde
25/12/2026 (aprovado pelo dono em 25/12/2026) o site publica pessoa física SEM NENHUM DÍGITO: ***.***.***-** — nem o
formato do Portal da Transparência (***.123.456-**), nem o do Senado (123.***.***-45), que somados remontam o CPF.
Os 6 dígitos do meio usados nos cruzamentos ficam só no cofre cifrado (scripts/cpf_privado.py).

O que é mascarado, em dados/**/*.json|jsonl|csv|xml:
  1. todo CPF com pontuação (000.000.000-00), em qualquer lugar;
  2. "CPF" seguido de 11 dígitos dentro de um texto;
  3. em campos de DOCUMENTO DE PESSOA — chave com "cpf" ou "cnpj", ou doc/ni/documento quando o registro não tem
     outro campo de CPF/CNPJ —, o valor de 11 dígitos (com ou sem pontos, traços e espaços) e o de 14 dígitos com "000"
     na frente que não seja CNPJ válido (como a Prefeitura de CG e o Senado exportam o CPF);
  4. NÚMERO DO DOCUMENTO FISCAL: nas notas da cota parlamentar, "doc"/"documento" é o número da nota, e o documento do
     fornecedor fica em cnpjCpfFornecedor/cnpjCpf. Esse número só é mascarado quando é o próprio CPF do fornecedor
     (recibo de pessoa física numerado pelo CPF). Números de nota, guia, contrato e processo ficam como a fonte publica
     — um número de 11 dígitos pode passar no dígito verificador do CPF por coincidência (guias municipais usam módulo 11);
  5. CPF colado no nome (razão social de MEI na Receita: "NOME COMPLETO 12345678901"), em qualquer texto — campos de
     fornecedor, leitura dos PDFs, chaves internas, páginas — quando os 11 dígitos passam no dígito verificador do CPF;
  6. nas planilhas CSV, as mesmas regras por coluna (cnpj_cpf = documento de pessoa; documento = número da nota quando
     há a coluna cnpj_cpf ao lado).

A decisão é tomada pela estrutura do registro, mas a troca é feita no texto, só no par "campo": valor exato — o
arquivo mantém o formato original. Roda no fim de cada coleta. Uso: python3 scripts/mascarar_cpf.py [pasta ...]
"""

import json
import re
import sys
from pathlib import Path

DADOS = Path(__file__).parent.parent / "dados"
CPF = re.compile(r"(?<![\d*.])(\d{3})\.(\d{3})\.(\d{3})-(\d{2})(?![\d])")
CPF_TEXTO = re.compile(r"(?i)(\bCPF\b[^\d\n\"<]{0,6})(\d{11})(?!\d)")
# 25/12/2026 (erro nosso): máscara com os 3 primeiros e os 2 últimos dígitos ("nnn.***.***-nn", formato do Senado e de
# textos de algumas fontes) não é o formato do Portal da Transparência; somadas, remontam o CPF — vira "***.***.***-**".
MASC_3_2 = re.compile(r"(?<![\d.])\d{3}\.(?:XXX|xxx|\*\*\*)\.(?:XXX|xxx|\*\*\*)-\d{2}(?!\d)")
# 25/12/2026 (dono): também o formato do Portal da Transparência (6 dígitos do meio) e o da Receita (***123456**)
MASC_PORTAL = re.compile(r"(?:\*{3}|[xX]{3})[.\s]?\d{3}[.\s]?\d{3}[-\s]?(?:\*{2}|[xX]{2})|\*{3}\d{6}\*{2}")
# nome de MEI (empresário individual): a Receita registra a razão social como "NOME COMPLETO 12345678901"
NOME_CPF = re.compile(r"(?<=[A-Za-zÀ-ÿ.])([ \t\-–]{1,4})(\d{11})(?![\d/])")
PAR = re.compile(r'("([A-Za-z_]\w*)"\s*:\s*)(?:"([\d][\d ./-]{9,22})"|(\d{11,14}))(?=\s*[,}\]\n])')
NUMERO_DOC = {"doc", "ni", "documento", "nrdocumento", "numdocumento"}  # número da nota quando há fornecedor ao lado
OUTRAS_DOC = {"nifornecedor", "docfornecedor", "documentofornecedor"}


def cnpj_valido(c):
    if len(c) != 14 or len(set(c)) == 1:
        return False
    def dv(s, w):
        r = sum(int(x) * y for x, y in zip(s, w)) % 11
        return "0" if r < 2 else str(11 - r)
    return dv(c[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) == c[12] and dv(c[:13], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) == c[13]


def mascara(c11):
    """25/12/2026 (aprovado pelo dono em 25/12/2026): pessoa física sem NENHUM dígito do CPF (antes: os 6 do meio, como o
    Portal da Transparência — outras fontes publicam outros pedaços e, somados, remontam o CPF)."""
    return "***.***.***-**"


# CPF completado com "000" (14 dígitos) às vezes passa também no dígito do CNPJ (achado em 10/12/2026 na Prefeitura de
# CG). 25/12/2026 (aprovado pelo dono em 25/12/2026, uma regra só para todos): o caso ambíguo usa a regra única de
# scripts/regra_cnpj.py — só é CNPJ o que o cadastro da Receita confirma (o número inteiro, ou a raiz + nome igual à
# razão social). Antes esta cópia aceitava também nome com "FOLHA", "ME", "SA"… sem o cadastro.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import regra_cnpj as _rc  # noqa: E402


def ambiguo_e_cnpj(d, nome=None):
    if nome is None or not str(nome).strip() or "*" in str(nome):
        inteiros, raizes = _rc._cadastro()  # sem nome ao lado (texto livre, chave): só o cadastro decide
        return d in inteiros or d[:8] in raizes
    return _rc.e_empresa(d, nome)


# 25/12/2026 (erro nosso): CPF completado com zeros dentro de texto livre (descrição de despesa de campanha do TSE,
# "<14 dígitos> NOME DA PESSOA") não era pego por nenhum detector. Número de 14 dígitos com "000" cujos 11 finais
# são CPF válido e que o cadastro não confirma como CNPJ vira "***.***.***-**".
ZEROS14 = re.compile(r"(?<![\d./-])(000\d{11}|00\.0\d{2}\.\d{3}/\d{4}-\d{2})(?![\d/])")


_LIMITE = set('",;|<>\n\t\r')
_ROTULO_NOTA = re.compile(r"(?i)(?:\bdoc(?:umento)?\.?|\bnota(?: fiscal)?|\bNF-?e?|\bn[º°o]\.?|\brecibo|\bfatura)\s*[:#]?\s*$")


def _zeros14(m):
    # Só número DENTRO de texto (com algo ao lado na mesma célula/valor). O valor inteiro de um campo ("doc": "…") é
    # decidido por cpf_do_valor/alvos_json, que olham o fornecedor do registro — o número da nota do Senado
    # (Telefônica) tem 14 dígitos com "000" e, por acaso, forma CPF válido: não é CPF.
    s, i, j = m.string, m.start(), m.end()
    inteiro = (i == 0 or s[i - 1] in _LIMITE) and (j == len(s) or s[j] in _LIMITE)
    d = re.sub(r"\D", "", m.group(1))
    rotulo_nota = bool(_ROTULO_NOTA.search(s[max(0, i - 25):i]))  # "· doc. 0000…" = número da nota, não CPF
    if not inteiro and not rotulo_nota and dv_cpf(d[3:]) and not (cnpj_valido(d) and ambiguo_e_cnpj(d)):
        return "***.***.***-**"
    return m.group(0)


def cpf_do_valor(v, nome=None):
    """Os 11 dígitos se o valor for um CPF sem máscara (11 dígitos, ou "000"+11 que não é CNPJ); senão None.
    nome: o fornecedor do mesmo registro, para desempatar o caso "0000..." que vale como CNPJ e como CPF."""
    s = str(v).strip()
    if not s or "*" in s or not re.fullmatch(r"[\d .\-/]+", s):
        return None
    d = re.sub(r"\D", "", s)
    if "/" in s and not (len(d) == 14 and d.startswith("000")):
        return None
    if len(d) == 11 and "/" not in s:
        return d
    if len(d) == 14 and d.startswith("000"):
        if not cnpj_valido(d):
            return None if "/" in s else d[3:]
        if dv_cpf(d[3:]) and not ambiguo_e_cnpj(d, nome):
            return d[3:]
    return None


NOME_CAMPOS = ("fornecedor", "nome", "razao", "razaoSocial", "credor", "favorecido", "nomeFornecedor", "beneficiario")


def nome_do_registro(o):
    for k in NOME_CAMPOS:
        if isinstance(o.get(k), str):
            return o[k]
    return None


def chave_pessoa(k):
    k = k.lower()
    return "cpf" in k or "cnpj" in k or k in OUTRAS_DOC


def mesmo_cpf(c11, fornecedor):
    """O número do documento é o CPF do fornecedor (mascarado ou não)?"""
    f = str(fornecedor or "")
    m = re.fullmatch(r"\*\*\*\.(\d{3})\.(\d{3})-\*\*", f.strip())
    if m:
        return c11[3:9] == m.group(1) + m.group(2)
    fd = cpf_do_valor(f)
    return fd == c11


MASCARA_DE = {}


def _add(alvos, k, v, c):
    alvos.add((k, str(v)))
    MASCARA_DE[(k, str(v))] = c


def alvos_json(o, alvos):
    """Percorre o JSON e junta os pares (chave, valor) que são CPF de pessoa."""
    if isinstance(o, dict):
        forn = [k for k in o if chave_pessoa(k)]
        nome = nome_do_registro(o)
        for k, v in o.items():
            if isinstance(v, bool) or not isinstance(v, (str, int)):
                continue
            kl = k.lower()
            c = cpf_do_valor(v, nome)
            if not c:
                continue
            if chave_pessoa(k):
                _add(alvos, k, v, c)
            elif kl in NUMERO_DOC:
                outros = [x for x in forn if x != k]
                if not outros or any(mesmo_cpf(c, o[x]) for x in outros):
                    _add(alvos, k, v, c)
            elif kl.startswith("documento") and "numero" not in kl:
                _add(alvos, k, v, c)
        for v in o.values():
            alvos_json(v, alvos)
    elif isinstance(o, list):
        for v in o:
            alvos_json(v, alvos)
    return alvos


def troca_pares(texto, alvos):
    def f(m):
        k, v = m.group(2), m.group(3) if m.group(3) is not None else m.group(4)
        if (k, v) in alvos:
            c = MASCARA_DE.get((k, v)) or cpf_do_valor(v)
            if not c:  # decidido como CPF pelo nome do registro (caso "0000..."): os 11 dígitos finais
                d = re.sub(r"\D", "", v)
                c = d[3:] if len(d) == 14 else d
            return f'{m.group(1)}"{mascara(c)}"'
        return m.group(0)
    return PAR.sub(f, texto)


def mascarar_json(t):
    try:
        alvos = alvos_json(json.loads(t), set())
    except ValueError:  # JSON quebrado: só os campos que são sempre de pessoa
        alvos = {(m.group(2), m.group(3) or m.group(4)) for m in PAR.finditer(t)
                 if chave_pessoa(m.group(2)) and cpf_do_valor(m.group(3) or m.group(4))}
    return troca_pares(t, alvos) if alvos else t


def mascarar_jsonl(t):
    out = []
    for l in t.split("\n"):
        out.append(mascarar_json(l) if l.strip().startswith("{") else l)
    return "\n".join(out)


def csv_colunas(t):
    linhas = t.split("\n")
    for h, l in enumerate(linhas[:3]):
        sep = ";" if ";" in l and l.count(";") >= l.count(",") else ","
        cab = [c.strip().strip('"').strip("﻿").lower() for c in l.split(sep)]
        pessoa = [i for i, c in enumerate(cab) if "cpf" in c or "cnpj" in c]
        numero = [i for i, c in enumerate(cab) if c in ("documento", "doc", "num_documento", "numero_documento")]
        col_nome = next((i for i, c in enumerate(cab) if c in ("fornecedor", "nome", "credor", "favorecido", "razao_social")), None)
        if pessoa or numero:
            break
    else:
        return t
    for j in range(h + 1, len(linhas)):
        cel = linhas[j].split(sep)
        mudou = False
        def troca(i):
            nonlocal mudou
            bruto = cel[i].strip()
            aspas = bruto.startswith('"')
            nm = cel[col_nome].strip().strip('"') if col_nome is not None and col_nome < len(cel) else None
            c = cpf_do_valor(bruto.strip('"'), nm)
            if c:
                cel[i] = f'"{mascara(c)}"' if aspas else mascara(c)
                mudou = True
        for i in pessoa:
            if i < len(cel):
                troca(i)
        for i in numero:
            if i < len(cel):
                c = cpf_do_valor(cel[i].strip().strip('"'))
                if c and (not pessoa or any(i2 < len(cel) and mesmo_cpf(c, linhas[j].split(sep)[i2].strip().strip('"')) for i2 in pessoa)):
                    troca(i)
        if mudou:
            linhas[j] = sep.join(cel)
    return "\n".join(linhas)


def dv_cpf(d):
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for n in (9, 10):
        if (sum(int(d[i]) * (n + 1 - i) for i in range(n)) * 10) % 11 % 10 != int(d[n]):
            return False
    return True


def mascarar_nomes(t):
    return NOME_CPF.sub(lambda m: m.group(1) + mascara(m.group(2)) if dv_cpf(m.group(2)) else m.group(0), t)


def mascarar_texto(t, tipo):
    t0, t = t, MASC_PORTAL.sub("***.***.***-**", MASC_3_2.sub("***.***.***-**", t))
    novo = CPF.sub("***.***.***-**", t)
    novo = ZEROS14.sub(_zeros14, novo)
    novo = CPF_TEXTO.sub(lambda m: m.group(1) + mascara(m.group(2)), novo)
    novo = mascarar_nomes(novo)
    if tipo == "json":
        novo = mascarar_json(novo) if novo == t else mascarar_json_com_original(t, novo)
    elif tipo == "jsonl":
        novo = mascarar_jsonl(novo)
    elif tipo == "csv":
        novo = csv_colunas(novo)
    return novo if (novo != t or t == t0) else t


def mascarar_json_com_original(original, novo):
    """Decide pelos valores ORIGINAIS (o fornecedor ainda sem máscara) e troca no texto já com os CPFs pontuados mascarados."""
    try:
        alvos = alvos_json(json.loads(original), set())
    except ValueError:
        return mascarar_json(novo)
    return troca_pares(novo, alvos) if alvos else novo


def alterados(raiz=None):
    """Arquivos alterados ou novos desde o checkout (git status), para a máscara incremental de cada job de coleta
    (correção geral aprovada pelo dono em 27/12/2026). A varredura completa roda 1x por dia em varredura-cpf.yml."""
    import subprocess
    raiz = Path(raiz or DADOS.parent)
    r = subprocess.run(["git", "-C", str(raiz), "status", "--porcelain", "-uall", "--no-renames"], capture_output=True, text=True)
    if r.returncode != 0:
        return None  # sem git: o chamador cai na varredura completa
    out = []
    for ln in r.stdout.splitlines():
        if len(ln) > 3 and ln[:2].strip() != "D":
            f = raiz / ln[3:].strip().strip('"')
            if f.is_file():
                out.append(f)
    return out


def main():
    """python3 scripts/mascarar_cpf.py [pasta ...]   (padrão: dados/)
       python3 scripts/mascarar_cpf.py --paginas    também as páginas .html/.xml do site (CPF pontuado e CPF no nome)
       python3 scripts/mascarar_cpf.py --alterados  só os arquivos alterados ou novos desde o checkout (jobs de coleta)"""
    total, arqs = 0, 0
    if "--alterados" in sys.argv:
        lista = alterados()
        if lista is not None:
            exts = ("json", "jsonl", "csv", "xml") + (("html",) if "--paginas" in sys.argv else ())
            sel = [f for f in lista if f.suffix[1:] in exts and not any(s_ in f.parts for s_ in ("node_modules", ".git", "tests"))
                   and (f.suffix == ".html" or DADOS in f.parents)]
            print(f"ℹ️ máscara incremental: {len(sel)} arquivo(s) alterado(s) desde o checkout")
            for f in sel:
                try:
                    t = f.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue
                novo = mascarar_texto(t, f.suffix[1:]) if f.suffix != ".html" else mascarar_nomes(CPF.sub("***.***.***-**", MASC_PORTAL.sub("***.***.***-**", MASC_3_2.sub("***.***.***-**", t))))
                if novo != t:
                    n = novo.count("***.***.***-**") - t.count("***.***.***-**")
                    f.write_text(novo, encoding="utf-8")
                    total += n
                    arqs += 1
            print(f"✅ CPF mascarado: {total} ocorrências em {arqs} arquivos" if total else "✅ nenhum CPF completo nos arquivos alterados")
            return
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    alvos = [(Path(p), ("json", "jsonl", "csv", "xml")) for p in (args or [str(DADOS)])]
    if "--paginas" in sys.argv:
        alvos.append((DADOS.parent, ("html",)))
    for base, exts in alvos:
        for f in sorted(x for ext in exts for x in base.rglob(f"*.{ext}")
                        if not any(s in x.parts for s in ("node_modules", ".git", "tests"))):
            try:
                t = f.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            novo = mascarar_texto(t, f.suffix[1:]) if f.suffix != ".html" else mascarar_nomes(CPF.sub("***.***.***-**", MASC_PORTAL.sub("***.***.***-**", MASC_3_2.sub("***.***.***-**", t))))
            if novo != t:
                n = novo.count("***.***.***-**") - t.count("***.***.***-**")
                f.write_text(novo, encoding="utf-8")
                total += n
                arqs += 1
                if f.suffix != ".html":
                    print(f"  {f.relative_to(base.parent)}: {n}")
    print(f"✅ CPF mascarado: {total} ocorrências em {arqs} arquivos" if total else "✅ nenhum CPF completo nos dados")


if __name__ == "__main__":
    main()
