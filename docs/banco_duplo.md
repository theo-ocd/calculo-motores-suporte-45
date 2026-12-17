# Tensionamento para banco duplo

Branch `feature/banco-duplo`, a partir de `feature/interface-web`. Ligado/desligado por
um switch no painel **Projeto** da interface web. Desligado, nada muda nos cálculos.## Modelo (P8–P10 confirmados pelo usuário)

O primeiro centro dos arcos passa a se chamar **O1**, no mesmo padrão de O2.

- **O2**: segundo centro de arcos, **540 mm acima** de O1 (corrigido de 500 após o teste da 0.6.37). É fixo, igual a x_tubo e y_piso
  (`Contexto.dy_banco2`) — P8.
- **Raios do banco 2**: R2_min (0 %) e R2_max (3 %), informados por caso e
  **independentes** do banco 1 — P9.
- **Motor único** (P10, obrigatório): em cada tensão, o centro do motor deve ficar a uma
  distância **≥ R1** de O1 e **≤ R2** de O2 (0 %: R1_min/R2_min; 3 %: R1_max/R2_max).
  Ao longo da chapa, isso define um **trecho** (curso, em mm) entre o arco R1 (ponta alta,
  posição do banco 1) e o arco R2 (ponta baixa).

### Efeito no cálculo (com o switch ligado)

- A **faixa admissível de H** é a interseção da faixa das ranhuras com as alturas em que
  o curso, a 0 % e a 3 %, é ≥ 0.
- A **H recomendada** maximiza a menor folga, agora incluindo o curso como mais uma folga
  (mm ao longo da chapa). Por isso, a "folga mínima" pode ser o curso.
- **Status**: se as ranhuras admitem alguma H e o curso não, o caso fica
  **FORA_TENSIONAMENTO** (amarelo). Precedência: SEM_SOLUCAO > INCOMPATIVEL >
  FORA_RANHURA > FORA_TENSIONAMENTO > OK.

Referência: CH-180, R1 2086/2161 (sem H informada; sem banco duplo, a H recomendada é 1634,32).

| R2_min / R2_max | status | faixa de H | H recomendada | folga mínima |
|---|---|---|---|---|
| 2660 / 2740 | OK | 1606,55–1661,47 | 1634,32 | 28,56 (ranhuras) |
| 2610 / 2690 | OK | 1606,55–1661,47 | 1616,86 | 10,57 (curso a 0 %) |
| 2603 / 2683 | OK | 1606,55–1658,19 | 1609,49 | 3,01 (curso) |
| 2600 / 2680 | FORA_TENSIONAMENTO | — | 1606,33 | −0,23 (curso) |

Com O2 a 540: sobre os arcos R1 em H = 1646, a distância a O2 é 2602,35 (0 %) e 2674,73 (3 %).



## Onde está

- Núcleo puro: `src/tensorcad/banco_duplo.py` (`ConfigBancoDuplo`, `curso_minimo`, `resolver`,
  `avaliar`). A restrição entra por `projeto.resolver_caso(..., restricao)`.
- API: `POST /api/calcular` aceita `banco_duplo: {ativo, R2_min, R2_max}` e devolve
  `banco_duplo`: por tensão, dist_O2, folga_R2, d_R1, d_R2, curso e dentro, além dos
  avisos. Em `/api/saude`, o valor sai em `fixos.dy_banco2`.
- Desenho: camada **tensionamento banco duplo**, com o octógono O2, a cota de 540, os arcos R2_min/R2_max,
  os raios O2 → motor (amarelos sem trecho) e o trecho admissível do centro (traço grosso).
- Projeto `.json`: `banco_duplo` (projeto) e `R2_min/R2_max` (por caso), campos
  opcionais. Arquivos antigos continuam abrindo.

- Planilha `.xlsx`: bloco "Tensionamento para banco duplo" na aba do caso, com status e H
  calculados com a restrição. A aba oculta `_entradas` guarda R2_min/R2_max.

## 1 motor ou 2 motores (v0.8)

Pedido do usuário: com o tensionamento para banco duplo ligado, cada caso escolhe
**1 motor** ou **2 motores** (botões logo abaixo do switch).

- **1 motor** (o que existia): uma carcaça; em cada tensão, o centro do motor fica a ≥ R1
  de O1 e ≤ R2 de O2 (trecho entre os arcos). R2_min/R2_max ficam no próprio caso.
- **2 motores** (resposta do usuário: "dois casos ligados"): um caso por motor, cada um
  com a sua carcaça. O caso atual fica como banco 1 (R a partir de O1) e é criado o caso
  `<nome>-B2` (R a partir de O2, com os R2 que estavam no caso). Os dois ficam ligados pela
  marca `par` no projeto e usam **a mesma H**:
  - sem H informada: a H que maximiza a menor folga dos dois motores (o mesmo critério da
    altura única do conjunto, `altura_conjunto.resolver`, com os dois casos);
  - com H informada: a H informada (já é do projeto, vale para os dois).
  - O mesmo vale para o tubo horizontal (altura do tubo comum).
- Tela: "ir para o outro motor" troca de caso; a lista marca os dois com ⇄; o resumo
  mostra "H comum dos 2 motores" e a folga de cada motor nessa H. Voltar para "1 motor"
  desfaz o par (os dois casos continuam). Excluir um caso do par desfaz o par.
- API: `POST /api/calcular` e `/api/calcular_horizontal` aceitam `par` (o outro caso:
  carcaca, motor_id, R_min, R_max, centro, ajustes, caso_id) e devolvem `altura_par`
  (altura, informada, ok, faixas, folga_minima, folgas por caso, mensagem). Os centros do
  par precisam ser diferentes; `par` não combina com o motor único entre os arcos.
- Exportação `.xlsx`: os casos do par saem com a H comum (como H informada) e o título da
  aba diz "banco duplo com 2 motores: mesma altura do caso …". O par só vale com o switch
  do banco duplo ligado.

## Banco duplo por caso e gêmeo único (v0.8.59)

Pedido do usuário após testar a v0.8.58:

- O switch **"Tensionamento para banco duplo" é do caso ativo** (fica na seção "Caso
  ativo"); ligar ou desligar afeta só esse caso. No par de 2 motores, vale para os dois
  casos do par. A altura H do apoio continua do projeto.
- **Gêmeo único:** "2 motores" cria o caso gêmeo só uma vez. "1 motor" deixa o gêmeo como
  caso separado (continua marcado com o mesmo `par`, mas fora do par: `dois_motores`
  falso); voltar a "2 motores" religa o mesmo gêmeo. Trocar 1/2 várias vezes não cria
  `-B2-2`, `-B2-3`… (erro da v0.8.58). Excluir um caso do par ou duplicar não leva o par.
- **Projeto (.json, versão 1):** cada caso ganha `banco_duplo` e `dois_motores`; o
  `banco_duplo` do projeto deixou de ser gravado. Arquivo anterior (sem os campos no caso):
  o switch do projeto vale para os casos com R2 ou com `par`, e `par` significa 2 motores
  (como era). A exportação `.xlsx` segue a mesma regra.

## Fora do escopo por enquanto

- Banco duplo na CLI (`caso`, `lote`).
