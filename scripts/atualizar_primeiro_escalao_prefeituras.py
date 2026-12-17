#!/usr/bin/env python3
"""Atualiza só folha.primeiroEscalao das prefeituras do interior (prefeito/vice/secretários).

Uso pontual e na coleta: lê o mês mais recente já gravado em cada prefeitura, sem
recoletar empenhos. Nome só de agente político, sem CPF; link de ficha só se a fonte
trouxer link oficial individual seguro (primeiro_escalao.link_ficha).
"""
import sys, json, re, unicodedata
sys.path.insert(0, str(__file__).rsplit('/', 1)[0])
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import primeiro_escalao as pe
ROOT = Path(__file__).resolve().parent.parent

def slug(t):
    return re.sub(r'[^a-z0-9]+', '-', unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode().lower()).strip('-')

def load(cidade):
    p = ROOT / 'dados/prefeituras' / f'{slug(cidade)}.json'
    return p, json.load(open(p, encoding='utf-8'))

def save(p, d, esc, mes):
    if not esc:
        return 'sem-escalao'
    fo = d.setdefault('folha', {})
    fo.setdefault('primeiroEscalao', {})[f'{int(mes):02d}'] = pe.ordenar(esc)
    fo['prefeitoVice'] = pe.prefeito_vice(fo['primeiroEscalao'])
    nv = d.setdefault('naoVerificado', {})
    nv.pop('prefeitoVice', None)
    if not any(pe.eh_secretario(x['cargo']) for x in esc):
        nv['primeiroEscalao'] = ('não verificado: a folha separa prefeito/vice, mas não secretário '
                                 'titular identificável pelo cargo nesta coleta')
    else:
        nv.pop('primeiroEscalao', None)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    return f"{len(esc)} ({sum(pe.eh_secretario(x['cargo']) for x in esc)} sec)"

def ult_mes(d):
    pm = (d.get('folha') or {}).get('porMes') or {}
    return max(pm) if pm else None

def fiorilli(cfg):
    import coletar_prefeituras_ms as f
    p, d = load(cfg['cidade']); mes = ult_mes(d)
    if not mes: return cfg['cidade'], 'sem folha'
    regs = f.get_json(f"{cfg['urlBase'].rstrip('/')}/VersaoJson/" +
                      f.FOLHA.format(a=2026, e=cfg['empresa'], m=int(mes)), tentativas=1, timeout=90)
    regs = [r for r in regs if not r.get('NOMEEMPRESA') or f.entidade_e_prefeitura(r['NOMEEMPRESA'], cfg['cidade'])]
    esc = []
    for r in regs:
        if pe.eh_primeiro_escalao(r.get('CARGO')) and (r.get('NOME') or '').strip():
            prov, desc = round(f.valor(r.get('PROVENTOS')), 2), round(f.valor(r.get('DESCONTOS')), 2)
            esc.append(pe.item(r['NOME'].strip(), r.get('CARGO'), prov, desc, round(prov - desc, 2),
                               r.get('DIVISAO') or r.get('LOCALDETRABALHO'), r))
    return cfg['cidade'], save(p, d, esc, mes)

def betha(cfg):
    import coletar_betha as cb
    p, d = load(cfg['cidade']); b, _ = cb.abrir(cfg); cs = cb.consultas(b)
    cid, _ = cb.achar(cs, r'^execução detalhada d[ae]s? despesas$', r'^despesas pagas$')
    entidades = [e for e in b.valores_filtro(cid, 'nomeEntidade') if e]
    principal = cb.escolher_principal(b, cid, [e for e in entidades if cb.entidade_e_prefeitura(e, cfg['cidade'])], [])
    avisos, nv = [], {}
    folha = cb.folha_prefeitura(b, cs, principal, d, avisos, nv)
    escm = folha.get('primeiroEscalao') or {}
    if not escm: return cfg['cidade'], 'sem-escalao'
    mes = max(escm)
    return cfg['cidade'], save(p, d, escm[mes], mes)

