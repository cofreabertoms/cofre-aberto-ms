# Piloto TCE-MS — 30 dias, sem publicar

Decisão do dono em 13/12/2026 (item 12 das 14 recomendações aprovadas).

- **Início da coleta:** 14/12/2026. **Fim:** 12/01/2027 (30 dias). Depois disso o
  script para sozinho e nada é publicado sem a avaliação abaixo e nova aprovação.
- **Fonte oficial:** Diário Oficial Eletrônico do TCE-MS
  (https://www.tce.ms.gov.br/diario-oficial), lido de segunda a sexta pelo workflow
  `.github/workflows/tce-ms-piloto.yml` (08h37 de Campo Grande).
- **Recorte:** só parecer prévio de contas de governo e acórdão de contas de gestão
  de câmara/prefeitura municipal.
- **O que fica gravado aqui:** metadados do ato (data e nº do DOE, processo TC, tipo,
  órgão municipal, exercício, link do PDF) em `atos.jsonl` e o estado da coleta em
  `estado.json`. Esta pasta **não** está em `dados/` nem no `.github/site.txt`:
  nada daqui vai para o site.
- **Filtro obrigatório:** o DOE publica CPF e nome de gestores no texto. O piloto não
  grava ementa, responsável nem nome de pessoa, e qualquer campo com CPF é descartado
  antes de gravar (`scripts/coletar_tce_ms_piloto.py`, teste em
  `tests/test_tce_ms_piloto.py`).

## Critério de avaliação (ao fim dos 30 dias)

1. **Cobertura:** quantas edições do DOE do período foram lidas (meta: todas as
   edições de dias úteis; erro registrado por edição em `estado.json`).
2. **Precisão do parsing:** conferência um a um de uma amostra de 20 atos gravados
   contra o PDF oficial (processo, órgão, tipo e exercício certos) — meta: 20/20;
   qualquer erro vira correção do parser antes de pensar em publicar.
3. **Filtro:** zero CPF e zero nome de pessoa em `atos.jsonl` (checagem automática).
4. **Casamento com a cidade:** fração dos órgãos casados com uma das 79 cidades
   (meta: 100% dos atos municipais; o que não casar fica "não verificado").
5. **Volume e custo:** atos por semana e tempo de execução do workflow.

Só depois dessa avaliação, e com aprovação do dono, o TCE-MS vira bloco nas páginas
de câmara/prefeitura — mostrando exercício e data da decisão separados (decisão de
2026 costuma julgar contas de anos anteriores), órgão, processo, tipo e link para a
fonte, sem CPF e sem nome de servidor.
