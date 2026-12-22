#!/usr/bin/env python3
"""Pente-fino — Receita Federal completa (dados abertos do CNPJ), só o que interessa a MS.

Aprovado pelo dono em 17/12/2026 (decisão 1 da Fase 0): processar os dados abertos uma vez por mês no GitHub Actions,
arquivo por arquivo e EM FLUXO (o zip é descompactado enquanto chega, nada bruto vai para o disco nem para o Git),
filtrando só empresas ligadas a MS: sede/filial em MS, fornecedores que aparecem nas nossas bases, sócios dessas
empresas e empresas de que um eleito/doador de MS é sócio. CPF de sócio NUNCA é gravado: os 6 dígitos que a Receita
publica servem só em memória para confirmar o cruzamento com o cofre do TSE (scripts/cpf_privado.py); o que sai do
script é só o nome e a chave pública do cruzamento.

Fonte: compartilhamento público da Receita (Nextcloud/SERPRO), WebDAV
  https://arquivos.receitafederal.gov.br/public.php/webdav/AAAA-MM/{Empresas,Estabelecimentos,Socios}N.zip, Simples.zip
Layout: dicionário de dados do CNPJ (Receita Federal), CSV ";" em latin-1, sem cabeçalho.

Uso (cada etapa grava em DIR, padrão pente_fino_tmp/receita, fora do Git):
  pf_receita.py meses                      lista os meses publicados
  pf_receita.py ligados                    CNPJs (8 dígitos) que aparecem nas bases do site → DIR/ligados.txt
  pf_receita.py estab N [--mes AAAA-MM]    Estabelecimentos N: MS ou ligados → DIR/estab_N.csv.gz
  pf_receita.py socios N                   Sócios N das empresas guardadas (+ eleitos/doadores do cofre) → DIR/socios_N.csv.gz
  pf_receita.py empresas N                 Empresas N das empresas guardadas → DIR/empresas_N.csv.gz
  pf_receita.py simples                    Simples/MEI das empresas guardadas → DIR/simples.csv.gz
  pf_receita.py tabelas                    tabelas de códigos (CNAE, município, natureza, qualificação, motivo)
  pf_receita.py juntar SAIDA.sqlite        junta tudo numa base SQLite (vai cifrada como artefato)
"""
import base64, csv, gzip, io, json, os, re, struct, sqlite3, sys, time, unicodedata, urllib.error, urllib.request, zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = Path(os.environ.get("PF_RECEITA_DIR", ROOT / "pente_fino_tmp" / "receita"))
SHARE = "YggdBLfdninEJX9"  # token do compartilhamento público da Receita (não é segredo: é o link público)
BASE = "https://arquivos.receitafederal.gov.br/public.php/webdav/"
AUTH = "Basic " + base64.b64encode(f"{SHARE}:".encode()).decode()
csv.field_size_limit(10 ** 7)

COL_ESTAB = ["basico", "ordem", "dv", "matriz", "fantasia", "situacao", "dataSituacao", "motivo", "cidadeExterior", "pais",
             "inicio", "cnae", "cnaesSec", "tipoLogradouro", "logradouro", "numero", "complemento", "bairro", "cep", "uf",
             "municipio", "ddd1", "tel1", "ddd2", "tel2", "dddFax", "fax", "email", "situacaoEspecial", "dataSituacaoEspecial"]
COL_EMPRESA = ["basico", "razao", "natureza", "qualificacaoResponsavel", "capital", "porte", "enteFederativo"]
COL_SOCIO_IN = ["basico", "tipo", "nome", "doc", "qualificacao", "entrada", "pais", "representante", "nomeRepresentante",
                "qualificacaoRepresentante", "faixaEtaria"]
# cnpjSocio: a Receita publica só a raiz (8 dígitos) do CNPJ do sócio pessoa jurídica; CPF de pessoa física nunca sai
# tse: chaves públicas do cruzamento (cofre do TSE ou eleito municipal 2024, com ":cpf" confirmado ou ":nome" não confirmado)
COL_SOCIO_OUT = ["basico", "tipo", "nome", "cnpjSocio", "qualificacao", "entrada", "pais", "faixaEtaria", "tse"]
COL_SIMPLES = ["basico", "simples", "dataSimples", "exclusaoSimples", "mei", "dataMei", "exclusaoMei"]


