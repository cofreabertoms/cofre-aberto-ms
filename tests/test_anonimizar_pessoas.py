#!/usr/bin/env python3
"""Descrição de empenho: todo nome de pessoa física vira "[pessoa]" (decisão do dono de 16/12/2026; pacientes e
beneficiários primeiro). Ficam com nome agente político e empresa (LTDA, ME, EIRELI, EPP, S/A); lugar (rua, escola,
bairro, cidade), cargo e expressão também ficam. Casos inventados com primeiros nomes comuns (nenhuma pessoa real)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import anonimizar_servidores as a  # noqa: E402

AG = {a.norm("Joao Teste Prefeitura Exemplo")}
CASOS = [
    ("TRANSPORTE DO PACIENTE JOSE FULANO PARA CAMPO GRANDE", "TRANSPORTE DO PACIENTE [pessoa] PARA CAMPO GRANDE"),
    ("CONDUZIR OS PACIENTES MARIA FULANA, ANA BELTRANA E PEDRO CICLANO AO HOSPITAL",
     "CONDUZIR OS PACIENTES [pessoa], [pessoa] AO HOSPITAL"),
    ("AUXÍLIO À BENEFICIÁRIA MARIA FULANA DE TAL", "AUXÍLIO À BENEFICIÁRIA [pessoa]"),
    ("REQUERENTE: CARLOS FULANO DE TAL.", "REQUERENTE: [pessoa]."),
    ("PAGAMENTO AO SR. MARCOS FULANO REF ALUGUEL", "PAGAMENTO AO SR. [pessoa] REF ALUGUEL"),
    ("DIÁRIA PARA JOSE CARLOS FULANO, SERVIDOR DA SAÚDE", "DIÁRIA PARA [pessoa], SERVIDOR DA SAÚDE"),
    ("RESCISÃO TRABALHISTA DE ANTONIO FULANO.", "RESCISÃO TRABALHISTA DE [pessoa]."),
    ("REFORMA DA ESCOLA MUNICIPAL MARIA APARECIDA FULANA", "REFORMA DA ESCOLA MUNICIPAL MARIA APARECIDA FULANA"),
    ("PAVIMENTAÇÃO DA RUA JOSE ANTONIO FULANO", "PAVIMENTAÇÃO DA RUA JOSE ANTONIO FULANO"),
    ("CMEI ANA FULANA DE TAL, NO MES DE MAIO", "CMEI ANA FULANA DE TAL, NO MES DE MAIO"),
    ("VIAGEM DO PREFEITO JOAO TESTE PREFEITURA EXEMPLO A BRASILIA", "VIAGEM DO PREFEITO JOAO TESTE PREFEITURA EXEMPLO A BRASILIA"),
    ("REUNIÃO COM JOAO TESTE PREFEITURA EXEMPLO EM BRASILIA", "REUNIÃO COM JOAO TESTE PREFEITURA EXEMPLO EM BRASILIA"),
    ("INDENIZATÓRIA AO VEREADOR RONES FULANO DE TAL", "INDENIZATÓRIA AO VEREADOR RONES FULANO DE TAL"),
    ("LOCAÇÃO DE IMÓVEL DE ANTONIO CARLOS FULANO LTDA", "LOCAÇÃO DE IMÓVEL DE ANTONIO CARLOS FULANO LTDA"),
    ("SERVIÇOS DE MARCOS PAULO FULANO ME", "SERVIÇOS DE MARCOS PAULO FULANO ME"),
    ("HONORÁRIOS DE GEORGE FULANO SOCIEDADE INDIVIDUAL DE ADVOCACIA", "HONORÁRIOS DE GEORGE FULANO SOCIEDADE INDIVIDUAL DE ADVOCACIA"),
    ("JUNTO AO BANCO DO BRASIL S/A", "JUNTO AO BANCO DO BRASIL S/A"),
    ("MATERIAL PARA NOVA ANDRADINA E SÃO GABRIEL DO OESTE", "MATERIAL PARA NOVA ANDRADINA E SÃO GABRIEL DO OESTE"),
    ("PACIENTE CRITICO VAGA ZERO", "PACIENTE CRITICO VAGA ZERO"),
    ("ALUNOS REGULARMENTE MATRICULADOS", "ALUNOS REGULARMENTE MATRICULADOS"),
    ("DIÁRIA AO SERVIDOR [servidor], MOTORISTA", "DIÁRIA AO SERVIDOR [servidor], MOTORISTA"),
    ("ENCAMINHADO PELA SECRETARIA DE SAUDE O PACIENTE JOSE FULANO PARA", "ENCAMINHADO PELA SECRETARIA DE SAUDE O PACIENTE [pessoa] PARA"),
    ("DIÁRIA DA SECRETÁRIA MUNICIPAL DE ASSISTÊNCIA SOCIAL MARIA FULANA, QUE IRÁ", "DIÁRIA DA SECRETÁRIA MUNICIPAL DE ASSISTÊNCIA SOCIAL MARIA FULANA, QUE IRÁ"),
    ("Escolas Municipais: Ana Fulana, Pedro Ciclano, Maria Beltrana", "Escolas Municipais: Ana Fulana, Pedro Ciclano, Maria Beltrana"),
    ("GINÁSIO DE ESPORTES JOAO FULANO DE TAL", "GINÁSIO DE ESPORTES JOAO FULANO DE TAL"),
]
erros = 0
for ent, esp in CASOS:
    sai = a.limpa_pessoas(ent, AG)
    ok = sai == esp and a.limpa_pessoas(sai, AG) == sai
    erros += not ok
    print(("  ✅ " if ok else "  ❌ ") + sai + ("" if ok else f"   (esperado: {esp})"))
print(("✅" if not erros else "❌") + f" troca por [pessoa] nas descrições: {len(CASOS)} casos, {erros} erro(s)")
sys.exit(1 if erros else 0)
