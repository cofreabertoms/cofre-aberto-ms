#!/usr/bin/env python3
"""Cofre Aberto MS — dígitos de CPF usados só nos cruzamentos, nunca em arquivo público (decisão do dono, 10/12/2026).

Os 6 dígitos do meio do CPF (de candidatos e doadores no TSE e de sócios no quadro da Receita) servem para separar
homônimos nos cruzamentos (sócio × parlamentar, doador × fornecedor, locador × doador, sanções, servidores sócios).
Durante a coleta eles ficam em privado/cpf6/ (fora do Git, .gitignore). Entre uma coleta e outra, só a versão CIFRADA
fica no repositório (scripts/cifrar_artefato.sh, senha no secret ARTEFATO_CHAVE), em duas partes, porque cada uma é
atualizada por um job diferente do robô:
  tse     candidatos e doadores (coletar_tse.py)      privado/cpf6/tse/tse.json        → cifrado/cpf6-tse.tar.gpg
  socios  sócios das empresas (coletar_cnpj.py)       privado/cpf6/socios/socios.json  → cifrado/cpf6-socios.tar.gpg
Os arquivos públicos (dados/tse_campanhas.json, dados/cnpj_cache.json) não têm esses dígitos ("cpf": null nos sócios).
Abrir e fechar o cofre no robô: scripts/cofre_cpf.sh.

CLI:
  --marcar         logo depois de decifrar: guarda o hash de cada parte (para saber depois se mudou)
  --mudou PARTE    sai 0 se a parte mudou e pode ser cifrada de novo (nunca sobrescreve um cofre que não foi decifrado)
  --retirar        tira dos arquivos públicos o que ainda houver e guarda no cofre
Nos scripts: completar_cache(cad) e completar_tse(parlamentares) põem os dígitos SÓ EM MEMÓRIA, depois da leitura.
"""
import hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIV = ROOT / "privado"
DADOS = ROOT / "dados"
PARTES = {"tse": ("candidatos", "doadores"), "socios": ("socios",)}
_D = None


def arq(parte):
    return PRIV / "cpf6" / parte / f"{parte}.json"


def cifrado(parte):
    return ROOT / "cifrado" / f"cpf6-{parte}.tar.gpg"


def marca(parte):
    return PRIV / f"cpf6-{parte}.hash"


def disponivel(*partes):
    return all(arq(p).exists() for p in (partes or PARTES))


def cofre():
    global _D
    if _D is None:
        _D = {}
        for p, chaves in PARTES.items():
            try:
                d = json.loads(arq(p).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                d = {}
            for k in chaves:
                _D[k] = d.get(k) or {}
    return _D


def salvar(*partes):
    for p in (partes or PARTES):
        arq(p).parent.mkdir(parents=True, exist_ok=True)
        arq(p).write_text(json.dumps({k: cofre()[k] for k in PARTES[p]}, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                          encoding="utf-8")


def chave_socio(cnpj, nome):
    return f"{cnpj}|{nome or ''}"


def chave_doador(parl, nome_norm):
    return f"{parl}|{nome_norm}"


# ---- só em memória ----
def completar_cache(cad):
    s = cofre()["socios"]
    for c, info in (cad or {}).items():
        if not isinstance(info, dict):
            continue
        for q in info.get("socios") or []:
            if not q.get("cpf"):
                v = s.get(chave_socio(c, q.get("nome")))
                if v:
                    q["cpf"] = v
    return cad


def completar_tse(parlamentares):
    d_ = cofre()
    for k, d in (parlamentares or {}).items():
        if not d.get("cpf6") and d_["candidatos"].get(k):
            d["cpf6"] = d_["candidatos"][k]
        for nm, x in (d.get("doadores") or {}).items():
            if len(x) > 2 and not x[2]:
                x[2] = d_["doadores"].get(chave_doador(k, nm))
    return parlamentares


# ---- antes de gravar arquivo público ----
def retirar_cache(cache):
    s, n = cofre()["socios"], 0
    for c, info in (cache or {}).items():
        if not isinstance(info, dict):
            continue
        for q in info.get("socios") or []:
            if q.get("cpf"):  # fica "cpf": null (a chave mostra que o quadro de sócios já foi lido da Receita)
                s[chave_socio(c, q.get("nome"))] = q["cpf"]
                q["cpf"] = None
                n += 1
    return n


def retirar_tse(parlamentares):
    d_, n = cofre(), 0
    for k, d in (parlamentares or {}).items():
        if "cpf6" in d:
            v = d.pop("cpf6")
            if v:
                d_["candidatos"][k] = v
                n += 1
        for nm, x in (d.get("doadores") or {}).items():
            if len(x) > 2 and x[2]:
                d_["doadores"][chave_doador(k, nm)] = x[2]
                x[2] = None
                n += 1
    return n


def _hash(p):
    """Hash de todos os arquivos da parte (desde 16/12/2026 a parte "socios" guarda também o cruzamento
    servidores_socios.json, que saiu dos dados publicados por decisão do dono de 16/12/2026)."""
    if not arq(p).exists():
        return ""
    h = hashlib.sha256()
    for f in sorted(arq(p).parent.glob("*.json")):
        h.update(f.name.encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


def servidores_socios_arquivo():
    """Cruzamento folha do Estado × sócios (nomes de servidores): só no cofre cifrado, nunca em dados/."""
    return PRIV / "cpf6" / "socios" / "servidores_socios.json"


def servidores_socios():
    """Lê o cruzamento do cofre aberto; sem o cofre, {} (os sinais que dependem dele ficam de fora nesta execução)."""
    f = servidores_socios_arquivo()
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except ValueError:
        return {}


def main(args):
    if "--marcar" in args:
        PRIV.mkdir(parents=True, exist_ok=True)
        for p in list(PARTES) + ["nomes"]:  # "nomes": servidores das folhas da ALEMS e da Câmara de CG (16/12/2026)
            marca(p).write_text(_hash(p))
            print(f"🔐 cofre de CPF, parte {p}: {'decifrada' if arq(p).exists() else 'vazia (primeira vez ou sem a chave)'}")
        return 0
    if "--mudou" in args:
        p = args[args.index("--mudou") + 1]
        antes = marca(p).read_text() if marca(p).exists() else ""
        if not arq(p).exists() or _hash(p) == antes:
            return 1
        if not antes and cifrado(p).exists():
            print(f"❌ cofre {p}: existe a versão cifrada, mas ela não foi decifrada nesta execução — não sobrescrevo")
            return 1
        return 0
    if "--retirar" in args:
        n = {"tse": 0, "socios": 0}
        p = DADOS / "cnpj_cache.json"
        cache = json.loads(p.read_text(encoding="utf-8"))
        n["socios"] = retirar_cache(cache)
        if n["socios"]:
            p.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        p = DADOS / "tse_campanhas.json"
        if p.exists():
            t = json.loads(p.read_text(encoding="utf-8"))
            n["tse"] = retirar_tse(t.get("parlamentares"))
            if n["tse"]:
                p.write_text(json.dumps(t, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        mud = [k for k, v in n.items() if v]
        if mud:
            salvar(*mud)
        c = cofre()
        print(f"🔐 {sum(n.values())} dígitos de CPF tirados dos arquivos públicos; no cofre: {len(c['candidatos'])} candidatos, "
              f"{len(c['doadores'])} doadores, {len(c['socios'])} sócios")
        return 0
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
