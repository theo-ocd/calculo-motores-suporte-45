# Pendências e suposições

Toda suposição adotada no código fica registrada aqui. Itens marcados TODO geram
aviso em tempo de execução quando afetam um cálculo.

Fonte das pendências: `data/pendencias.csv` (também na aba `pendencias` da planilha).
Os IDs abaixo devem ficar sincronizados com o CSV (verificado em teste).

| id | Item | Impacto | Status |
|----|------|---------|--------|
| P1 | Confirmar carcaça do motor do desenho (160?) e e_apoio=20 mm | h de todos os casos | ABERTO |
| P2 | Confirmar lado das folgas 9 e 49 (ranhura 1 = lado do centro do arco?) | u_ini/u_fim e status | RESOLVIDO |
| P3 | Medir u_fim da ranhura 1, u_ini da ranhura 2 e largura real das ranhuras | Desenho CAD | RESOLVIDO (chapas 160–250 medidas) |
| P4 | Curso da ranhura (~49 mm) menor que o necessário R2086→R2161 (~83 mm) | Projeto da chapa | RESOLVIDO (chapa real: 155 mm) |
| P5 | Catálogo de motores (AC, HD, L, massa) — fabricante a definir | Desenho e interferência | ABERTO |
| P6 | Coordenadas X_O_cad/Y_O_cad do centro do arco | Exportação CAD | ABERTO |
| P7 | Dimensões da chapa (espessura, comprimento, largura) | Desenho CAD | ABERTO |
| P8 | Banco duplo: O2 fica acima de O1 (540 mm, corrigido de 500) | Banco duplo — posição de O2 | RESOLVIDO (acima) |
| P9 | Banco duplo: raios R2_min/R2_max do banco 2 | Banco duplo — R2_min/R2_max | RESOLVIDO (independentes do banco 1, por caso) |
| P10 | Banco duplo: critério de posição do motor único | Banco duplo — status e H recomendada | RESOLVIDO (≥ R1 de O1 e ≤ R2 de O2 a 0 % e 3 %, obrigatório: FORA_TENSIONAMENTO) |
| P11 | Tubo horizontal: origem e definição das cotas 1375, 65, 927, 1699, (248) e, invertido, 1120, 170, 2242, 93 | Tubo horizontal — referencial e dados | RESOLVIDO (cotas confirmadas) |
| P12 | Tubo horizontal: qual movimento faz o tensionamento de 0 % a 3 % (x ao longo do tubo, y nas barras roscadas ou ambos) | Tubo horizontal — graus de liberdade | RESOLVIDO (x e y ajustam juntos, fixo: altura do tubo) |
| P13 | Tubo horizontal: distância entre porcas g (30 a 150 mm) — entre quais faces e se depende de espessura de porca e chapa | Tubo horizontal — status FORA_PORCAS | RESOLVIDO (pilha: tubo + 2 porcas de 27,5 + g + chapa de 15 + H) |
| P14 | Tubo horizontal: limites de x ao longo do tubo e dimensões por carcaça (altura do motor sobre a chapa, normal e invertido) | Tubo horizontal — tabela por carcaça | RESOLVIDO (H pelo padrão WEG, curso em x pelo comprimento do tubo informado) |
| P15 | Tubo horizontal: R1839 e R2349 são os arcos do banco 1 e do banco 2 (banco duplo)? | Tubo horizontal — banco duplo | RESOLVIDO (sim, só neste caso) |
| P16 | Tubo horizontal: com g = 65 e H = 250 o centro do motor fica 910 abaixo da laje e o desenho mostra 927 (com H = 225 daria 935) — qual carcaça está no desenho? | Tubo horizontal — caso de referência | RESOLVIDO (carcaça 250, chapa do desenho 15 mm alta: vale 910) |
| P17 | Tubo horizontal invertido: qual ponto do tubo é o fixo de projeto e de onde se mede 1120 (fundo da laje → fundo da chapa?) | Tubo horizontal — motor invertido | RESOLVIDO (altura do tubo recomendada pelo cálculo, mesmo ponto de referência, invertido com carcaça 180) |
| P18 | Tubo horizontal: x medido de onde (linha de centro?) e interferência = chapa com A + 75 dentro do comprimento do tubo? | Tubo horizontal — limites em x | RESOLVIDO (x da linha de centro, chapa A + 75 dentro do curso do tubo) |
| P19 | Tubo horizontal: critério da altura recomendada e da posição (g, x) em cada tensão | Tubo horizontal — altura recomendada | RESOLVIDO (x ≥ 0 sem trocar de lado, folga relativa divide o tensionamento entre g e x) |
| P20 | Ranhura × furo K: a largura da ranhura deve ser ≥ furo K do pé (regra atual) ou ≥ diâmetro do parafuso (K15→M12, K19→M16, K24→M20)? | 45° — status INCOMPATIVEL de 160, 200 e 250 | RESOLVIDO (ignorar: a largura da ranhura não entra no cálculo) |