def log(*a):
    print(*a, flush=True)


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", s)).strip()


def _req(url, extra=None, metodo="GET", corpo=None):
    h = {"Authorization": AUTH, "User-Agent": "cofre-aberto-ms (dados abertos)"}
    h.update(extra or {})
    return urllib.request.Request(url, headers=h, method=metodo, data=corpo)


def meses():
    r = urllib.request.urlopen(_req(BASE, {"Depth": "1"}, "PROPFIND"), timeout=120).read().decode()
    return sorted(set(re.findall(r"webdav/(\d{4}-\d{2})/", r)))


def mes_atual(mes=None):
    return mes or meses()[-1]


class ZipFluxo(io.RawIOBase):
    """Lê o único arquivo de um .zip da Receita direto da rede, descompactando em fluxo (método 8, deflate).
    Se a conexão cair, retoma com Range a partir do último byte compactado recebido (até 8 tentativas)."""

    def __init__(self, url):
        self.url, self.pos, self.tent = url, 0, 0
        self.d = zlib.decompressobj(-15)
        self.buf, self.fim, self.lidos = b"", False, 0
        self._abrir(primeira=True)

    def _abrir(self, primeira=False):
        extra = {} if primeira else {"Range": f"bytes={self.pos}-"}
        self.r = urllib.request.urlopen(_req(self.url, extra), timeout=180)
        if primeira:
            h = self._ler_cru(30)
            sig, _, flag, metodo, _, _, _, _, _, nl, el = struct.unpack("<IHHHHHIIIHH", h)
            if sig != 0x04034B50 or metodo != 8:
                raise RuntimeError(f"zip inesperado em {self.url} (assinatura {sig:x}, método {metodo})")
            self._ler_cru(nl + el)

    def _ler_cru(self, n):
        b = b""
        while len(b) < n:
            c = self.r.read(n - len(b))
            if not c:
                raise EOFError("arquivo truncado")
            b += c
        self.pos += len(b)
        return b

    def readable(self):
        return True

    def readinto(self, alvo):
        while not self.buf and not self.fim:
            try:
                c = self.r.read(1 << 20)
            except (OSError, urllib.error.URLError) as e:
                self.tent += 1
                if self.tent > 8:
                    raise
                log(f"  ↻ conexão caiu em {self.pos >> 20} MB ({type(e).__name__}); retomando em {10 * self.tent} s")
                time.sleep(10 * self.tent)
                self._abrir()
                continue
            if not c:
                self.buf, self.fim = self.d.flush(), True
                break
            self.pos += len(c)
            self.buf = self.d.decompress(c)
            if self.d.eof:
                self.fim = True
        n = min(len(alvo), len(self.buf))
        alvo[:n] = self.buf[:n]
        self.buf = self.buf[n:]
        self.lidos += n
        return n


def linhas(nome, mes=None):
    """Gera as linhas (listas de campos) de um arquivo da Receita, em fluxo."""
    url = f"{BASE}{mes_atual(mes)}/{nome}"
    t = time.time()
    z = ZipFluxo(url)
    txt = io.TextIOWrapper(io.BufferedReader(z, buffer_size=1 << 20), encoding="latin-1", newline="")
    n = 0
    for row in csv.reader(txt, delimiter=";", quotechar='"'):
        n += 1
        yield row
    log(f"  {nome}: {n:,} linhas, {z.pos >> 20} MB compactados em {round(time.time() - t)} s")


def _grava(caminho, cab, rows):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".tmp")
    n = 0
    with gzip.open(tmp, "wt", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cab)
        for r in rows:
            w.writerow(r)
            n += 1
    tmp.replace(caminho)
    return n


def _ler(caminho):
    with gzip.open(caminho, "rt", encoding="utf-8", newline="") as f:
        r = csv.reader(f)
        cab = next(r)
        for row in r:
            yield dict(zip(cab, row))


# ---- CNPJs ligados às bases do site ----
CAMPO_CNPJ = re.compile(r'"(?:cnpj\w*|documento|cpfCnpj|cnpjFornecedor|cnpjCredor|fornecedorCnpj|cnpjs)"\s*:\s*(\[[^\]]*\]|"[^"]*")', re.I)


