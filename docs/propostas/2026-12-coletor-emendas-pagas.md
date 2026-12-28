# Proposta — pago das emendas dos vereadores de CG na coleta automática (pedido do dono de 27/12/2026, item 2d)

**Só proposta. Nada muda até a aprovação.**

## Hoje

- `scripts/coletar_emendas_pagas_cg.py` (regra aprovada em 26/12/2026) roda **à mão**. Lê a exportação das despesas de
  2026 do SIG-Transparência e depois a página de cada empenho com recurso "EMENDAS IMPOSITIVAS", 1 acesso a cada 6 s.
- Última leitura (26/12/2026): 149 empenhos com essa fonte e 341 páginas de detalhe lidas (192 delas de subvenção).
  Por lei citada no histórico: 125 da LOA 2025, 18 sem lei, 4 da LOA 2026 com número e 2 da LOA 2024.
- O casamento é seguro: o histórico precisa citar o número da emenda e a Lei 7.565/2025 (ou lei que a altera). O que
  não casa fica "ainda sem empenho localizado".
- Se alguma página não for lida, o arquivo anterior fica, e nada sai pela metade.

## Proposta

1. **Passo próprio na coleta diária**, no job `coletar_emendas_alems` (o mais curto: cerca de 9 min). O passo terá
   limite de 25 min pela regra (a), e "fonte lenta" mantém o dado anterior.
2. **Incremental:** a exportação (1 download) é lida todo dia. A página de detalhe só é relida para empenho novo ou
   cujo empenhado, liquidado ou pago mudou na exportação. Em dia normal são poucos acessos, menos de 2 min.
   A releitura completa (cerca de 35 min) passa a ser semanal, no domingo de madrugada.
3. **Conferência na mesma execução:** uma segunda leitura independente de 10% dos empenhos casados (no mínimo 5),
   sem tolerância. Se divergir, o arquivo anterior fica e a divergência fica visível. Isso respeita a trava de 2 h e
   não muda pesos nem fórmula do ICP (o pago das emendas não é base nova do índice).
4. **Leis novas:** a lista de leis do casamento (`LEIS`) só cresce com lei já conferida célula a célula. A busca
   semanal aprovada hoje avisa quando aparecer uma lei nova (a Lei 7.713/2026, achada hoje, já está no aviso interno).
5. **SIG da Prefeitura:** mesma pausa de 6 s e mesma espera crescente no erro 429 dos aditivos (60/120/240/300 s).
   O passo roda depois dos contratos e aditivos, para não somar acessos simultâneos.
6. **Página:** continua igual. Só muda a data do dado, que passa a ser diária, com o aviso de base atrasada quando a
   fonte ficar lenta.

Custo: nenhum. Dado pessoal: nenhum (beneficiário só com CNPJ válido de 14 dígitos que não seja CPF completado com
zeros, regra atual).

**Decisão pedida:** posso ligar o passo incremental diário + releitura semanal, com a conferência de 10%?