Pendência do repositório (fora do CSV): licença (LICENSE provisório, TODO).

Correspondência com as pendências iniciais da especificação: 1 → P1; 2 → P2/P3;
3 → P5/P7; 4 → P6.

## Suposições adotadas (F1 — modelo de dados)

- **S1 — `carcacas_compat`**: lista separada por vírgula. Um item igual à carcaça é
  compatível; um item só numérico (ex. `160`) aceita todas as carcaças desse número
  (`160M`, `160L`). Lista vazia = nenhuma carcaça compatível.
- **S2 — CH-REF `carcacas_compat = 160M,160L`**: derivado da hipótese de carcaça 160
  (pendência 1). Espessura, comprimento e largura da chapa: vazios (TODO).
- **S3 — REF-4 (h=150)**: a tabela `casos` não tem override de `h`. Representado como
  motor `IEC-132S-4P` (H=132) com `e_apoio_override=18` → h=150. Como 132S não está
  em `carcacas_compat` de CH-REF, o caso será marcado INCOMPATIVEL na verificação de
  ranhuras (F3), mas a geometria é calculada normalmente.
- **S4 — ranhuras.csv** sem linhas (coordenadas reais desconhecidas, pendência 2).
- **S5 — TR-REF `R_nom`** vazio (não informado). `R_alvo` de cada caso é obrigatório
  na prática; se vazio, usar `R_nom` (definido no processamento, F4).
- **S6 — `e_apoio` e `e_apoio_override` ≥ 0**; `theta` em (0°, 90°).
- **S7 — `potencia_kw`** vazio na semente IEC (não fornecido).
- **S8 — `X_O_cad/Y_O_cad`** vazios em M-REF (pendência 4); a exportação CAD usa 0,0
  com aviso.

## Atualização — dados semente revisados (branch feature/dados-semente-planilha)

Substitui S2, S3, S4 e S5 acima:
- `casos.csv` ganhou `h_override` (prioridade sobre H + e_apoio) e `descricao`;
  REF-4 agora é `IEC-160L-4P` com `h_override=150` (S3 obsoleta).
- `R_alvo` aceita `min|nom|max` (da transmissão) ou número. `nom` com `R_nom` vazio
  é ERRO de validação (caso não calculável).
- `carcacas_compat` usa `|` como separador (S1 mantida quanto ao prefixo numérico).
- Ranhuras: `u_ini` obrigatório só na ranhura 1 e `u_fim` só na ranhura 2 (as pontas
  internas podem ficar vazias). Valores de CH-REF calibrados com hipótese P2.
- Coluna `origem` (MEDIDO|CALCULADO|HIPOTESE|TODO|IEC-REF-VALIDAR) em chapas, ranhuras
  e montagens. Registro com origem TODO/HIPOTESE gera AVISO listando células vazias.
  Campos obrigatórios continuam obrigatórios mesmo com origem=TODO (confirmado pelo usuário).
- Pendências P1–P7 do usuário consolidadas na tabela do topo deste arquivo.

## Suposições adotadas (F3 — ranhuras)

- **S9 — Sem ranhuras cadastradas** para (chapa, carcaça): status OK com AVISO e folgas
  vazias (não há como verificar). Ordem de verificação: carcaça → folgas (a largura da ranhura não entra — P20).
- **S10 — Calibração**: as folgas medidas determinam apenas `u_ini` da ranhura 1 e
  `u_fim` da ranhura 2 (únicas pontas usadas no cálculo). O comprimento de cada
  ranhura é opcional; sem ele as pontas internas ficam vazias (TODO, pendência P3).
- **S11 — Seleção de chapas**: usa o ponto P (`a_ref`, `b_ref`) da montagem para todas
  as chapas avaliadas e `e_apoio`/`theta` de cada chapa.
