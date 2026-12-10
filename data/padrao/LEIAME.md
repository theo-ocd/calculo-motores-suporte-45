# Chapas padrão por carcaça — `chapas_carcaca.csv`

Uma linha por carcaça. Os valores são lidos dos prints de cada chapa. Formato: UTF-8,
separador `;` e decimal `.`. Medidas em mm.

## Esquema (vista do desenho; a chapa sobe da ponta baixa L para a ponta alta)

```
                                      ponta alta
                                     /   ┐
                                    /    │ dist_ranhura_topo
                        ranhura 1  ▓▓    ┘ ┐
                  (lado dos raios) ▓▓      │ comprimento_ranhura
                                  /        ┘ ┐
                                 /           │ dist_entre_ranhuras
                     ranhura 2  ▓▓           ┘ ┐
                                ▓▓             │ comprimento_ranhura
                               /               ┘ ┐
                              /                  │ dist_L_ranhura
           ponta baixa (L)   ●                   ┘
                             │ dy_L_tubo (L acima do tubo)
            tubo de apoio ○──┘
                          └─ dx_L_tubo ─┘ (horizontal, do centro do tubo até L)
```

A soma ao longo da chapa tem que fechar com o comprimento total:

`dist_L_ranhura + 2·comprimento_ranhura + dist_entre_ranhuras + dist_ranhura_topo = comprimento_chapa`

A tolerância é de 0,5 mm. Se a soma não fechar, o programa indica erro na linha da carcaça.

## Colunas

| coluna | obrigatória | descrição |
|--------|-------------|-----------|
| carcaca | sim | tamanho da carcaça (`160`, `180`, ...); `180` vale para 180M e 180L |
| theta_deg | sim | inclinação da chapa (graus) |
| e_apoio | sim | topo da chapa → plano dos pés do motor; 0 se o pé apoia direto na chapa (h = H + e_apoio) |
| comprimento_chapa | sim | comprimento total da chapa ao longo da inclinação |
| dx_L_tubo | sim | distância horizontal do centro do tubo de apoio até a ponta baixa L; positiva quando L fica do lado oposto ao centro dos raios (como no desenho) |
| dy_L_tubo | sim | distância vertical do centro do tubo até L; positiva quando L fica acima do tubo |
| dist_L_ranhura | sim | da ponta baixa L até o início da ranhura mais próxima (ranhura 2) |
| comprimento_ranhura | não* | comprimento de cada ranhura, ao longo da chapa |
| dist_entre_ranhuras | não* | do fim da ranhura 2 ao início da ranhura 1 (vão entre elas) |
| dist_ranhura_topo | sim | do fim da ranhura 1 até a ponta alta da chapa |
| largura_ranhura | não | largura da ranhura (informativa, não entra no cálculo — P20) |
| origem | sim | MEDIDO, CALCULADO, HIPOTESE ou TODO |
| observacao | não | texto livre |

\* Para o cálculo bastam as pontas externas, ou seja, `dist_L_ranhura` e `dist_ranhura_topo`.
Se só um entre `comprimento_ranhura` e `dist_entre_ranhuras` for informado, o outro é
deduzido pela soma.

Linhas com todas as medidas vazias são modelos a preencher. O programa as ignora e mostra
um aviso.

## Chapas medidas (160 a 250)

Todas as carcaças do catálogo têm chapa. Cadeia a partir da ponta baixa L:

| carcaça | cadeia (L → ranhura 2 → vão → ranhura 1 → topo) | total | dx / dy L → tubo | largura ranhura |
|---|---|---|---|---|
| 160 | 95 \| 160 \| 95 \| 160 \| 115 | 625 | 351 / 52 | 14 |
| 180 | 110 \| 155 \| 124 \| 155 \| 91 | 635 | 358,44 / 45 | 16 |
| 200 | 106 \| 176 \| 142 \| 176 \| 81 | 681 | 372,60 / 30,50 | 18 |
| 225 | 139 \| 175 \| 181 \| 175 \| 86 | 756 | 330 / 30 | 20 |
| 250 | 98 \| 180 \| 226 \| 180 \| 83 | 767 | 372,56 / −11,93 | 22 |

Fonte: planilha `medidas_chapas_45` preenchida pelo usuário; a CH-180 vem do desenho
(dx 358,44 e dy 45 validados pelas folgas 16 e 41 em H = 1646). Na 250 a ponta baixa L fica
11,93 abaixo do centro do tubo (dy negativo).

A largura da ranhura é só informativa: não entra no cálculo nem é comparada com o furo K do
pé do motor (pendência P20, decisão do usuário).

## tubo_horizontal.csv (layout tubo horizontal, T0)

São parâmetros do layout, um por linha (`parametro;valor;unidade;origem;observacao`), e não
dependem da carcaça. Os dados por carcaça vêm do catálogo de motores (padrão WEG):
**H** (centro do motor → base dos pés) e **A** (furação transversal ao eixo).

Pilha vertical, do tubo ao centro do motor (motor normal, acima do tubo):

```
 centro do motor ─┐
                  │ H                    (padrão WEG da carcaça)
 base do motor ───┤
                  │ espessura_chapa      15
 ── chapa ────────┤
                  │ espessura_porca      27,5
                  │ g (entre porcas)     30 < g < 150
                  │ espessura_porca      27,5
 topo do tubo ────┘  ← altura_tubo abaixo do topo da laje (motor normal; entrada opcional,
                  │     o cálculo recomenda)
                  │ espessura_tubo       80 (fora da pilha)
 fundo do tubo ───   ← altura_tubo com o motor invertido
```

Centro do motor abaixo do topo da laje:
`altura_tubo − 2·espessura_porca − g − espessura_chapa − H` (altura até o topo do tubo).
Com o motor invertido, a pilha vai para baixo a partir do fundo do tubo (altura até o fundo):
`altura_tubo + 2·espessura_porca + g + espessura_chapa + H`.

Em x, medido da linha de centro, o motor desloca junto com a chapa ao longo do tubo. A
chapa ocupa `A + acrescimo_furacao` e precisa caber no curso:
`|x| + (A + acrescimo_furacao)/2 ≤ comprimento_tubo / 2`.


## motores_potencia.csv (setups em conjunto, C0)

Potência × polos → carcaça, para achar a carcaça do motor a partir da linha do PDF
(`Motor / kW` e o título da coluna, ex. "60 Hz / 6 polos"). Uma linha por potência:
`polos;potencia_kw;carcaca;origem;observacao`.

- Hoje só **6 polos** (VI polos do catálogo técnico WEG W22, print enviado pelo usuário).
  Ex.: 37 kW → 225S/M, **45 kW → 250S/M**, 75 kW → 280S/M.
- A carcaça vem como no catálogo (`225S/M`, `132M/L`). A chapa é escolhida pelo número
  (225 → CH-225).
- Carcaças sem chapa medida (132, 280) têm linha aberta em `chapas_carcaca.csv`: geram aviso
  "a preencher" e não travam o cálculo das demais.