def quality(cfg):
    import coletar_quality as cq
    from coletar_betha import limpa_nome, valor
    p, d = load(cfg['cidade']); mes = ult_mes(d)
    if not mes: return cfg['cidade'], 'sem folha'
    q = cq.Quality(cfg['slug']); esc = []
    for org in q.get(f"folha-de-pagamento/{cfg['slug']}/orgaos", ano=2026, mes=int(mes)) or []:
        try:
            grupos = q.get(f"folha-de-pagamento/{cfg['slug']}/cargos", ano=2026, mes=int(mes), orgao=org['id'])
        except Exception:
            continue
        for gr in grupos or []:
            for s in gr.get('servidores') or []:
                if pe.eh_primeiro_escalao(s.get('cargo')) and limpa_nome(s.get('nome')):
                    esc.append(pe.item(limpa_nome(s.get('nome')), s.get('cargo'),
                                       round(sum(valor(s.get(k)) or 0 for k in
                                                 ('salarioBase', 'gratificacao', 'outrosProventos', 'beneficio')), 2),
                                       valor(s.get('descontos')), valor(s.get('salarioLiquido')),
                                       org.get('descricao'), s))
    return cfg['cidade'], save(p, d, esc, mes)

def megasoft(cfg):
    import coletar_megasoft as cm
    from coletar_betha import limpa_nome, valor
    p, d = load(cfg['cidade']); mes = ult_mes(d); m, _ = cm.abrir(cfg)
    pessoas = m.paginado('/api/orgaos-e-servidores/servidor/paginado', ano=2026, mes=int(mes))
    esc = [pe.item(limpa_nome(s.get('nome')), s.get('cargo'), valor(s.get('proventos')),
                   valor(s.get('descontos')), valor(s.get('totalLiquido')),
                   s.get('departamento') or s.get('orgao'), s)
           for s in pessoas if pe.eh_primeiro_escalao(s.get('cargo')) and limpa_nome(s.get('nome'))]
    return cfg['cidade'], save(p, d, esc, mes)

def elotech(cfg):
    import coletar_elotech as ce
    from coletar_betha import limpa_nome, valor
    p, d = load(cfg['cidade']); mes = ult_mes(d); e = ce.Elotech(cfg)
    pessoas = e.paginado('/api/servidores', mesCompetencia=int(mes))
    esc = [pe.item(limpa_nome(s.get('nome')), s.get('descricaoCargo'), valor(s.get('remuneracao')),
                   None, None, s.get('orgao') or s.get('lotacao') or s.get('departamento'), s)
           for s in pessoas if pe.eh_primeiro_escalao(s.get('descricaoCargo')) and limpa_nome(s.get('nome'))]
    return cfg['cidade'], save(p, d, esc, mes)

def agili(cfg):
    import coletar_agili as ca
    p, d = load(cfg['cidade']); a = ca.Agili(cfg); avisos, nv = [], {}
    folha = ca.folha_prefeitura(a, avisos, nv)
    escm = folha.get('primeiroEscalao') or {}
    if not escm: return cfg['cidade'], 'sem-escalao'
    mes = max(escm)
    return cfg['cidade'], save(p, d, escm[mes], mes)

def main():
    jobs = [(fiorilli, cfg) for cfg in json.load(open(ROOT / 'config/prefeituras_ms.json'))['prefeituras']]
    for nome, fn in [('betha', betha), ('quality', quality), ('megasoft', megasoft),
                     ('elotech', elotech), ('agili', agili)]:
        for cfg in json.load(open(ROOT / f'config/{nome}_portais.json'))['portais']:
            if cfg.get('tipo') == 'prefeitura':
                jobs.append((fn, cfg))
    print('prefeituras', len(jobs), flush=True)
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(fn, cfg): cfg['cidade'] for fn, cfg in jobs}
        for fut in as_completed(futs):
            try:
                print(fut.result(), flush=True)
            except Exception as e:
                print(futs[fut], 'ERRO', type(e).__name__, str(e)[:160], flush=True)

if __name__ == '__main__':
    main()