- **S12 — Precedência de status** (confirmada pelo usuário): SEM_SOLUCAO (geometria) prevalece sobre o status das
  ranhuras; nos demais casos vale o status das ranhuras (INCOMPATIVEL → FORA_RANHURA →
  OK). Mensagens das ranhuras são somadas à mensagem do resultado.

## Protótipo F6 (motor 180)

- P1 resolvida: motor do desenho é carcaça 180, h = 180 medido do topo da chapa (e_apoio = 0).
  Os dados da M-REF/CH-REF (160L + e_apoio 20) dão o mesmo h e foram mantidos para os
  testes de referência; o protótipo usa `data/padrao/` (CH-180).
- **S13 — Cota recomendada**: a que maximiza a menor folga entre R_min e R_max (varredura
  de 1 mm + seção áurea). Quando inviável, a mesma cota dá o menor déficit.
- **S14 — dx_L = 358.44 (CH-180)**: derivado da calibração; confirmar no desenho da chapa.

## Chapa CH-180 real (desenho do usuário)

- Ao longo da chapa, a partir da ponta baixa: 110 | ranhura 155 | 124 | ranhura 155 | 91
  (= 635). 155 é o comprimento total da ranhura. As folgas são medidas da borda externa do
  furo do motor ao fim da ranhura.
- Validação: em H = 1646, a folga de cima a 0 % é 16,30 (desenho: 16) e a de baixo a 3 %
  é 40,64 (desenho: 41); centro do motor a 216,53 do tubo (desenho: 217). Confirma
  dx 358,44 e dy 45.
- Critério: a 0 % a folga de cima é bloqueante (inserção das correias); a 3 %, a de baixo
  (deslizar para baixo). O cálculo exige todas as folgas ≥ 0, incluindo as das pontas
  internas, quando conhecidas.
- Pendente: largura das ranhuras (por isso a carcaça 180 aparece como PARCIAL).

## Banco duplo — esboço (branch feature/banco-duplo)

Atrás do switch: desligado, nada muda. Detalhes em docs/banco_duplo.md.

- O2 fica 540 mm **acima** de O1 (P8, confirmado; corrigido de 500 após o teste da 0.6.37).
- R2_min e R2_max são entradas por caso, **independentes** do banco 1 (P9, confirmado).
- Motor único: a 0 % e a 3 %, o centro deve ficar a ≥ R1 de O e ≤ R2 de O2 (P10,
  confirmado). Sem trecho entre os arcos, gera **aviso**.
- Obrigatório (confirmado): sem trecho entre os arcos, o caso fica FORA_TENSIONAMENTO. O curso
  entra como folga na H recomendada.
- Suposição: o curso (mm ao longo da chapa) é tratado como mais uma folga na maximização da
  folga mínima.
- O centro dos raios O passa a se chamar O1 no desenho e na interface.

## Layout tubo horizontal (branch feature/tubo-horizontal)

Roteiro em docs/tubo_horizontal.md. T0: definições confirmadas e P11–P18 respondidas. A altura do tubo funciona como o H do
45°: entrada opcional, com faixa admissível e altura recomendada pelo cálculo.

## Setups em conjunto — C3 (branch feature/sc-c3-gerar)

Regras confirmadas na C0 (docs/setups_conjunto.md). Decisões de implementação da C3, para
conferência:

- **Nome do setup** vem da passagem: espaços viram "-" e pontos saem ("C1A gr." → `C1A-gr`);
  par com um motor junta as duas com "+" (`C1A+C2A`). O sufixo `-<d>-<L>` continua igual.
- **Polia da máquina manual:** a API do setup deixou de recusar polia da máquina fora da
  lista (resposta 4 da rodada 1: entrada manual para máquina fora do padrão). A polia do
  motor continua presa às 14 da lista.
- **Par com dois motores:** o motor da primeira linha guarda o R calculado com `L + 1000`
  como R_min/R_max e é marcado `posicao = banco2`. **Resposta (C4):** esse motor é
  posicionado em relação a **O2** (só o arco do banco 2 vale para ele).
- **Par com RPM diferentes** (não deveria acontecer): usa a maior e avisa.
- **Par em que só uma linha tem acionamento:** vira setup único na posição da linha (1ª =
  banco 2 com `L + 1000`), com aviso.
- **Polia trocada abaixo do limite de 2 %:** aceita, com aviso (a troca é do usuário).
- Carcaça "S/M" do catálogo ("250S/M", "225S/M"). **Resposta (C4):** o layout usa o
  **maior** (250M, 225M).
