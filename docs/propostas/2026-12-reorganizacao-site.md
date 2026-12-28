# Proposta — reorganização do site (pedido do dono de 27/12/2026, item 2a)

**Só proposta. Nada publicado.** Prévias em imagem: `docs/propostas/telas/` (computador e celular).

> **Atenção:** a lista original das 10 diretrizes não está registrada no repositório nem nesta sessão. Abaixo
> estão as 10 reconstituídas a partir do pedido ("menu de 5 portas, busca, home por perguntas etc.") e do layout
> padrão aprovado em 27/12/2026. **Corrija ou troque qualquer uma antes de eu seguir.**

## As 10 diretrizes (reconstituídas, a confirmar)

1. **Menu de 5 portas** no lugar da lista longa: *Políticos · Dinheiro público · Cidades · Fiscalização · Sobre os dados*.
2. **Busca única** no topo de toda página (nome de político, cidade, empresa por CNPJ ou nome, órgão), com resultado agrupado por porta.
3. **Home por perguntas**: a capa abre com 6 perguntas de quem chega ("Quanto custa o meu vereador?", "Quem recebeu dinheiro da prefeitura?"…), cada uma levando à página que responde.
4. **Uma página por pessoa/órgão/cidade**, no modelo único de seções já aprovado (Resumo → … → Fontes, avisos e metodologia).
5. **Frase-resumo gerada dos dados** no topo de cada página, neutra, com os números principais logo abaixo.
6. **Comparação com a média e posição** em todo número principal (mesmo grupo, "Nº de N").
7. **Cores fixas** (vermelho = sinal de atenção; cinza "?" = não verificado; verde = conferido) em todo o site.
8. **Avisos, metodologia e fontes recolhidos no fim** ("Ver detalhes"); no topo só 1 linha quando muda a leitura do número.
9. **Celular primeiro**: tabelas viram cartões, 1 por linha; nada de rolagem lateral sem aviso.
10. **Endereços estáveis**: toda página que mudar de lugar ganha redirecionamento 301 e continua no sitemap; nenhum link externo quebra.

## Mapa proposto (5 portas)

| Porta | O que entra (páginas atuais) |
|---|---|
| **Políticos** | vereadores de CG (hub), vereadores do interior, deputados estaduais (ALEMS), deputados federais, senadores, prefeitos, primeiro escalão, atividade dos vereadores CG, presença e votações, salário de ministros do STF |
| **Dinheiro público** | emendas parlamentares (federais, vereadores CG e interior), notas da Câmara CG e da cota, supersalários, publicidade, ONGs e entidades, shows pagos, planos de compras, gastos por tema, cartão corporativo, arrecadação/impostômetro, receita dos municípios |
| **Cidades** | 79 municípios (prefeitura + câmara + emendas + limites), ranking das cidades, termômetro da transparência, agências e estatais, Governo de MS, Prefeitura de CG (com funcionários) |
| **Fiscalização** | Sinais de alerta (`/pente-fino/`), alertas de contratos, obras atrasadas, advocacia e consultoria, fiscalização do interior, diários oficiais (4), empresas (por CNPJ) |
| **Sobre os dados** | metodologia, confiabilidade (ICP), monitoramento das fontes, dados abertos, boletim, perguntas frequentes, imprensa, privacidade, termos, apoie |

Nenhum endereço atual precisa mudar na 1ª etapa: as portas são páginas-índice novas (`/politicos/`, `/dinheiro-publico/`, `/cidades/`, `/fiscalizacao/`, `/sobre-os-dados/`) que apontam para as páginas existentes. Mudança de endereço só na etapa 3, com 301.

## Telas de exemplo

1. `telas/home-perguntas-desktop.png` e `-celular.png` — capa por perguntas com a busca no topo.
2. `telas/menu-5-portas-desktop.png` e `-celular.png` — o menu aberto com as 5 portas.
3. `telas/busca-desktop.png` e `-celular.png` — resultado da busca agrupado por porta.

As telas usam os números publicados hoje só como ilustração; nenhuma frase nova de dado vai ao ar sem a sua aprovação.

## Etapas (cada uma com prévia por print antes de publicar)

1. Portas + menu de 5 portas + busca (sem mudar endereço).
2. Home por perguntas.
3. Redirecionamentos 301 só onde o endereço ficar melhor; sitemap e testes de link atualizados.

Custo: nenhum (busca feita no navegador sobre um índice estático gerado no build).
