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

## Respostas do usuário (C0)

| # | Pergunta | Resposta |
|---|---|---|
| P20 | Largura da ranhura × furo K | Ignorar: não importa para o cálculo (aplicado no PR #46) |
| 1 | Formato do PDF | Sempre o mesmo padrão ("Tabela de Raiação"); nem tudo é relevante |
| 2 | Banco duplo | Existe (geralmente MDDQ ou MDDZ). Pode ou não compartilhar motor; **no estudo inicial o banco duplo usa sempre 1 motor** |
| 3 | Polia do motor | Definida pela rotação do motor (polos e Hz), pela rotação exigida da máquina (**nunca menor**) e pela polia da máquina |
| 4 | Polia da máquina | 355 por padrão; entrada manual para máquina fora do padrão |
| 5 | Correia do banco 2 | Correia comum ao conjunto; no banco 2 a correia é **+1000 mm** |
| 6 | Tubo horizontal | Comprimento do tubo e motor invertido iguais para o conjunto |
| 7 | Saída | Cada caso salvo individualmente com todas as medidas, numa biblioteca completa referente ao PDF |
| 8 | Tela | Botão **"importar conjunto"**; depois os dados salvos podem ir para a aba de layout |

Lembrete: preparar as atualizações do **tutorial** (entrega C6).

## Estudo do PDF (exemplo enviado: "Tabela de Raiação", 1 página, PDF com texto)

O PDF tem texto selecionável (não é imagem), então dá para ler com posição de cada palavra.
Os títulos das colunas são verticais. A leitura localiza as colunas pelo título e lê as
linhas pela posição.

### O que é usado

| Onde | Campo | Uso |
|---|---|---|
| Cabeçalho | Diagrama-No., Observação (ex. "Moinho A"), Cliente, Data | Nome e identificação da biblioteca do conjunto |
| Título da coluna Acionamento | "60 Hz / 6 polos" | Rotação do motor: 120·f / polos = **1200 rpm** (síncrona, como na S0) |
| Linha | Modelo (MDDY, MDDQ, MDDZ, MDDP…) | Indica banco duplo |
| Linha | Passagem (T1, C1A gr., C2A…) | Nome do setup / caso |
| Linha | RPM | Rotação exigida da máquina (mínima) |
| Linha | Motor / kW | Potência → carcaça (catálogo WEG, por polos) |

### O que é ignorado
Orden Nº, Quantidade, Comprimento, Diâmetro, Parede grossa, Refrigeração, Raiação, Liso,
Rolos de alimentação, Redução, Raspadores, Observações.

### Regras deduzidas (a confirmar)

- **Polia do motor:** a menor das 14 polias com `rpm_motor · d / D ≥ rpm exigida`.
  No exemplo (1200 rpm, D 355):

  | rpm exigida | d mínimo | polia | rpm da máquina |
  |---|---|---|---|
  | 630 | 186,4 | 190 | 642,3 |
  | 530 | 156,8 | 160 | 540,8 |
  | 500 | 147,9 | 150 | 507,0 |
  | 460 | 136,1 | 140 | 473,2 |

- **Banco duplo com motor único:** na foto, RPM e Motor/kW ficam numa célula mesclada que
  cobre duas passagens (ex. C1A + C2A: 560 rpm, 45 kW). No texto do PDF a célula mesclada
  aparece só numa das linhas e a outra fica vazia. Proposta: linha de modelo duplo sem
  RPM/kW = banco 2 da linha acima (mesmo motor, mesma polia, correia + 1000).
- **Linhas sem acionamento** ("-", ex. MJZI C6 na foto) não geram setup.
- **Carcaça pela potência:** o catálogo atual só tem motores de 4 polos. O exemplo é de
  6 polos: falta a tabela kW × polos → carcaça (WEG W22). Pela linha do catálogo WEG, 45 kW
  em 6 polos é carcaça 280, fora das chapas (160–250).

### Arquivo de exemplo no repositório
O PDF enviado traz dados de cliente. Proposta: **não** versionar o original; os testes da
C1 usam um PDF sintético com o mesmo layout e dados fictícios.

## Estrutura da tela (confirmada: botão)

Na aba **Setups**, um botão **"importar conjunto"** abre a tela do conjunto por cima da
tela atual (que não muda):

1. carregar o PDF e revisar a tabela lida (linhas duvidosas marcadas);
2. correia comum + troca por linha, polia da máquina (355, editável);
3. gerar a biblioteca do conjunto;
4. escolher o método (45° / horizontal) e ver a altura única sugerida.

## Entregas

### C0: Definições — feita
Respostas do usuário às perguntas abaixo e um **PDF de exemplo** no repositório
(`data/exemplos/`), para os testes de leitura.

### C1: Leitura do PDF — feita
- `tensorcad/raiacao.py` (núcleo puro): recebe as palavras posicionadas e devolve cabeçalho
  (cliente, cidade, diagrama, data, observação, Hz e polos → rpm síncrona) e uma linha por
  passagem: modelo (sem espaços: "M D D Q" → MDDQ), passagem, RPM exigida, potência (kW),
  `duplo` (MDDQ/MDDZ) e se RPM/kW vieram de **célula mesclada**.
- Colunas achadas pelo título vertical (Modelo, Passagem, RPM, Motor / kW); o resto é
  ignorado. A tabela termina na legenda ("Posição:").
- Célula mesclada: valor centrado entre duas linhas vale para as duas (marcado).
- Valor ilegível fica vazio e gera aviso; nada é inventado. Sem as colunas obrigatórias o PDF
  é recusado ("não parece uma Tabela de Raiação").
- `tensorcad/leitor_pdf.py` (I/O): abre o PDF (arquivo ou bytes) com `pdfplumber`.
- Linha de comando: `tensorcad ler-pdf <arquivo.pdf>` mostra o que foi lido.
- Testes com `tests/dados/raiacao_sintetica.pdf` (dados fictícios, gerado por
  `gerar_raiacao_sintetica.py`): banco simples, banco duplo com RPM e kW mesclados, par duplo
  com kW separados e RPM mesclada, letras espaçadas e linha sem acionamento. O PDF real
  enviado também é lido sem erro (21 linhas), mas não está no repositório.
- Dependências: `pdfplumber` (também no `.exe`, testado no CI com o PDF sintético) e
  `reportlab` (só para gerar o PDF dos testes).

### C2: Botão "importar conjunto" — feita
- Botão **"importar conjunto (PDF)…"** no painel da biblioteca (aba Setups) abre a tela por
  cima; fecha com o botão, Esc ou clique fora. O setup individual não muda.
- "escolher PDF…" envia o arquivo ao servidor (`POST /api/ler_pdf`, em base64, até 8 MB) e
  mostra: observação, diagrama, cliente, data, motor (Hz / polos → rpm) e a tabela lida
  (#, modelo, passagem, RPM exigida, kW, banco simples/duplo, observação: célula mesclada ou
  sem acionamento). Linhas de banco duplo ficam marcadas na borda.
- PDF que não é Tabela de Raiação ou corrompido: mensagem com o nome do arquivo, sem tabela.

### C3: Geração dos setups em lote — feita
- `tensorcad/conjunto.py` (núcleo puro): `montar(linhas, parâmetros, potências, carcaças com
  chapa, ajustes)` aplica as regras acima e devolve um setup por motor (posição simples,
  banco 1, banco 2 ou duplo), as passagens sem acionamento e os avisos.
- `POST /api/conjunto`: linhas e cabeçalho lidos, correia comum, polia da máquina e rpm do
  motor (padrão: o do PDF) e ajustes por linha (`{indice: {correia, polia_motor}}`). Cada
  setup volta já calculado pela mesma rota do setup individual (`R_min/R_max`, sufixo e,
  no par com um motor, o banco 2), com os dados de origem em `conjunto` (diagrama,
  observação, passagens, modelo, RPM exigida, kW, polos, carcaça, posição).
- Tela: correia comum, polia da máquina (355, editável) e rpm do motor. A tabela mostra por
  linha: banco, setup (nome + sufixo), carcaça, polia do motor (auto ou trocada), rpm da
  máquina com o desvio (negativo em destaque), correia (vazia = a comum; L + 1000 no
  banco 2) e R_min/R_max. O cálculo refaz a cada mudança.
- Caixa de seleção por linha (todas marcadas ao ler; par com um motor marca as duas).
- **"gerar setups marcados na biblioteca"** grava os setups marcados na biblioteca da aba Setups (mesmo nome
  substitui, sem duplicar). **"salvar biblioteca do conjunto .json"** baixa
  `setups_<diagrama>_<observação>.json` (formato `tensorcad-setups`).
- Carcaça sem chapa (132, 280) gera o setup com aviso "chapa a preencher"; sem polia que
  atinja a rotação, a linha fica sem setup e com aviso.
- Exemplo (PDF sintético, L 5000, D 355, 1200 rpm): T1 banco 2 (polia 180, 608,5 rpm,
  −1,86 %, correia 6000), T2 banco 1 (5000), C1A+C2A duplo (170, 250S/M, 5000 + 6000),
  C7 simples (140, 473,2 rpm, aviso chapa 132); C6 sem acionamento.
- Testes: `tests/test_conjunto.py` (núcleo, tabela de potências, API) e o fluxo no
  navegador em `tests/test_conjunto_web.py`.

- Correção pós-teste: polia da máquina (vazio = 355) e rpm do motor (padrão = do PDF)
  por linha, como a polia do motor; o formulário fica só com a correia comum.

### C4: Altura única do conjunto — feita
- `tensorcad/altura_conjunto.py` (núcleo puro): para os setups e o método, procura a altura
  comum que **maximiza a menor folga entre todos** (o mesmo critério de cada caso, aplicado
  ao mínimo de todos). Faixa admissível = alturas em que todos têm folga ≥ 0.
  - tubo 45°: altura H; folga em mm nas ranhuras (0 % e 3 %); no motor único de banco
    duplo, também o curso entre os arcos R1 e R2 (como no caso individual).
  - tubo horizontal: altura do tubo; folga relativa de g e x (1 = meio dos cursos);
    comprimento do tubo e "motor invertido" valem para o conjunto todo.
- Motor sozinho no banco 2 (par com dois motores): conta a partir de **O2** (540 acima
  de O1), ou seja, o mesmo cálculo com o piso/laje 540 mais abaixo.
- Motor da base: o nome do catálogo quando existe (160M, 200L); carcaça "S/M" usa a
  **maior** (maior B: 250S/M → 250M; 225S/M → 225M). Carcaça sem chapa (132, 280) fica
  fora do cálculo e é listada.
- `POST /api/altura_conjunto`: método, setups (nome, carcaça, posição, R_min/R_max e, no
  duplo, R2_min/R2_max) e, no horizontal, comprimento do tubo e invertido. Devolve a
  altura, a folga mínima, as faixas e, por setup, motor, folga no conjunto, altura e folga
  próprias (do setup sozinho) e quem limita.
- Tela: seção **"Altura única do conjunto"** abaixo da tabela, com os setups marcados:
  método (45° / horizontal), botão **"calcular altura única"** (≈ 3 s; não recalcula a cada
  tecla) e a tabela por setup com o limitante em destaque. "Folga própria" negativa = o
  setup não cabe nem sozinho. Mudou seleção, correia ou método: o resultado anterior some.
- Exemplo (PDF sintético, L 5000): 45° → melhor H = 1.616,4, o par C1A+C2A não cabe nem
  sozinho (−12,75 mm, curso entre os arcos); sem ele, altura única com folga > 0.
  Horizontal (tubo 1500) → altura 1.574,9, faixa 1.511,4 a 1.597,5.
- Correção pós-teste (só apresentação): no horizontal a tabela mostra também, na altura
  única, g a 0 % / 3 % (mm), a **folga da porca** min(g − g_min, g_max − g) e a **folga em
  x** min(x, x_max − x) em mm, com a tensão que limita (ex.: C1A+C2A: g 128,0 / 51,0, porca
  21,0 (3 %), x 89,2 (3 %)); a folga relativa (critério) fica ao lado, com dica de
  conversão (× 60 mm no g, × x_max/2 no x). As mesmas colunas vão para a aba CONJUNTO.

### C5: Saídas — feita
Respostas do usuário: **projeto novo**, caso **"banco 2 (O2)"**, aba **CONJUNTO** no
`.xlsx` e projeto com o **nome do PDF**. A biblioteca do PDF continua a da C3 ("salvar
biblioteca do conjunto .json").
- **"levar para o layout (projeto novo)"** (seção da altura única, depois do cálculo): cria
  um projeto chamado `<diagrama>_<observação>` com um caso por setup marcado (fora os sem
  chapa), já com motor, carcaça, setup (sufixo e R travados), R2 no par com um motor e a
  altura única em H (45°) ou na altura do tubo (horizontal, com o comprimento e o
  "invertido" usados). O layout do projeto é o método escolhido. Se o projeto aberto tem
  casos preenchidos, pede confirmação antes de substituir. Vai para a aba Layout.
- **Caso a partir de O2** (motor sozinho no banco 2): campo `centro` do caso ("O1" padrão,
  "O2"). O cálculo (45° e horizontal) usa o piso/laje 540 mais abaixo, o desenho marca o
  centro como O2 e o formulário mostra o aviso "Banco 2 (motor sozinho): R a partir de O2".
  Não combina com o tensionamento para banco duplo (erro). Fica no `.json` e no `.xlsx`
  (título da aba do caso e `_entradas`).
- **Exportação:** com o switch de banco duplo do projeto ligado, só os casos com R2 são
  banco duplo (mesma regra da tela; antes a exportação exigia R2 em todos).
- **Aba CONJUNTO** (logo depois de PROJETO), quando o projeto veio de um conjunto: PDF
  (arquivo, cliente, diagrama, observação, data, Hz / polos), parâmetros comuns, método,
  altura única, folga mínima, faixa e uma linha por setup: caso, passagens, modelo, banco,
  RPM exigida, kW, carcaça, motor, polia, rpm da máquina, desvio %, correias, R e R2, folga
  na altura única e limitante; por fim os que ficaram fora do cálculo. Os valores são os do
  momento em que o conjunto foi levado para o layout.
- Testes: `tests/test_conjunto_saidas.py` e o fluxo no navegador em
  `tests/test_conjunto_web.py`.

### C6: Tutorial — feita (PR do T8)
Etapas novas no tutorial, sempre só ilustrativas (não leem arquivo, não chamam a API e não
alteram dados):
- "Limpar biblioteca" (aba Setups);
- "Importar conjunto (PDF)" (o botão);
- "Ler a Tabela de Raiação", "Setups por linha" e "Gerar, altura única e layout", com a
  tela do conjunto aberta por cima, vazia. A tela volta ao estado original ao sair.

Textos atualizados: o caso ativo (caso a partir de O2) e "Salvar e exportar" (aba
CONJUNTO). A etapa "Casos a partir de setups" passou para depois do caso ativo, a nova
ordem da tela.

### C7: PDF com as letras em curvas (sem texto) — feita
Pedido após o teste da v0.6.55: um PDF da Tabela de Raiação (impresso para PDF pelo
PDF-XChange, modo GDI) não era reconhecido. Esse PDF não tem texto: cada letra virou um
desenho (contornos preenchidos). O usuário escolheu **reconhecer as letras pelo formato**,
sem OCR e sem dependência nova.

- `tensorcad/glifos.py` (núcleo puro): contornos → letras → palavras posicionadas, no mesmo
  formato do `pdfplumber` (`Palavra`). O resto da leitura (`raiacao.interpretar`) é o mesmo.
  1. **Peças → letras:** furo vai para a letra que o contém (o, a, e, 0, 6…); pingo do i e
     acentos vão para a letra empilhada mais próxima; os dois pontos do ":" e as barras do
     "=" se juntam; o rabo do Q também.
  2. **Tamanho de referência:** altura das maiúsculas da linha (texto de pé) ou da coluna
     (texto girado).
  3. **Orientação:** letras vizinhas na mesma linha → texto de pé; na mesma coluna → texto
     girado 90° (títulos das colunas, lidos de baixo para cima). Letra solta segue as
     palavras alinhadas com ela (o "/" de "Motor / kW"); sem vizinhas, pelo formato.
  4. **Letra:** imagem 16×16 do contorno, suavizada, comparada com as letras de referência
     (mais próxima, também pelas proporções). Sem referência próxima: "?" (vira aviso de
     valor ilegível, nada é inventado).
  5. **Palavras:** vão entre letras maior que 0,40 da altura das maiúsculas separa palavras
     (0,60 entre algarismos: o "1" é estreito e um número não tem espaço dentro).
- Letras de referência: `tensorcad/glifos_referencia.json` (225 letras, ~90 kB), gerado
  por `scripts/gerar_glifos.py` a partir da Liberation Sans (métricas da Arial), Regular e
  Bold. O "1" e o "Q" da Arial diferem dos da Liberation: entram como formas extras tiradas
  do PDF real (`--extra`, só o formato; nem o PDF nem a posição das letras vão para o
  repositório).
- `leitor_pdf.py`: PDF com texto continua lido como antes; sem texto, usa as letras
  desenhadas; sem texto e sem desenho de letras: "o PDF não tem texto (página escaneada ou
  vazia)".
- **Comentários colados no PDF** (FreeText, ex. um "37" em vermelho sobre o kW de T5 no PDF
  real): não trocam o valor impresso; cada um sobre uma célula da tabela vira aviso ("anotação
  '37' sobre a coluna Motor / kW; o valor usado é o impresso ('45,0'), confira").
- `raiacao.py`: o fim do cabeçalho vem só dos títulos usados (Modelo, Passagem, RPM, kW), e
  palavras verticais do mesmo x mas longe do título (> 12 pt) não entram no título.
- Testes: `tests/dados/raiacao_sintetica_curvas.pdf`, o mesmo conteúdo do PDF sintético com
  as letras em curvas e um comentário "37"; tem de dar a mesma tabela do PDF com texto
  (`tests/test_glifos.py`). O `.exe` também é testado com ele no CI.
- PDF real enviado (não versionado): 15 linhas, todos os modelos, passagens, RPM e kW
  certos, inclusive células mescladas; cabeçalho completo. Esse PDF não traz Hz/polos
  (aviso) e tem o comentário "37" sobre T5 (aviso). Leitura em ~3 s.

## Respostas da rodada 2 (C0 fechada)

| # | Pergunta | Resposta |
|---|---|---|
| 1 | Modelos duplos | **MDDY e MDDP são bancos simples.** MDDQ e MDDZ são duplos |
| 2 | Motor compartilhado | No banco duplo (um motor), a **correia + 1000 fica com a primeira linha** do par |
| 3 | Polia | A menor que atinge a rotação exigida. **Uma rotação menor dentro de 2 % da exigida pode ser usada.** Polia trocável por linha |
| 4 | Carcaça pela potência | Tabela montada do print WEG W22 (`data/padrao/motores_potencia.csv`); 45 kW 6 polos = **250**. Linhas abertas para as chapas **132 e 280**, sem travar o código |
| 5 | PDF nos testes | PDF sintético, sem versionar o original |

### Regras para a C1–C3 (a partir das respostas)

- **Polia do motor (padrão):** a menor das 14 polias com
  `rpm_máquina = rpm_motor · d / D ≥ 0,98 · rpm exigida`. A tela mostra o desvio em % e
  permite trocar a polia.
  Ex. (1200 rpm, D 355): 630 → 190 (642,3; +1,95 %); 530 → 160 (540,8; +2,05 %);
  500 → 150 (507,0; +1,41 %); 460 → 140 (473,2; +2,88 %). Nenhum desses cai para uma
  polia menor: a de baixo daria −3,42 %, −4,33 %, −5,35 % e −3,00 %.
- **Banco duplo (MDDQ/MDDZ):** as duas linhas do par usam o mesmo motor e a mesma polia.
  A **primeira linha** do par recebe a correia `L + 1000` (banco 2, R2) e a segunda a
  correia `L` (banco 1, R1). Vira um setup com banco 2.
- **Banco simples (MDDY, MDDP e demais):** uma linha = um setup.
- **Par duplo com potências diferentes** (ex. T1 30 kW / T2 22 kW, RPM em comum): são
  **2 motores distintos**, cada linha vira um setup próprio (carcaças podem ser diferentes).
  Mesmo assim a **primeira linha do par** fica com a correia `L + 1000` (banco 2) e a segunda
  com `L`. Só o par com kW mesclado (um motor) vira um setup único com banco 2.
- **Carcaça:** `motores_potencia.csv` pela potência e polos; a chapa pelo número da carcaça.
  Sem chapa medida (132, 280) → setup criado com aviso "chapa a preencher", fora da
  altura única do conjunto.

## Perguntas para fechar a C0 (rodada 2)

1. **Modelos duplos:** quais códigos são banco duplo? MDDQ e MDDZ; e MDDY (o do PDF)?
2. **Motor compartilhado:** confirma a leitura "linha de modelo duplo sem RPM/kW = banco 2
   da linha acima", com a mesma polia e a mesma rotação?
3. **Polia:** a menor polia que atinge a rotação exigida? Há limite de rotação acima da
   exigida?
4. **Carcaça pela potência:** posso montar a tabela kW × polos → carcaça a partir do
   catálogo WEG W22 (marcada HIPÓTESE para sua conferência), ou você envia a tabela? E o que
   fazer com motor fora das chapas (ex. 45 kW 6 polos = 280)?
5. **PDF no repositório:** confirma usar um PDF sintético nos testes, sem versionar o
   original?
