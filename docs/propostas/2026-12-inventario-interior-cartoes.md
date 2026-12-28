# Inventário — interior para os cartões dos vereadores (pedido do dono de 27/12/2026, item 2c)

**Só inventário. Nada publicado.** As 10 maiores câmaras do interior (por população). A situação vem dos dados já
coletados em 27/12/2026 (`dados/camaras/<cidade>.json`, `dados/emendas_vereadores_interior.json`). O que precisa de
acesso novo está marcado **a confirmar** e será lido pelo Actions, só leitura, 1 acesso a cada 7 s, sem contornar
anti-robô.

## Quadro

| Câmara | Vereadores | Sistema financeiro | Emendas (2026) | Proposições | Honrarias | Presença |
|---|---|---|---|---|---|---|
| Dourados | 21 | Betha Cloud + SAPL | **não verificado**: OCR do anexo (302 emendas) não fecha a cota; Diário 6.703 não localizado; LAI pronta | SAPL existe (legislativo), **não coletado** — a confirmar a API | via SAPL (tipo de matéria "Título/Moção"), a confirmar | SAPL tem presença por sessão, a confirmar se publicada |
| Três Lagoas | 16 | Fiorilli SCPI | **estreia em 2027** (30 emendas, ~R$ 220 mil/vereador) | a confirmar (site da câmara) | a confirmar | a confirmar |
| Corumbá | 16 | Fiorilli SCPI | **coletado**: 119 emendas (LegisSuper), 118 com valor, R$ 3.190.392,48; pago não verificado | LegisSuper (mesmo sistema das emendas) — a confirmar | a confirmar no LegisSuper | a confirmar |
| Ponta Porã | 16 | Fiorilli SCPI | **não verificado**: anexo da LOA não acompanha o PDF; LAI pronta | a confirmar | a confirmar | a confirmar |
| Sidrolândia | 13 | Fiorilli SCPI | **parcial**: 139 destinações, 22 com entidade/valor por empenho; 117 não verificadas | SAPL (sem texto/anexos das emendas) — a confirmar a API | via SAPL, a confirmar | via SAPL, a confirmar |
| Naviraí | 17 | Elotech | **sem levantamento** ainda | a confirmar | a confirmar | a confirmar |
| Nova Andradina | 13 | Betha Cloud + SAPL | **coletado**: 80 emendas → 214 itens, R$ 2.677.000,00; 5 vereadores acima da cota (divergência visível) | **coletado no SAPL**: 5.428 matérias (817 em 2026), 250 sessões — falta separar por autor | via SAPL (tipo de matéria), a separar | SAPL: sessões coletadas; presença por vereador a confirmar |
| Aquidauana | 12 | Fiorilli SCPI | **não verificado**: anexo 2026 autor→entidade não fechado em fonte oficial | a confirmar | a confirmar | a confirmar |
| Maracaju | 13 | Betha Cloud | **coletado**: 106 emendas, R$ 7.010.000,00 (API pública da câmara); 2 vereadores fora da cota (visível) | a mesma API do portal novo tem outras rotas — a confirmar | a confirmar | a confirmar |
| Paranaíba | 15 | Fiorilli SCPI | **não verificado** na reextração de 16/12/2026 | a confirmar | a confirmar | a confirmar |

Hoje nenhuma das 10 tem honrarias nem presença coletadas; proposições só em Nova Andradina (total, sem autor).

## O que dá para entrar nos cartões já (sem fonte nova)

- **Emendas**: Corumbá, Nova Andradina e Maracaju (coletado, com divergências visíveis); Sidrolândia parcial com
  "não verificado" nos 117; as outras 6 com "não verificado" e o motivo já registrado.
- **Proposições**: Nova Andradina, depois de separar o autor no SAPL (mesma fonte, sem custo).
- **Honrarias e presença**: "não verificado" com motivo nas 10 até a triagem abaixo.

## Próximo passo proposto (só leitura, sem custo)

1. Triagem pelo Actions, 1 acesso a cada 7 s: SAPL de Dourados, Sidrolândia e Nova Andradina (rotas de matérias por
   autor, tipo "honraria/título", sessões e presença), LegisSuper de Corumbá, API da câmara de Maracaju e o site das
   outras 5 — só estrutura no log, sem conteúdo de linha.
2. Resultado volta como inventário com "tem / não tem / anti-robô" por câmara; nenhuma coleta nova sem aprovação
   (base nova).
