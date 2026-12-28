# ICP — divergências de Emendas (nota 40) e de Publicidade (nota 76) (pedido do dono de 27/12/2026, item 3)

**Só explicação e proposta. Nada mudou no ICP.**

## Emendas (CGU) — nota 40

**O que são as "31":** são 31 **conferências** (de 19/11 a 27/12/2026) que acharam ao menos 1 item diferente, não 31
pagamentos. Em todas elas aparecem só **12 pagamentos distintos**. Sete deles sumiram depois de 28/11, porque o
arquivo da CGU passou a bater com a API. Ficam **5**, que se repetem em quase toda conferência. A nota 40 é o teto da
divergência (`gerar_icp.py`, TETO divergencia = 40): basta 1 item divergente na conferência do dia.

| Pagamento (emenda · favorecido · mês) | Site = download da CGU | API da CGU | Situação |
|---|---|---|---|
| 202544830021 · 11.319.557/0003-78 · 04/2026 | R$ 10.827,18 | R$ 5.413,59 | **exatamente o dobro**; nota na página; pedido à CGU 00106.029228/2026-41 (prazo 30/12/2026) |
| 202514050013 · 65.149.197/0002-51 · 04/2026 | R$ 10.483,20 | R$ 5.241,60 | **exatamente o dobro**; nota; mesmo pedido (prazo 30/12/2026) |
| 202571060001 · 09.137.236/0001-49 · 11/2026 | R$ 508.560,00 | sem documento | nota; pedido 00106.029854/2026-37 (prazo 06/01/2027) |
| 202671230007 · 65.149.197/0002-51 · 11/2026 | R$ 69.200,25 | R$ 0,00 | nota; mesmo pedido (prazo 06/01/2027) |
| 202650410003 · FMS de Iguatemi · 12/2026 | R$ 642.238,00 | sem documento | nota visível desde 23/12; **ainda sem pedido à CGU** |

**Origem:** da fonte. São duas publicações da própria CGU (arquivo de download × API de documentos de pagamento) que
não batem. O site publica o número do arquivo, como a regra manda, com nota neutra. Não achei erro nosso: a chave é a
mesma e a soma por mês é a mesma da regra dos dois lados.

**O que dá para fazer sem afrouxar regra:**
1. Fazer o pedido à CGU sobre Iguatemi (o mesmo formato dos outros dois pedidos). Isso não muda dado nem nota.
2. **Proposta, só com a sua aprovação (mudança de regra do ICP → seção 3.0):** tratar como **"problema na fonte"**
   a divergência entre duas publicações da **mesma** fonte oficial, quando:
   - o caso está registrado com nota na página e pedido à fonte com protocolo;
   - e é "dobro exato" ou "documento ausente na API".

   É a mesma regra já aprovada em 13/12/2026 para PNCP × portal do município. O item:
   - continua **visível** no site e no ICP, como "problema na fonte";
   - **não conta como conferido**;
   - **não dispara o teto de 40**.

   Divergência sem esses 3 requisitos (registro, nota e protocolo) continua divergência. Quando a CGU responder, o caso
   é reavaliado. Se o arquivo for corrigido, a nota some sozinha (regra de 22/11/2026). Efeito esperado: a nota sai do
   teto de 40 e passa a refletir a cobertura e o resto da conferência. Calculo o valor exato antes de aplicar.

## Publicidade (Estado + Prefeitura de CG) — nota 76

**As "2":** são 2 conferências antigas com divergência.
- **30/11/2026:** 11 itens, quase todos "pago" do Estado **menor no site** que na fonte. Foram pagamentos lançados
  depois da coleta, numa conferência que rodou horas depois (antes da trava de 2 h).
- **19/12/2026:** 5 itens, empenhado com diferenças dos dois lados (anulações e reforços lançados entre a coleta e a
  conferência).

Desde então todas as conferências deram **"confere"** (a de hoje: 20 de 20 agências do Estado).

**Origem da nota 76:** não são essas divergências, é **cobertura**. A conferência hoje só alcança a parte do Estado
(20 agências). A parte da Prefeitura (89 empenhos de publicidade no SIG) fica **"fonte inacessível"**: a consulta da
conferência ao SIG falha com erro (RuntimeError), embora a coleta leia a mesma fonte. Cobertura de 18,35% → nota 76.

**O que dá para fazer sem afrouxar regra:** descobrir por que a consulta da conferência ao SIG falha e a da coleta não.
Pode ser tempo de espera, o 429 do SIG ou a forma da consulta, provavelmente erro nosso. É correção operacional, não
muda regra nem dado publicado. Com a parte da Prefeitura conferida um a um, a cobertura e a nota sobem pelo caminho
normal. Faço isso pela autonomia operacional e registro em `docs/OPERACAO.md`.
