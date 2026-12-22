#!/usr/bin/env python3
"""Pente-fino Fase 3 — grafo empresa–sócio–endereço–político (só fila privada).

Liga as empresas fornecedoras de prefeituras/câmaras de MS que compartilham sócio (nome na
Receita), endereço, telefone ou e-mail, e marca os componentes que alcançam um agente
político ou doador de 2024 (chaves do cruzamento TSE gravadas no sócio, sem CPF).
Endereço/telefone/e-mail entram só como hash; nome de sócio só neste arquivo da fila
privada — nada daqui vai ao site sem aprovação do dono, caso a caso. O grafo NÃO cria
sinal novo sozinho: ele organiza a prova dos sinais que já existem (EMP-07/08, POL-01/03,
LIC-03) e mostra caminhos de 2+ saltos para revisão humana.
"""
import hashlib
from collections import defaultdict

import pf_motor


def _hash(valor):
    return hashlib.sha1(valor.encode("utf-8")).hexdigest()[:12]


def _campo(row, nome):
    try:
        return (row[nome] if row is not None else "") or ""
    except (KeyError, IndexError, TypeError):
        return ""


def montar(rec, pg, eleitos=None):
    """rec: pf_motor.Receita (ou stub com empresa/matriz/socios); pg: pf_motor.pagamentos()."""
    pago, orgaos = defaultdict(float), defaultdict(set)
    for p in pg:
        if p.get("pago", 0) > 0:
            pago[p["raiz"]] += p["pago"]
            orgaos[p["raiz"]].add(f"{p['ente']}|{p['slug']}")
    raizes = sorted(pago)
    ligacoes = defaultdict(set)   # (tipo, chave) -> raízes
    rotulo = {}
    politicos = defaultdict(list)  # raiz -> [{tipo, eleito, confirmacao}]
    for raiz in raizes:
        for s in rec.socios(raiz) or []:
            nome_limpo = pf_motor.sem_cpf(_campo(s, "nome"))
            nome = pf_motor.norm(nome_limpo)
            if len(nome.split()) >= 2:
                ligacoes[("socio", nome)].add(raiz)
                rotulo[("socio", nome)] = nome_limpo.title()
            for k in filter(None, (_campo(s, "tse") or "").split("|")):
                if k.startswith("eleito2024:"):
                    partes = k.split(":")
                    eid, conf = ":".join(partes[1:3]), partes[3]
                    e = (eleitos or {}).get(eid) or {}
                    politicos[raiz].append({"tipo": "socio-eleito", "socio": nome_limpo.title(),
                                            "eleito": pf_motor.sem_cpf(e.get("urna") or e.get("nome") or eid),
                                            "cargo": e.get("cargo"), "cidade": e.get("cidade"),
                                            "confirmacao": "cpf" if conf == "cpf" else "nome (não confirmado por CPF)"})
                elif k.startswith("doador2024:"):
                    eid = k.split(":", 1)[1]
                    e = (eleitos or {}).get(eid) or {}
                    politicos[raiz].append({"tipo": "socio-doador", "socio": nome_limpo.title(),
                                            "eleito": pf_motor.sem_cpf(e.get("urna") or e.get("nome") or eid),
                                            "cargo": e.get("cargo"), "cidade": e.get("cidade"),
                                            "confirmacao": "cpf"})
                elif k.startswith("candidatos:"):
                    politicos[raiz].append({"tipo": "socio-agente-politico", "socio": nome_limpo.title(),
                                            "eleito": pf_motor.sem_cpf(k.split(":", 1)[1].split("|")[-1]), "confirmacao": "cpf"})
        m = rec.matriz(raiz)
        end = pf_motor.norm(" ".join(_campo(m, k) for k in ("logradouro", "numero", "complemento", "cep")))
        if _campo(m, "logradouro") and _campo(m, "numero") not in ("", "SN", "S/N", "0"):
            ligacoes[("endereco", _hash(end))].add(raiz)
            rotulo[("endereco", _hash(end))] = f"{_campo(m, 'municipio') or ''}/{_campo(m, 'uf')}".strip("/")
        if _campo(m, "tel1"):
            ligacoes[("telefone", _hash(f"{_campo(m, 'ddd1')}{_campo(m, 'tel1')}"))].add(raiz)
        if "@" in _campo(m, "email"):
            ligacoes[("email", _hash(_campo(m, "email").lower().strip()))].add(raiz)

    # só ligação compartilhada vira aresta (sócio/contato único não infla o grafo)
    pai = {r: r for r in raizes}
    def acha(x):
        while pai[x] != x:
            pai[x] = pai[pai[x]]
            x = pai[x]
        return x
    arestas = []
    for (tipo, chave), rs in sorted(ligacoes.items()):
        if len(rs) < 2:
            continue
        rs = sorted(rs)
        for r in rs[1:]:
            pai[acha(r)] = acha(rs[0])
        arestas.append({"tipo": tipo, "chave": chave if tipo == "socio" else chave,
                        "rotulo": rotulo.get((tipo, chave)), "empresas": rs,
                        "compartilhadoPor": len(rs)})
    componentes = defaultdict(list)
    for r in raizes:
        componentes[acha(r)].append(r)
    destaques = []
    for rs in componentes.values():
        if len(rs) < 2:
            continue
        pol = [{"raiz": r, **x} for r in rs for x in politicos.get(r, [])]
        destaques.append({"empresas": sorted(rs), "nEmpresas": len(rs),
                          "pagoMS": round(sum(pago[r] for r in rs), 2),
                          "orgaos": sorted(set().union(*(orgaos[r] for r in rs))),
                          "politicos": pol,
                          "ligacoes": [a for a in arestas if set(a["empresas"]) & set(rs)]})
    destaques.sort(key=lambda d: (not d["politicos"], -d["pagoMS"]))
    return {"resumo": {"empresasFornecedoras": len(raizes), "arestasCompartilhadas": len(arestas),
                       "componentesCom2OuMais": len(destaques),
                       "componentesComPolitico": sum(1 for d in destaques if d["politicos"]),
                       "empresasComPolitico": len(politicos),
                       "observacao": "grafo interno da fila privada; não cria sinal novo nem vai ao site sem aprovação caso a caso"},
            "componentes": destaques[:200]}
