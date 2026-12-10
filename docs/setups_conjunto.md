# Setups em conjunto: roteiro de desenvolvimento

Branch de integração: `feature/setups-conjunto`, criada a partir de `feature/setups`.
Cada entrega vira uma branch `feature/sc-<entrega>` com PR para `feature/setups-conjunto`.
O merge só acontece com CI verde e conferência do usuário. **Qualquer decisão que afete o
código é confirmada com o usuário antes.**

## Objetivo (pedido do usuário)

Dentro da aba **Setups**, uma área nova (sub-abas ou botão) para tratar um **conjunto** de
motores de uma vez:

1. **Ler um PDF** com as informações de todos os motores e velocidades.
2. O usuário escolhe **um tamanho de correia comum ao conjunto**, com opção de **alterar
   individualmente** por motor.
3. Com os setups criados, o usuário escolhe o **método de cálculo** (tubo inclinado 45° ou
   tubo horizontal) e o programa **sugere uma altura de fixação única** para a estrutura
   inteira.

O setup individual de hoje (S1–S5) continua como está.

## Proposta de estrutura da tela (a confirmar, C0)

Aba **Setups** com três sub-abas:

| Sub-aba | Conteúdo |
|---|---|
| **Setup individual** | a tela atual, sem mudança |
| **Importar conjunto** | carregar o PDF, revisar a tabela lida, correia comum + exceções por linha, gerar os setups |
| **Altura do conjunto** | escolher os setups do conjunto, o método (45° / horizontal) e ver a altura única sugerida |

## Entregas

### C0: Definições — em andamento
Respostas do usuário às perguntas abaixo e um **PDF de exemplo** no repositório
(`data/exemplos/`), para os testes de leitura.

### C1: Leitura do PDF
Extrair do PDF a tabela de motores (carcaça/modelo, potência, rpm, polia, velocidade da
máquina…) para uma estrutura tipada. Precisa de uma biblioteca de PDF nova (ex. `pypdf` ou
`pdfplumber`), que também entra no build do `.exe`. Linhas que não forem lidas com
segurança aparecem marcadas para revisão manual; nada é inventado.

### C2: Sub-abas na aba Setups
Navegação Setup individual | Importar conjunto | Altura do conjunto. O setup individual não
muda.

### C3: Geração dos setups em lote
Tabela revisável com uma linha por motor do PDF, correia comum aplicada a todas, troca
individual por linha, R_min/R_max calculados pela mesma fórmula da S1. Gera todos os setups
de uma vez na biblioteca, com nome e sufixo como hoje.

### C4: Altura única do conjunto
Para os setups escolhidos e o método (45° ou horizontal), calcular a interseção das faixas
admissíveis de cada um e sugerir a altura que **maximiza a menor folga entre todos**
(mesmo critério usado hoje por caso). Se a interseção for vazia, mostrar quais setups
impedem e por quanto.

### C5: Saídas
O conjunto vira casos no layout escolhido (com a altura única informada) e entra no `.xlsx`
com uma tabela-resumo do conjunto. Biblioteca e `.json` guardam o conjunto.

## Perguntas para fechar a C0

1. **PDF:** pode enviar um exemplo? Quais colunas ele traz (modelo/carcaça, potência, rpm,
   polia do motor, velocidade da máquina…)? É sempre o mesmo formato (mesmo fornecedor)?
2. **Polia do motor:** vem do PDF, ou é escolhida pelo usuário / calculada pela
   velocidade da máquina desejada?
3. **Polia da máquina:** continua fixa em 355 para todo o conjunto?
4. **Banco duplo:** o conjunto pode ter banco 2 (correia comum também para o banco 2)?
5. **Altura única no horizontal:** comprimento do tubo e motor invertido valem iguais
   para todo o conjunto?
6. **Saída:** o resultado do conjunto deve virar casos no layout (um por setup) além da
   tabela-resumo?
7. **Tela:** concorda com as três sub-abas acima, ou prefere um botão "importar conjunto"
   que abre a tela por cima?