- Botão "importar conjunto (PDF)…" ficou maior, em largura total e no verde do app
  (preenchido), separado dos botões da biblioteca (pedido após o teste da v0.6.51).
- Seleção por linha (confirmada): caixa em cada linha com setup; todas marcadas ao ler o
  PDF; o par com um motor marca e desmarca as duas linhas juntas; "gerar" e "salvar" usam
  só as marcadas.

## Setups em conjunto — C4 (branch feature/sc-c4-altura)

Decisões de implementação, para conferência:

- **Motor da base:** a base só tem os motores de referência IEC 4 polos (um ou dois por
  carcaça). As medidas da chapa/pé dependem da carcaça (IEC 60072), não dos polos, então o
  motor 6 polos do PDF usa o IEC da mesma carcaça. "S/M" → o de maior B (confirmado: maior).
- **Horizontal:** comprimento do tubo e motor invertido são os mesmos para o conjunto todo.
- **Folga do conjunto:** a mesma de cada caso (mm no 45°, relativa no horizontal); a
  altura maximiza a menor delas. Setup que não cabe nem sozinho aparece com folga própria
  negativa e impede a faixa.
- **Cálculo sob demanda** (botão), não a cada tecla: leva ≈ 3 s com 8 setups.

## Setups em conjunto — C5 (branch feature/sc-c5-saidas)

Respostas do usuário: projeto novo; caso "banco 2 (O2)"; aba CONJUNTO; projeto com nome do
PDF. Decisões de implementação, para conferência:

- A altura única vai arredondada a 0,1 mm para o campo de altura do projeto.
- A aba CONJUNTO guarda os valores do momento em que o conjunto foi levado ao layout (não
  recalcula se os casos forem editados depois).
- Caso a partir de O2 e tensionamento para banco duplo não se combinam (erro no caso).
- Correção na exportação: banco duplo só nos casos com R2 (era em todos com o switch
  ligado, o que recusava projetos mistos).
- Nenhum caso pode se chamar CONJUNTO num projeto que veio de um conjunto (nome da aba).

### Correção pós-teste — folga em mm na altura única (tubo horizontal)

Pedido do usuário: ver em mm quanto sobra de rosca/curso na altura única. **Só
apresentação; o critério da altura não mudou** (continua a folga relativa, P19).

- Tabela da altura (só horizontal): "g 0 % / 3 % (mm)", "folga da porca (mm)" =
  min(g − g_min, g_max − g) e "folga em x (mm)" = min(x, x_max − x), a menor entre 0 % e
  3 %, com a tensão que limita entre parênteses (ex.: "21,0 (3 %)"); a coluna de critério
  passou a "folga relativa" (1 = meio do curso, 0 = no limite; em mm, relativa × 60 no g e
  relativa × x_max/2 no x). 45° sem mudança.
- Mesmas colunas na aba CONJUNTO do .xlsx (g 0 %, g 3 %, folga da porca e tensão, folga em
  x e tensão) antes da folga relativa; no 45° a coluna da folga passa a dizer "(mm)".
- Os valores em mm são os da altura única exata (não arredondada a 0,1 mm).

### Correção pós-teste — polia da máquina e rpm do motor por linha (C3)

Pedido do usuário: a polia da máquina e o rpm do motor passam a ser escolhidos em cada
linha da tabela; o formulário fica só com a correia comum.

- Linha sem valor próprio: polia da máquina 355 (1º valor de `transmissao.csv`) e rpm do
  motor do PDF ("PDF (1.200)" na lista). rpm só da lista WEG 60 Hz; polia da máquina livre
  (> 0), como antes.
- Par com um motor: o valor vale para as duas linhas (como a polia do motor).
- PDF sem rpm: não é mais erro do formulário; cada linha mostra "rpm do motor não lido no
  PDF: escolha na linha" e não gera setup até escolher.
- A polia automática do motor é refeita com a polia da máquina e o rpm da linha.
- Aba CONJUNTO: colunas "polia máquina" e "rpm motor" por setup; o bloco de parâmetros
  mostra os padrões.

### Correção pós-teste — aba Layout e biblioteca

- **Layout:** a lista "Setups (biblioteca)" saiu de entre os casos e o "Caso ativo" e foi
  para baixo do formulário (antes de "Carcaças"). "+ novo caso" não leva mais o formulário
  para baixo de todos os setups.
