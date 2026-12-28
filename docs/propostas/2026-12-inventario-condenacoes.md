# Inventário — condenações ligadas ao cargo (pedido do dono de 27/12/2026, item 2b)

**Só inventário. Nada publicado.** Regra aprovada em 25/12/2026: só improbidade administrativa (cadastro do CNJ),
contas julgadas irregulares pelo TCE-MS e inelegibilidade registrada no TSE. Nada de contagem de processos, processo
em andamento, processo pessoal ou operação policial. Sem base, o campo fica "não verificado" com o motivo.

Leitura em 28/12/2026 pelo diagnóstico só leitura no Actions (`diagnostico-condenacoes.yml`, execução 52197585740;
o log traz só estrutura).

| | CNJ — improbidade (CNCIAI) | TCE-MS — contas irregulares | TSE — inelegibilidade |
|---|---|---|---|
| **Acesso** | **confirmado:** consulta pública `consultar_requerido.php` (formulário POST `frmConsulta`), **sem captcha**. **Sem download em lote nem API** na página (0 links de dados). A página antiga `/sistemas/cnciai/` responde 404 | **não alcançado:** `contasirregulares.tce.ms.gov.br` não respondeu nem desta sessão nem do Actions (erro de conexão em 28/12/2026). A consulta de processos (`/consultas`) responde e busca por palavra-chave, processo, protocolo, tipo e data, sem captcha. Fica "fonte fora do ar", tentativa 1×/dia | **confirmado:** ZIP no CDN do TSE, por UF (há `_MS.csv`), CC-BY. **Motivo da cassação 2024:** 180 linhas em MS, colunas `SQ_CANDIDATO`, `NR_PROCESSO`, `DS_TP_MOTIVO`, `DS_MOTIVO`. **Candidatos 2024:** 7.383 linhas em MS, 51 colunas |
| **Como identificar** | campos de busca `nom_requerido` (nome) ou `num_cpf_cnpj`, com tipo de pessoa. Seria 1 consulta por político, e **por nome**: só vale com nome completo + cargo/órgão na condenação, nunca por nome sozinho. Por CPF, usaria os 6 dígitos do cofre cifrado só em memória, a decidir por você | por processo, a ver quando a lista voltar | **por `SQ_CANDIDATO`** (já usado na nossa coleta do TSE): ligação direta com a candidatura, sem nome solto |
| **Cobertura** | por pessoa consultada; período e se só traz trânsito em julgado: a ler no livreto oficial do cadastro (`docs/livreto_cadastro_improbidade_pb.pdf`) | contas julgadas pelo TCE-MS; a confirmar quando a lista voltar | eleições de 2024 (e outros anos no mesmo formato). No arquivo de candidatos de 2024, `DS_SITUACAO_CANDIDATURA` vem como "#NE" (não informado) para as 7.383 linhas, então a inelegibilidade **não sai desse campo**. O que existe é o **motivo da cassação** (180 registros) e o processo. Não há cadastro público de inelegíveis |
| **Captcha / anti-robô** | não | lista: fora do ar; consultas: não | não |
| **Dado pessoal** | a consulta devolve CPF/CNPJ: **descartado na leitura**, nunca gravado | idem | o arquivo traz CPF, título eleitoral, e-mail e data de nascimento: **descartados na leitura**, como já fazemos |

**Leitura:** só o TSE já dá para usar com segurança, ligando pela candidatura. O CNJ exige 1 consulta por pessoa e
casamento por nome (ou CPF do cofre), o que é decisão sua. O TCE-MS depende de a lista voltar ao ar.

## Proposta de uso (depois do diagnóstico, com a sua aprovação — base nova)

1. Só **decisão definitiva ligada ao cargo**, como a fonte publica: tipo, data, órgão e processo, com link oficial.
2. Ligação com o político **só por identificador forte** (candidatura do TSE; nos outros, processo + nome completo +
   órgão do mandato). Na dúvida (homônimo), fica "não verificado", nunca casa por nome.
3. Texto neutro: "Consta no cadastro oficial X: <tipo>, <data>, processo <n>." Sem adjetivo e sem somar processos.
4. Conferência um a um na mesma execução (segunda consulta à fonte), sem tolerância.
