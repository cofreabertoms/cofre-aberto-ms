# LAI pronta — emenda parlamentar federal até a ponta (16/12/2026)

Texto pronto para protocolar no login do dono onde a ponta não fechou pela
fonte aberta (prefeitura sem coleta detalhada, portal sem consulta de
execução de emendas ou sem campo de fonte de recurso no empenho). Um pedido
por prefeitura, trocando o nome do município.

---

**Assunto:** Lei de Acesso à Informação — execução de emendas parlamentares
federais em 2026, empenho a empenho, incluindo fundos municipais

Solicito, com base na Lei nº 12.527/2011, a relação completa dos empenhos de
2026 custeados com recursos de emendas parlamentares federais (individuais,
de bancada, de comissão, de relator e transferências especiais — Emendas
Pix), de todas as entidades do Executivo municipal (prefeitura, fundos
municipais de saúde, assistência social e demais fundos, fundações e
autarquias), contendo, por empenho:

1. entidade/órgão e número e data do empenho;
2. código da emenda parlamentar (12 dígitos) e nome do autor, quando houver;
3. fonte de recurso e complemento/código de aplicação utilizados;
4. favorecido (razão social e CNPJ, quando pessoa jurídica), objeto/descrição;
5. valores empenhado, liquidado e pago.

Solicito o envio em formato aberto e legível por máquina (CSV, XLSX ou JSON).
Caso algum item não exista ou não seja publicado, solicito a informação
expressa do motivo, item a item.

---

## Onde protocolar (situação em 16/12/2026)

Cobertura da coleta de 16/12/2026 (`dados/emendas_ponta.json`): 70 das 76
prefeituras do interior com a ponta lida. Protocolar, nesta ordem:

1. **Maracaju e Rio Brilhante** (Betha): a consulta de execução de emendas do
   portal só traz emendas municipais (108 e 158 registros, nenhum federal) e
   a listagem de empenhos não traz fonte de recurso.
2. **Anastácio e Tacuru** (Megasoft): o portal não respondeu em 16/12/2026
   (timeout nas tentativas do dia); se voltar a responder, a coleta diária
   lê sozinha — LAI só se continuar fora.
3. **Brasilândia e São Gabriel do Oeste** (Fiorilli): portal sem resposta em
   16/12/2026; idem, a coleta diária relê quando voltar.
4. **Batayporã e Juti**: sem coleta detalhada da prefeitura (motivos em
   `config/motivos_faltantes.json`); nem entidade principal nem fundos são
   lidos hoje.