def ligados():
    """Raiz (8 dígitos) de todo CNPJ que aparece em campo de CNPJ nas bases públicas do site (fornecedores, credores,
    entidades, empresas de sócios, contratos do PNCP). Sem CPF: só valores com 14 dígitos."""
    raizes = set()
    for f in (ROOT / "dados").rglob("*.json"):
        try:
            t = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for m in CAMPO_CNPJ.finditer(t):
            for v in re.findall(r"[\d./-]{14,18}", m.group(1)):
                d = re.sub(r"\D", "", v)
                if len(d) == 14:
                    raizes.add(d[:8])
    DIR.mkdir(parents=True, exist_ok=True)
    (DIR / "ligados.txt").write_text("\n".join(sorted(raizes)), encoding="utf-8")
    log(f"✅ {len(raizes):,} raízes de CNPJ ligadas às bases do site")
    return raizes


def _ligados():
    p = DIR / "ligados.txt"
    return set(p.read_text().split()) if p.exists() else ligados()


def _guardadas():
    """Raízes já guardadas pela etapa estab (MS + ligados)."""
    p = DIR / "basicos.txt"
    if p.exists():
        return set(p.read_text().split())
    s = set(_ligados())
    for f in sorted(DIR.glob("estab_*.csv.gz")):
        s.update(r["basico"] for r in _ler(f))
    p.write_text("\n".join(sorted(s)))
    return s


def estab(n, mes=None):
    lig = _ligados()
    ms = lig_n = 0

    def filtro():
        nonlocal ms, lig_n
        for r in linhas(f"Estabelecimentos{n}.zip", mes):
            if len(r) < 30:
                continue
            if r[19] == "MS":
                ms += 1
            elif r[0] in lig:
                lig_n += 1
            else:
                continue
            yield r[:30]
    tot = _grava(DIR / f"estab_{n}.csv.gz", COL_ESTAB, filtro())
    log(f"✅ Estabelecimentos{n}: {tot:,} guardados ({ms:,} em MS, {lig_n:,} fora de MS ligados às bases)")


# ---- cofre do TSE: só em memória ----
def _cofre_tse():
    """{(nome normalizado, 6 dígitos): [chaves públicas]} de candidatos/eleitos e doadores do cofre, se estiver aberto."""
    p = ROOT / "privado" / "cpf6" / "tse" / "tse.json"
    idx = {}
    if not p.exists():
        log("ℹ️ cofre do TSE fechado: sócios saem sem cruzamento (só nome)")
        return idx
    d = json.loads(p.read_text(encoding="utf-8"))
    for parte in ("candidatos", "doadores"):
        for chave, v in (d.get(parte) or {}).items():
            c6 = v if isinstance(v, str) else (v or {}).get("cpf6")
            nome = chave.split("|")[-1] if parte == "doadores" else None
            if isinstance(v, dict):
                nome = v.get("nome") or nome
            if not (c6 and nome):
                continue
            idx.setdefault((norm(nome), c6), []).append(f"{parte}:{chave}")
    # nomes completos dos candidatos (cofre só tem a urna na chave): completa com o arquivo público
    tse = ROOT / "dados" / "tse_campanhas.json"
    if tse.exists():
        pub = json.loads(tse.read_text(encoding="utf-8"))
        for k, v in (pub.get("parlamentares") or {}).items():
            c6 = (d.get("candidatos") or {}).get(k)
            c6 = c6 if isinstance(c6, str) else (c6 or {}).get("cpf6") if isinstance(c6, dict) else None
            if c6 and v.get("nomeCompleto"):
                idx.setdefault((norm(v["nomeCompleto"]), c6), []).append(f"candidatos:{k}")
    log(f"🔐 cofre do TSE aberto em memória: {len(idx):,} pessoas para cruzar (dígitos não são gravados)")
    return idx


def _cpf6(doc):
    d = re.sub(r"\D", "", doc or "")
    return d[:6] if len(d) == 6 else (d[3:9] if len(d) == 11 else None)


