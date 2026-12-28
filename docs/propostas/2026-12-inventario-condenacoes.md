# Inventário — condenações ligadas ao cargo (pedido do dono de 27/12/2026, item 2b)

**Só inventário. Nada publicado.** Regra aprovada em 25/12/2026: só improbidade administrativa (cadastro do CNJ),
contas julgadas irregulares pelo TCE-MS e inelegibilidade registrada no TSE. Nada de contagem de processos, processo
em andamento, processo pessoal ou operação policial. Sem base, o campo fica "não verificado" com o motivo.

Situação em 27/12/2026: a rede desta sessão não alcança o CNJ nem a lista do TCE-MS. A leitura dessas duas fontes vai
por um **diagnóstico só leitura no Actions** (`diagnostico-condenacoes.yml`, só estrutura no log). Esta versão será
completada com o resultado dele até terça (29/12).

| | CNJ — improbidade (CNCIAI) | TCE-MS — contas irregulares | TSE — inelegibilidade |
|---|---|---|---|
| **Acesso** | consulta pública na página do cadastro (`/improbidade_adm/consultar_requerido.php`); download em lote ou API **a confirmar** | serviço "Contas Irregulares" na home do TCE-MS (`contasirregulares.tce.ms.gov.br`) e consulta de processos; lote ou API **a confirmar** | dados abertos em lote (ZIP no CDN do TSE, todas as UFs, licença CC-BY, atualização diária/4× ao dia em 2026); conjuntos "Candidatos", "Motivo da cassação" e, em 2026, "Histórico de candidaturas" |
| **Como identificar** | por nome/CPF/CNPJ do requerido (a confirmar); nossa ligação seria pelo **número do processo + nome completo + cargo/órgão**, nunca por nome sozinho | por responsável e processo; mesmo critério: processo + nome completo + órgão/município do cargo | pelo **número sequencial da candidatura** (já usado na nossa coleta do TSE) — ligação direta, sem nome solto |
| **Cobertura** | a confirmar (período, só trânsito em julgado?, filtro por UF) | contas julgadas pelo TCE-MS (Estado e 79 municípios); período a confirmar | candidaturas de 2024 e 2026 (e anteriores); inelegibilidade aparece como **candidatura indeferida/cassada com o motivo** — não há cadastro público de inelegíveis confirmado |
| **Captcha / anti-robô** | a confirmar | a confirmar | não visto no catálogo |
| **Dado pessoal** | o cadastro pode trazer CPF: **descartado na leitura**, nunca gravado | idem | o arquivo traz CPF: descartado na leitura, como já fazemos |

## Proposta de uso (depois do diagnóstico, com a sua aprovação — base nova)

1. Só **decisão definitiva ligada ao cargo**, como a fonte publica: tipo, data, órgão e processo, com link oficial.
2. Ligação com o político **só por identificador forte** (candidatura do TSE; nos outros, processo + nome completo +
   órgão do mandato). Na dúvida (homônimo), fica "não verificado", nunca casa por nome.
3. Texto neutro: "Consta no cadastro oficial X: <tipo>, <data>, processo <n>." Sem adjetivo e sem somar processos.
4. Conferência um a um na mesma execução (segunda consulta à fonte), sem tolerância.
