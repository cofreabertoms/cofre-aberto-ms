#!/usr/bin/env python3
"""Equivalência de órgãos do Governo do Estado na virada de mandato (transição 2027, item 4; aprovado pelo dono em
31/12/2026). Lê config/orgaos_equivalencias.json, valida o esquema e responde:

* canonico(codigo, quando)  → código do órgão na estrutura mais nova (troca de nome, troca de código, fusão);
* casa(a, b, quando)        → os dois códigos são o mesmo órgão pela tabela (para a conferência do ICP);
* serie(por_ano)            → série por órgão juntando os anos pelo código canônico; órgão fora da tabela fica separado
                              (nunca se somam órgãos que a tabela não liga); desmembramento não soma nem divide;
* avisos(antes, depois, quando) → "órgão novo — série começa em DD/MM/AAAA" para código novo sem equivalência
                              (aviso, nunca erro).

Com a tabela vazia (estado em 31/12/2026), tudo é identidade: nenhum número publicado muda.
"""
import json
from datetime import date
from pathlib import Path

ARQ = Path(__file__).resolve().parent.parent / "config" / "orgaos_equivalencias.json"
MOTIVOS = {"troca de nome", "fusão", "desmembramento", "troca de código"}


class EsquemaInvalido(ValueError):
    pass


def _d(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        raise EsquemaInvalido(f"data inválida: {s!r}")


def validar(doc):
    eqs = doc.get("equivalencias")
    if not isinstance(eqs, list):
        raise EsquemaInvalido("'equivalencias' tem de ser uma lista")
    for i, e in enumerate(eqs):
        for campo in ("de", "para", "desde", "motivo", "fonte"):
            if not e.get(campo):
                raise EsquemaInvalido(f"equivalência {i}: falta '{campo}'")
        if e["motivo"] not in MOTIVOS:
            raise EsquemaInvalido(f"equivalência {i}: motivo '{e['motivo']}' fora de {sorted(MOTIVOS)}")
        for lado in ("de", "para"):
            if not isinstance(e[lado], list) or not all(isinstance(x, dict) and x.get("codigo") is not None for x in e[lado]):
                raise EsquemaInvalido(f"equivalência {i}: '{lado}' tem de ser lista de órgãos com 'codigo'")
        n_de, n_para = len(e["de"]), len(e["para"])
        esperado = {"fusão": n_de >= 2 and n_para == 1, "desmembramento": n_de == 1 and n_para >= 2}.get(e["motivo"], n_de == 1 and n_para == 1)
        if not esperado:
            raise EsquemaInvalido(f"equivalência {i}: '{e['motivo']}' com {n_de} → {n_para} órgãos não faz sentido")
        _d(e["desde"])
    return doc


def carregar(arq=ARQ):
    return validar(json.loads(Path(arq).read_text(encoding="utf-8")))


class Tabela:
    def __init__(self, doc=None):
        self.eqs = sorted((doc or {"equivalencias": []})["equivalencias"], key=lambda e: e["desde"])
        validar({"equivalencias": self.eqs})

    def _proximo(self, codigo, quando):
        for e in self.eqs:
            if e["motivo"] == "desmembramento" or _d(e["desde"]) > quando:
                continue
            if any(str(x["codigo"]) == str(codigo) for x in e["de"]):
                return e["para"][0]["codigo"]
        return None

    def canonico(self, codigo, quando=None):
        quando = quando or date.max
        vistos, c = set(), codigo
        while str(c) not in vistos:
            vistos.add(str(c))
            n = self._proximo(c, quando)
            if n is None:
                return c
            c = n
        return c

    def casa(self, a, b, quando=None):
        return str(self.canonico(a, quando)) == str(self.canonico(b, quando))

    def desmembrado(self, codigo):
        return [x["codigo"] for e in self.eqs if e["motivo"] == "desmembramento"
                for _ in [0] if any(str(y["codigo"]) == str(codigo) for y in e["de"]) for x in e["para"]]

    def serie(self, por_ano, campo="pago"):
        """por_ano = {ano: [{codigo, orgao, <campo>}]} → {codigo canônico: {ano: valor}}. Só junta o que a tabela liga."""
        out = {}
        for ano, lst in por_ano.items():
            for o in lst:
                c = self.canonico(o["codigo"])
                s = out.setdefault(str(c), {})
                s[ano] = round(s.get(ano, 0) + float(o.get(campo) or 0), 2)
        return out

    def avisos(self, antes, depois, quando):
        """antes/depois = listas de órgãos ({codigo, orgao}); órgão de `depois` que não existia em `antes` nem é destino
        de uma equivalência → aviso de órgão novo (não erro)."""
        velhos = {str(self.canonico(o["codigo"])) for o in antes}
        destinos = {str(x["codigo"]) for e in self.eqs for x in e["para"]}
        out = []
        for o in depois:
            c = str(self.canonico(o["codigo"]))
            if c not in velhos and c not in destinos:
                out.append(f"órgão novo — série começa em {quando.strftime('%d/%m/%Y')}: {o.get('orgao') or o['codigo']}")
        return out