- **Limpar biblioteca** (aba Setups, pedido do usuário): apaga todos os setups da
  biblioteca deste navegador para recomeçar outro projeto, após confirmação que lembra de
  salvar o .json antes. Os casos já criados guardam a sua cópia do setup e ficam como estão
  (aparecem com o aviso de setup fora da biblioteca, como ao abrir em outro computador).

### Ajustes visuais da aba Setups (pedido após o teste da v0.6.55)

- Abas Setups/Layout no mesmo lugar nas duas telas, junto a "posição do motor". Na aba
  Setups, sem a barra do projeto, as informações (dados, versão, conexão) vão para a direita.
- Coluna da biblioteca larga: ocupa a sobra da tela, com a lista em colunas e a altura da
  tela. Formulário com até 540 px e resultado com até 400 px.
- Botões da biblioteca quebram linha em vez de cortar. "limpar biblioteca" em vermelho,
  como "limpar memória".
- Resultado do setup compacto: rótulo e valor na mesma linha.
- O botão **tutorial** estava no PR #45 (T8), que ainda não tinha sido mergeado. Por isso não
  aparecia na v0.6.55. Mergeado junto com estes ajustes.

### PDF com as letras em curvas (C7, pedido após o teste da v0.6.55)

Detalhes em `docs/setups_conjunto.md` (C7). Suposições e limites:

- **Fonte:** as referências são da Liberation Sans (métricas iguais às da Arial, formas
  quase iguais), mais o "1" e o "Q" da Arial tirados do PDF real. Outra fonte (ex. Calibri)
  pode ler letras erradas. Nesse caso o valor fica "?" ou errado; a tela de revisão do
  conjunto continua sendo o lugar de conferir.
- **Uma página**, como o leitor com texto. Letras de 3 a 15 pt.
- **Comentário colado sobre a tabela** (ex. "37" sobre o kW de T5): só aviso, vale o valor
  impresso. Confirmado pelo usuário após a v0.6.57: "manter só como aviso por enquanto".
- Leitura de ~3 s no PDF real (contra < 1 s com texto).
- numpy e Pillow passaram a ser dependências declaradas (já vinham com pandas e
  pdfplumber). fontTools só no `dev` (gerar as referências e o PDF de teste).

### Correções pedidas após o teste da v0.6.57 (v0.8)

- **Hz/polos ausentes no PDF:** 6 polos e 60 Hz (1.200 rpm), com aviso. Seletor 60/50 Hz
  na tela do conjunto; a lista de rpm das linhas segue a frequência (50 Hz: 750, 1.000,
  1.500 e 3.000 rpm, rotação síncrona = a de 60 Hz × 5/6). O formulário de setups aceita
  as duas listas.
- **Carcaça nunca vazia** (catálogo WEG W22): potência fora do catálogo usa a carcaça da
  próxima potência acima (aviso); polos sem tabela usam a de 6 polos (aviso; o catálogo
  carregado só tem VI polos). Só fica vazia acima da maior potência (440 kW). A carcaça é
  trocável por linha. Suposição: "carga modificada individualmente em cada linha" = a
  **carcaça** da linha (confirmar).
- **Aba Layout:** "Setups (biblioteca)" e "Carcaças" recolhem com um clique, como
  "Dimensões". Não guarda o estado entre aberturas (como Dimensões).
- **Banco duplo com 2 motores:** ver `docs/banco_duplo.md`. Suposições: o caso atual vira
  o banco 1 e o novo caso o banco 2 (nome `<nome>-B2`, mesma carcaça de início); a H comum
  sem H informada é a de maior folga mínima dos dois; a planilha grava essa H como
  informada.
- **Versões:** a partir desta, 0.8.<número do PR> (pedido do usuário).


### Correções pedidas após o teste da v0.8.58 (v0.8.59)

- **Banco duplo por caso** e **gêmeo único** entre 1 e 2 motores: ver
  `docs/banco_duplo.md`. Suposição: com "1 motor", o gêmeo já criado **fica** na lista
  como caso separado (não é apagado), para religar sem perder dados; ele também entra na
  exportação como caso separado. Se o gêmeo devesse sumir com "1 motor", mudar em
  `umMotor` (`projeto.js`).
- Caso 16 sem banco duplo após importar o conjunto: era R2 mal preenchido (confirmado pelo
  usuário); nada a mudar.
- **Tabela do conjunto:** textos longos quebram dentro da célula (observação, banco,
  setup, R_min/R_max, cabeçalho do PDF com o aviso de Hz/polos), em vez de passar da borda.