def _eleitos_municipais():
    """Prefeitos, vices e vereadores eleitos em 2024 (scripts/pf_eleitos.py): dígitos só em memória."""
    try:
        sys.path.insert(0, str(ROOT / "scripts"))
        import pf_eleitos
        por_cpf, por_nome = pf_eleitos.indices()
        try:
            for (nome, c6), dest in pf_eleitos.doadores_2024().items():
                por_cpf.setdefault((nome, c6), []).extend(f"doador:{i}" for i in dest)
        except Exception as e:
            log(f"⚠️ doadores de 2024 indisponíveis ({type(e).__name__}): sem o cruzamento doador × sócio municipal")
        log(f"🔐 eleitos municipais de 2024: {sum(len(v) for v in por_cpf.values())} confirmáveis por CPF, "
            f"{len(por_nome)} por nome único + faixa etária (dígitos só em memória)")
        return por_cpf, por_nome, pf_eleitos.faixa_compativel
    except Exception as e:  # sem TSE, o cruzamento com eleitos municipais fica para a próxima execução
        log(f"⚠️ eleitos municipais indisponíveis ({type(e).__name__}): sócios saem sem esse cruzamento")
        return {}, {}, None


def socios(n, mes=None):
    guard = _guardadas()
    idx = _cofre_tse()
    el_cpf, el_nome, faixa_ok = _eleitos_municipais()
    extra, cruz, tot = set(), 0, 0

    def filtro():
        nonlocal cruz, tot
        for r in linhas(f"Socios{n}.zip", mes):
            if len(r) < 11:
                continue
            basico, tipo, nome, doc = r[0], r[1], r[2], r[3]
            chaves = []
            if tipo == "2" and (idx or el_cpf or el_nome):  # pessoa física: cruza em memória e descarta os dígitos
                c6, nn = _cpf6(doc), norm(nome)
                if c6:
                    chaves = list(idx.get((nn, c6), []))
                    chaves += [f"doador2024:{i[7:]}" if i.startswith("doador:") else f"eleito2024:{i}:cpf"
                               for i in el_cpf.get((nn, c6), [])]
                if not any(k.startswith("eleito2024:") for k in chaves) and nn in el_nome and faixa_ok:
                    chaves += [f"eleito2024:{i}:nome" for i, ano in el_nome[nn] if faixa_ok(r[10], ano)]
            if basico not in guard and not any(not k.endswith(":nome") for k in chaves):
                continue  # fora de MS só entra sócio confirmado por CPF (nome sozinho tem homônimo demais no país)
            if basico not in guard:
                extra.add(basico)
            if chaves:
                cruz += 1
            tot += 1
            cnpj_socio = re.sub(r"\D", "", doc) if tipo == "1" else ""  # CPF nunca sai daqui
            yield [basico, tipo, sem_cpf(nome), cnpj_socio, r[4], r[5], r[6], r[10], "|".join(chaves)]
    _grava(DIR / f"socios_{n}.csv.gz", COL_SOCIO_OUT, filtro())
    (DIR / f"extra_{n}.txt").write_text("\n".join(sorted(extra)))
    log(f"✅ Socios{n}: {tot:,} sócios guardados, {cruz:,} cruzados com o cofre do TSE, {len(extra):,} empresas fora de MS por sócio eleito/doador")


def _guardadas_e_extra():
    s = _guardadas()
    for f in DIR.glob("extra_*.txt"):
        s.update(f.read_text().split())
    return s


CPF_NO_NOME = re.compile(r"(?<![\d/.-])\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?![\d/.-])")


def sem_cpf(nome):
    """Razão social/nome pode trazer CPF do dono no fim ou no meio: o número sai aqui."""
    return re.sub(r"\s+", " ", CPF_NO_NOME.sub("", nome or "")).strip()


def empresas(n, mes=None):
    alvo = _guardadas_e_extra()
    tot = _grava(DIR / f"empresas_{n}.csv.gz", COL_EMPRESA,
                 ([r[0], sem_cpf(r[1])] + r[2:7] for r in linhas(f"Empresas{n}.zip", mes) if len(r) >= 7 and r[0] in alvo))
    log(f"✅ Empresas{n}: {tot:,} guardadas")


def simples(mes=None):
    alvo = _guardadas_e_extra()
    tot = _grava(DIR / "simples.csv.gz", COL_SIMPLES,
                 (r[:7] for r in linhas("Simples.zip", mes) if len(r) >= 7 and r[0] in alvo))
    log(f"✅ Simples: {tot:,} guardadas")


TABELAS = {"Cnaes.zip": "cnae", "Municipios.zip": "municipio", "Naturezas.zip": "natureza",
           "Qualificacoes.zip": "qualificacao", "Motivos.zip": "motivo", "Paises.zip": "pais"}


def tabelas(mes=None):
    out = {}
    for arq, nome in TABELAS.items():
        for tentativa in range(3):
            try:
                out[nome] = {r[0]: r[1] for r in linhas(arq, mes) if len(r) >= 2}
                break
            except Exception as e:
                print(f"  ⚠️ {arq}: {type(e).__name__} (tentativa {tentativa + 1}/3)")
                if tentativa == 2:
                    out[nome] = {}
                else:
                    time.sleep(5 * (tentativa + 1))
    (DIR / "tabelas.json").write_text(json.dumps(out, ensure_ascii=False))
    log("✅ tabelas: " + ", ".join(f"{k} {len(v)}" for k, v in out.items()))


def juntar(saida, mes=None):
    saida = Path(saida)
    if saida.exists():
        saida.unlink()
    db = sqlite3.connect(saida)
    db.execute("PRAGMA journal_mode=OFF")
    tab = json.loads((DIR / "tabelas.json").read_text()) if (DIR / "tabelas.json").exists() else {}
    db.execute("CREATE TABLE meta (chave TEXT PRIMARY KEY, valor TEXT)")
    db.executemany("INSERT INTO meta VALUES (?,?)", [("mes", mes or ""), ("geradoEm", time.strftime("%Y-%m-%dT%H:%M:%S")),
                                                     ("fonte", BASE + (mes or ""))])
    db.execute("CREATE TABLE codigo (tabela TEXT, codigo TEXT, descricao TEXT, PRIMARY KEY (tabela, codigo))")
    db.executemany("INSERT INTO codigo VALUES (?,?,?)", [(t, c, d) for t, v in tab.items() for c, d in v.items()])
    for nome, cols, padrao in (("estab", COL_ESTAB, "estab_*.csv.gz"), ("empresa", COL_EMPRESA, "empresas_*.csv.gz"),
                               ("socio", COL_SOCIO_OUT, "socios_*.csv.gz"), ("simples", COL_SIMPLES, "simples.csv.gz")):
        db.execute(f"CREATE TABLE {nome} ({', '.join(c + ' TEXT' for c in cols)})")
        n = 0
        for f in sorted(DIR.glob(padrao)):
            rows = [[sem_cpf(r.get(c, "")) if c in ("razao", "nome", "fantasia") else r.get(c, "") for c in cols] for r in _ler(f)]
            db.executemany(f"INSERT INTO {nome} VALUES ({','.join('?' * len(cols))})", rows)
            n += len(rows)
        log(f"  {nome}: {n:,} linhas")
    db.execute("CREATE INDEX i_estab ON estab (basico)")
    db.execute("CREATE INDEX i_estab_tel ON estab (ddd1, tel1)")
    db.execute("CREATE INDEX i_estab_email ON estab (email)")
    db.execute("CREATE INDEX i_empresa ON empresa (basico)")
    db.execute("CREATE INDEX i_socio ON socio (basico)")
    db.execute("CREATE INDEX i_socio_nome ON socio (nome)")
    db.execute("CREATE INDEX i_simples ON simples (basico)")
    db.commit()
    resumo = {k: db.execute(f"SELECT COUNT(*) FROM {k}").fetchone()[0] for k in ("estab", "empresa", "socio", "simples")}
    resumo["estabMS"] = db.execute("SELECT COUNT(*) FROM estab WHERE uf='MS'").fetchone()[0]
    resumo["sociosCruzadosTSE"] = db.execute("SELECT COUNT(*) FROM socio WHERE tse<>''").fetchone()[0]
    db.close()
    (saida.parent / "receita_ms_resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1))
    log("✅ base da Receita (MS): " + ", ".join(f"{k} {v:,}" for k, v in resumo.items()))


def main(a):
    mes = None
    if "--mes" in a:
        i = a.index("--mes")
        mes = a[i + 1]
        a = a[:i] + a[i + 2:]
    cmd = a[0] if a else ""
    if cmd == "meses":
        print("\n".join(meses()))
    elif cmd == "ligados":
        ligados()
    elif cmd == "estab":
        estab(a[1], mes)
    elif cmd == "socios":
        socios(a[1], mes)
    elif cmd == "empresas":
        empresas(a[1], mes)
    elif cmd == "simples":
        simples(mes)
    elif cmd == "tabelas":
        tabelas(mes)
    elif cmd == "juntar":
        juntar(a[1], mes)
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
