"use strict";
// tensorcad — importar conjunto: botão na aba Setups abre a tela por cima.
// C2: lê o PDF da Tabela de Raiação no servidor (/api/ler_pdf) e mostra para revisão.
// C3: correia comum + trocas por linha → setups do conjunto (/api/conjunto), gravados na
//     biblioteca ou num arquivo próprio do conjunto.
// C4: altura única do conjunto (/api/altura_conjunto) para os setups marcados.
// Usa os globais de app.js ($, obter, fmt, numero) e Setups.

const Conjunto = (() => {
  let leitura = null; // último resultado de /api/ler_pdf
  let resultado = null; // último resultado de /api/conjunto
  let ajustes = {}; // {indice: {correia, polia_motor, polia_maquina, rpm_motor, carcaca}}
  let polias = [];
  let rpms = []; // rpm do motor (WEG 60 Hz); 50 Hz vem de resultado.parametros
  let desmarcados = new Set();
  let altura = null; // último resultado de /api/altura_conjunto // setups fora da gravação, pela 1ª linha (indices[0])
  let timer = null;

  const ROTULOS = [
    ["observacao", "Observação"],
    ["diagrama", "Diagrama"],
    ["cliente", "Cliente"],
    ["data", "Data"],
  ];
  const POSICAO = { simples: "simples", duplo: "duplo (1 motor)", banco1: "banco 1", banco2: "banco 2" };

  function abrir() {
    $("conjunto").hidden = false;
    $("btn-conjunto-pdf").focus();
  }
  function fechar() {
    $("conjunto").hidden = true;
    $("btn-conjunto").focus();
  }
  const aberto = () => !$("conjunto").hidden;

  function erro(msg) {
    const el = $("conjunto-erro");
    el.textContent = msg || "";
    el.hidden = !msg;
  }

  function item(dl, rotulo, valor) {
    const d = document.createElement("div");
    const dt = document.createElement("dt");
    const dd = document.createElement("dd");
    dt.textContent = rotulo;
    dd.textContent = valor;
    d.append(dt, dd);
    dl.append(d);
  }

  function observacaoLeitura(ln) {
    const obs = [];
    if (!ln.tem_acionamento) obs.push("sem acionamento: não gera setup");
    if (ln.rpm_mesclado && ln.kw_mesclado) obs.push("RPM e kW mesclados com a linha vizinha");
    else if (ln.rpm_mesclado) obs.push("RPM mesclada com a linha vizinha");
    else if (ln.kw_mesclado) obs.push("kW mesclado com a linha vizinha");
    return obs;
  }

  const setupDaLinha = (indice) =>
    resultado ? resultado.setups.find((s) => s.indices.includes(indice)) || null : null;

  // correia da linha: banco 2 do par com um motor fica na 1ª linha
  function correiaDaLinha(s, indice) {
    if (!s) return null;
    if (s.posicao === "duplo") return indice === s.indices[0] ? s.correia_banco2 : s.correia;
    return s.correia;
  }

  function celula(tr, conteudo, cls = "") {
    const td = document.createElement("td");
    if (conteudo instanceof Node) td.append(conteudo);
    else td.textContent = conteudo;
    if (cls) td.className = cls;
    tr.append(td);
    return td;
  }

  function seletorPolia(ln, s) {
    const sel = document.createElement("select");
    sel.dataset.indice = ln.indice;
    sel.setAttribute("aria-label", `polia do motor, ${ln.passagem}`);
    const auto = document.createElement("option");
    auto.value = "";
    auto.textContent = s && s.polia_automatica && s.polia_motor ? `auto (${fmt(s.polia_motor, 0)})` : "auto";
    sel.append(auto);
    for (const d of polias) {
      const op = document.createElement("option");
      op.value = String(d);
      op.textContent = fmt(d, 0);
      sel.append(op);
    }
    const escolhida = ajustes[ln.indice]?.polia_motor;
    sel.value = escolhida ? String(escolhida) : "";
    sel.addEventListener("change", () => {
      const v = sel.value ? Number(sel.value) : null;
      // par com um motor: a polia vale para as duas linhas
      for (const i of s ? s.indices : [ln.indice]) {
        ajustes[i] = { ...(ajustes[i] || {}), polia_motor: v };
      }
      agendar();
    });
    return sel;
  }

  // polia da máquina e rpm do motor: por linha; no par com um motor valem para as duas
  function ajustar(ln, s, campo, v) {
    for (const i of s ? s.indices : [ln.indice]) ajustes[i] = { ...(ajustes[i] || {}), [campo]: v };
    agendar();
  }

  const doSetup = (ln, s, campo) =>
    (s ? s.indices : [ln.indice]).map((i) => ajustes[i]?.[campo]).find((v) => v != null) ?? null;

  function campoPoliaMaquina(ln, s) {
    const inp = document.createElement("input");
    inp.inputMode = "decimal";
    inp.dataset.indice = ln.indice;
    inp.dataset.campo = "polia_maquina";
    inp.setAttribute("aria-label", `polia da máquina, ${ln.passagem}`);
    const propria = doSetup(ln, s, "polia_maquina");
    inp.value = propria ? String(propria) : "";
    inp.placeholder = s && s.polia_maquina ? fmt(s.polia_maquina, 0) : "355";
    inp.addEventListener("change", () => {
      const v = numero(inp.value);
      ajustar(ln, s, "polia_maquina", Number.isFinite(v) && v > 0 ? v : null);
    });
    return inp;
  }

  function seletorRpm(ln, s) {
    const sel = document.createElement("select");
    sel.dataset.indice = ln.indice;
    sel.dataset.campo = "rpm_motor";
    sel.setAttribute("aria-label", `rpm do motor, ${ln.passagem}`);
    const pdf = leitura && leitura.cabecalho.rpm_sincrona;
    const par = resultado && resultado.parametros;
    const padrao = par && par.rpm_motor;
    const auto = document.createElement("option");
    auto.value = "";
    auto.textContent = padrao ? `${pdf && pdf === padrao ? "PDF" : "padrão"} (${fmt(padrao, 0)})` : "escolha";
    sel.append(auto);
    for (const r of (par && par.rpms_motor) || rpms) {
      const op = document.createElement("option");
      op.value = String(r);
      op.textContent = fmt(r, 0);
      sel.append(op);
    }
    const escolhido = doSetup(ln, s, "rpm_motor");
    sel.value = escolhido ? String(escolhido) : "";
    sel.addEventListener("change", () => ajustar(ln, s, "rpm_motor", sel.value ? Number(sel.value) : null));
    return sel;
  }

  function seletorCarcaca(ln, s) {
    const sel = document.createElement("select");
    sel.dataset.indice = ln.indice;
    sel.dataset.campo = "carcaca";
    sel.setAttribute("aria-label", `carcaça, ${ln.passagem}`);
    const auto = document.createElement("option");
    auto.value = "";
    auto.textContent = s.carcaca_automatica && s.carcaca ? `auto (${s.carcaca})` : "auto";
    sel.append(auto);
    for (const c of (resultado && resultado.parametros.carcacas) || []) {
      const op = document.createElement("option");
      op.value = c;
      op.textContent = c;
      sel.append(op);
    }
    const escolhida = doSetup(ln, s, "carcaca");
    sel.value = escolhida || "";
    sel.addEventListener("change", () => ajustar(ln, s, "carcaca", sel.value || null));
    return sel;
  }

  function campoCorreia(ln, s) {
    const inp = document.createElement("input");
    inp.inputMode = "decimal";
    inp.dataset.indice = ln.indice;
    inp.setAttribute("aria-label", `correia, ${ln.passagem}`);
    const propria = ajustes[ln.indice]?.correia;
    inp.value = propria ? String(propria) : "";
    const c = correiaDaLinha(s, ln.indice);
    inp.placeholder = c ? fmt(c, 0) : "";
    inp.addEventListener("change", () => {
      const v = numero(inp.value);
      ajustes[ln.indice] = { ...(ajustes[ln.indice] || {}), correia: Number.isFinite(v) && v > 0 ? v : null };
      agendar();
    });
    return inp;
  }

  const chave = (s) => s.indices[0];
  const marcado = (s) => !desmarcados.has(chave(s));

  function caixaSelecao(ln, s) {
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.dataset.indice = ln.indice;
    cb.setAttribute("aria-label", `gerar setup ${s.nome}`);
    cb.checked = marcado(s);
    cb.addEventListener("change", () => {
      if (cb.checked) desmarcados.delete(chave(s));
      else desmarcados.add(chave(s));
      altura = null; // a seleção mudou: altura anterior não vale
      render();
    });
    return cb;
  }

  function render() {
    const dl = $("conjunto-cabecalho");
    const corpo = $("conjunto-linhas").tBodies[0];
    const avisos = $("conjunto-avisos");
    dl.replaceChildren();
    corpo.replaceChildren();
    avisos.replaceChildren();
    $("conjunto-parametros").hidden = !leitura;
    const gerar = resultado ? resultado.setups.filter((s) => s.setup) : [];
    const sel = gerar.filter(marcado);
    $("btn-conjunto-gerar").disabled = !sel.length;
    $("btn-conjunto-salvar").disabled = !sel.length;
    const todos = $("conjunto-todos");
    todos.disabled = !gerar.length;
    todos.checked = gerar.length > 0 && sel.length === gerar.length;
    todos.indeterminate = sel.length > 0 && sel.length < gerar.length;
    $("conjunto-resumo").textContent = resultado
      ? `${sel.length} de ${gerar.length} setup(s) marcados` +
        (resultado.setups.length > gerar.length ? `, ${resultado.setups.length - gerar.length} sem polia` : "") +
        (resultado.ignoradas.length ? `; sem acionamento: ${resultado.ignoradas.join(", ")}` : "")
      : "";
    renderAltura();
    if (!leitura) {
      $("conjunto-arquivo").textContent = "nenhum arquivo lido";
      return;
    }
    const c = leitura.cabecalho;
    $("conjunto-arquivo").textContent = `${leitura.nome_arquivo || "PDF"} — ${leitura.linhas.length} linha(s)`;
    for (const [k, r] of ROTULOS) if (c[k]) item(dl, r, c[k]);
    const par = resultado && resultado.parametros;
    item(
      dl,
      "Motor",
      c.rpm_sincrona
        ? `${c.frequencia_hz} Hz / ${c.polos} polos → ${fmt(c.rpm_sincrona, 0)} rpm`
        : par
          ? `Hz / polos não lidos: padrão ${par.polos} polos / ${fmt(par.frequencia_hz, 0)} Hz → ${fmt(par.rpm_motor, 0)} rpm`
          : "Hz / polos não lidos",
    );
    for (const a of [...leitura.avisos, ...(resultado ? resultado.avisos : [])]) {
      const li = document.createElement("li");
      li.textContent = a;
      avisos.append(li);
    }
    for (const ln of leitura.linhas) {
      const s = setupDaLinha(ln.indice);
      const tr = document.createElement("tr");
      tr.dataset.indice = ln.indice;
      if (!ln.tem_acionamento) tr.classList.add("sem-acionamento");
      if (ln.duplo) tr.classList.add("par-duplo");
      if (s && s.setup && !marcado(s)) tr.classList.add("desmarcada");
      celula(tr, s && s.setup ? caixaSelecao(ln, s) : "", "sel");
      celula(tr, String(ln.indice), "num");
      celula(tr, ln.modelo || "—");
      celula(tr, ln.passagem);
      celula(tr, ln.rpm == null ? "—" : fmt(ln.rpm, 0), "num");
      celula(tr, ln.potencia_kw == null ? "—" : fmt(ln.potencia_kw, 1), "num");
      celula(tr, s ? POSICAO[s.posicao] : ln.duplo ? "duplo" : "simples");
      const st = s && s.setup ? `${s.setup.nome}${s.setup.sufixo}` : s ? s.nome : "—";
      celula(tr, st);
      celula(tr, s ? seletorCarcaca(ln, s) : "—");
      celula(tr, s ? campoPoliaMaquina(ln, s) : "—");
      celula(tr, s ? seletorRpm(ln, s) : "—");
      celula(tr, s ? seletorPolia(ln, s) : "—");
      const td = celula(
        tr,
        s && s.rpm_maquina != null ? `${fmt(s.rpm_maquina, 1)} (${s.desvio >= 0 ? "+" : ""}${fmt(s.desvio * 100, 2)} %)` : "—",
        "num",
      );
      if (s && s.desvio != null && s.desvio < 0) td.classList.add("desvio-neg");
      celula(tr, s ? campoCorreia(ln, s) : "—");
      let r = "—";
      if (s && s.setup) {
        const b2 = s.posicao === "duplo" && ln.indice === s.indices[0];
        r = b2
          ? `${fmt(s.setup.banco2.R2_min, 2)} / ${fmt(s.setup.banco2.R2_max, 2)}`
          : `${fmt(s.setup.R_min, 2)} / ${fmt(s.setup.R_max, 2)}`;
      }
      celula(tr, r, "num");
      const obs = [...observacaoLeitura(ln), ...(s ? s.avisos : [])];
      celula(tr, obs.join("; "), s && s.avisos.length ? "aviso-linha" : "");
      corpo.append(tr);
    }
  }

  const metodo = () => document.querySelector("input[name='conjunto-metodo']:checked").value;

  function renderAltura() {
    const sec = $("conjunto-altura");
    const marcados = resultado ? resultado.setups.filter((s) => s.setup && marcado(s)) : [];
    sec.hidden = !resultado;
    $("btn-conjunto-altura").disabled = !marcados.length;
    $("btn-conjunto-layout").disabled = !(altura && altura.altura != null);
    for (const el of sec.querySelectorAll(".so-conj-horizontal")) el.hidden = metodo() !== "horizontal";
    const msg = $("conjunto-altura-msg");
    const tab = $("conjunto-altura-tabela");
    const corpo = tab.tBodies[0];
    corpo.replaceChildren();
    msg.className = "conjunto-altura-msg";
    if (!altura) {
      msg.textContent = marcados.length ? "" : "marque ao menos um setup";
      tab.hidden = true;
      return;
    }
    const mm = altura.metodo === "45";
    const fol = (v) => (v == null ? "sem solução" : mm ? `${fmt(v, 2)} mm` : fmt(v, 2));
    const nomeH = mm ? "H" : "altura do tubo";
    let txt = altura.mensagem;
    if (altura.altura != null) {
      txt =
        `${altura.ok ? "Altura única" : "Melhor altura (não atende todos)"}: ${nomeH} = ${fmt(altura.altura, 1)} mm` +
        ` · folga mínima ${fol(altura.folga_minima)}` +
        (altura.faixas.length
          ? ` · faixa admissível ${altura.faixas.map(([a, b]) => `${fmt(a, 1)} a ${fmt(b, 1)}`).join("; ")}`
          : "") +
        `. ${altura.mensagem}`;
    }
    if (altura.excluidos.length) {
      txt += ` · fora do cálculo: ${altura.excluidos.map((x) => `${x.nome} (${x.motivo})`).join("; ")}`;
    }
    msg.textContent = txt;
    msg.classList.add(altura.ok ? "ok" : "falha");
    tab.hidden = !altura.setups.length;
    // cabeçalho por método: no horizontal, as folgas em mm (porca e curso no tubo)
    const cab = tab.tHead.rows[0];
    cab.replaceChildren();
    const th = (t, num = true) => {
      const el = document.createElement("th");
      el.textContent = t;
      if (num) el.className = "num";
      cab.append(el);
    };
    th("Setup", false);
    th("Banco", false);
    th("Motor", false);
    if (mm) {
      th("Folga no conjunto");
    } else {
      th("g 0 % / 3 % (mm)");
      th("folga da porca (mm)");
      th("folga em x (mm)");
      th("folga relativa");
    }
    th("Altura própria");
    th(mm ? "Folga própria" : "folga relativa própria");
    const dicaH = $("conjunto-altura-dica-h");
    const ref = altura.setups.find((x) => x.detalhe_mm);
    dicaH.hidden = mm;
    dicaH.textContent = mm
      ? ""
      : "Folga da porca = min(g − g_min, g_max − g); folga em x = min(x, x_max − x); entre parênteses, a tensão que limita. " +
        "Folga relativa (critério da altura, P19): 1 = meio do curso, 0 = no limite; em mm, relativa × " +
        `${ref ? fmt(ref.detalhe_mm.meio_curso_g, 0) : "60"} mm no g e relativa × x_max/2 no x.`;
    const comTensao = (v, t) => (v == null ? "—" : `${fmt(v, 1)} (${t})`);
    for (const x of altura.setups) {
      const tr = document.createElement("tr");
      if (x.limitante) tr.classList.add("limitante");
      celula(tr, x.nome);
      celula(tr, POSICAO[x.posicao] || x.posicao);
      celula(tr, x.motor_id || "—");
      if (!mm) {
        const d = x.detalhe_mm;
        celula(tr, d ? d.g.map((g) => (g == null ? "—" : fmt(g, 1))).join(" / ") : "—", "num");
        const tg = celula(tr, d ? comTensao(d.folga_porca, d.tensao_porca) : "—", "num");
        if (d && d.folga_porca != null && d.folga_porca < 0) tg.classList.add("desvio-neg");
        const tx = celula(tr, d ? comTensao(d.folga_x, d.tensao_x) : "—", "num");
        if (d && d.folga_x != null && d.folga_x < 0) tx.classList.add("desvio-neg");
        if (d) tx.title = `x 0 % / 3 %: ${d.x.map((v) => (v == null ? "—" : fmt(v, 1))).join(" / ")} mm; x_max ${fmt(d.x_max, 1)} mm`;
      }
      const td = celula(tr, fol(x.folga), "num");
      if (x.folga == null || x.folga < 0) td.classList.add("desvio-neg");
      celula(tr, x.altura_propria == null ? "—" : `${fmt(x.altura_propria, 1)} mm`, "num");
      const tp = celula(tr, x.folga_propria == null ? "—" : fol(x.folga_propria), "num");
      if (x.folga_propria != null && x.folga_propria < 0) tp.classList.add("desvio-neg");
      corpo.append(tr);
    }
  }

  async function calcularAltura(ev) {
    if (ev) ev.preventDefault();
    if (!resultado) return;
    const setups = resultado.setups
      .filter((s) => s.setup && marcado(s))
      .map((s) => ({
        nome: `${s.setup.nome}${s.setup.sufixo}`,
        carcaca: s.carcaca,
        posicao: s.posicao,
        R_min: s.setup.R_min,
        R_max: s.setup.R_max,
        banco2: s.posicao === "duplo" && s.setup.banco2
          ? { R2_min: s.setup.banco2.R2_min, R2_max: s.setup.banco2.R2_max }
          : null,
      }));
    const corpo = {
      metodo: metodo(),
      setups,
      comprimento_tubo: $("conjunto-comprimento").value.trim() || null,
      invertido: $("conjunto-invertido").checked,
    };
    const div = document.querySelector("#conjunto-altura-form .campo");
    div.classList.remove("invalido");
    div.querySelector(".erro-campo").textContent = "";
    $("btn-conjunto-altura").disabled = true;
    $("conjunto-altura-msg").textContent = "calculando…";
    try {
      altura = await obter("/api/altura_conjunto", { method: "POST", body: JSON.stringify(corpo) });
    } catch (e) {
      altura = null;
      const campos = e.campos || {};
      if (campos.comprimento_tubo) {
        div.classList.add("invalido");
        div.querySelector(".erro-campo").textContent = campos.comprimento_tubo;
      }
      renderAltura();
      $("conjunto-altura-msg").textContent = Object.values(campos).join("; ") || e.message;
      $("conjunto-altura-msg").classList.add("falha");
      return;
    }
    renderAltura();
  }

  // C5: projeto novo no Layout com um caso por setup e a altura única
  const r2 = (x) => (x == null ? "" : String(Math.round(x * 100) / 100));
  function nomeDoConjunto() {
    const c = leitura.cabecalho;
    return [c.diagrama, c.observacao].filter(Boolean).join("_").replace(/[^\w\-. ]+/g, "-") || "CONJUNTO";
  }

  function levarParaLayout() {
    if (!altura || altura.altura == null || !resultado) return;
    const porNome = new Map(
      resultado.setups.filter((s) => s.setup && marcado(s)).map((s) => [`${s.setup.nome}${s.setup.sufixo}`, s]),
    );
    const biblioteca = Setups.lista();
    const casos = [];
    const linhas = [];
    for (const x of altura.setups) {
      const s = porNome.get(x.nome);
      if (!s) continue;
      const st = s.setup;
      const daBib = biblioteca.find((b) => `${b.nome}${b.sufixo}` === x.nome);
      const duplo = s.posicao === "duplo" && st.banco2;
      const caso = {
        caso_id: x.nome,
        carcaca: (s.carcaca || "").match(/^\d+/)?.[0] || "",
        motor_id: x.motor_id,
        R_min: r2(st.R_min),
        R_max: r2(st.R_max),
        R2_min: duplo ? r2(st.banco2.R2_min) : "",
        R2_max: duplo ? r2(st.banco2.R2_max) : "",
        setup: JSON.parse(JSON.stringify(daBib || st)),
        centro: s.posicao === "banco2" ? "O2" : "O1",
      };
      casos.push(caso);
      linhas.push({
        caso_id: x.nome,
        passagens: s.passagens,
        modelo: s.modelo,
        posicao: s.posicao,
        rpm_exigida: s.rpm_exigida,
        potencia_kw: s.potencia_kw,
        carcaca: s.carcaca,
        motor_id: x.motor_id,
        polia_maquina: s.polia_maquina,
        rpm_motor: s.rpm_motor,
        polia_motor: s.polia_motor,
        rpm_maquina: s.rpm_maquina,
        desvio: s.desvio,
        correia: s.correia,
        correia_banco2: s.correia_banco2,
        R_min: st.R_min,
        R_max: st.R_max,
        R2_min: duplo ? st.banco2.R2_min : null,
        R2_max: duplo ? st.banco2.R2_max : null,
        folga: x.folga,
        limitante: x.limitante,
        ...(x.detalhe_mm
          ? {
              g_0: x.detalhe_mm.g[0],
              g_3: x.detalhe_mm.g[1],
              folga_porca: x.detalhe_mm.folga_porca,
              tensao_porca: x.detalhe_mm.tensao_porca,
              folga_x: x.detalhe_mm.folga_x,
              tensao_x: x.detalhe_mm.tensao_x,
            }
          : {}),
      });
    }
    if (!casos.length) return;
    const horizontal = altura.metodo === "horizontal";
    const ok = Projeto.deConjunto({
      nome: nomeDoConjunto(),
      layout: horizontal ? "horizontal" : "inclinado_45",
      altura: Math.round(altura.altura * 10) / 10,
      comprimento_tubo: horizontal ? $("conjunto-comprimento").value.trim() : "",
      invertido: horizontal && $("conjunto-invertido").checked,
      casos,
      conjunto: {
        nome_arquivo: leitura.nome_arquivo,
        cabecalho: leitura.cabecalho,
        parametros: resultado.parametros,
        metodo: altura.metodo,
        altura: altura.altura,
        faixas: altura.faixas,
        folga_minima: altura.folga_minima,
        mensagem: altura.mensagem,
        setups: linhas,
        excluidos: altura.excluidos,
      },
    });
    if (!ok) return;
    fechar();
    Setups.mostrarAba("layout");
  }

  function marcar(erros) {
    for (const div of document.querySelectorAll("#conjunto-parametros .campo")) {
      const msg = erros[div.dataset.campo];
      div.classList.toggle("invalido", Boolean(msg));
      div.querySelector(".erro-campo").textContent = msg || "";
    }
  }

  function agendar() {
    clearTimeout(timer);
    timer = setTimeout(calcular, 250);
  }

  async function calcular() {
    clearTimeout(timer);
    if (!leitura) return;
    const corpo = {
      linhas: leitura.linhas,
      cabecalho: leitura.cabecalho,
      correia: $("conjunto-correia").value.trim(),
      frequencia_hz: Number($("conjunto-frequencia").value),
      ajustes,
    };
    if (!corpo.correia) {
      resultado = null;
      marcar({ correia: "informe a correia comum" });
      render();
      return;
    }
    try {
      resultado = await obter("/api/conjunto", { method: "POST", body: JSON.stringify(corpo) });
      altura = null; // setups recalculados: altura anterior não vale
      marcar({});
    } catch (e) {
      resultado = null;
      marcar(e.campos || {});
      if (!Object.keys(e.campos || {}).length) erro(e.message);
    }
    render();
  }

  function base64(buf) {
    const bytes = new Uint8Array(buf);
    let bin = "";
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return btoa(bin);
  }

  async function lerArquivo(arq) {
    erro("");
    resultado = null;
    ajustes = {};
    desmarcados = new Set();
    altura = null;
    $("conjunto-arquivo").textContent = `lendo ${arq.name}…`;
    try {
      const pdf = base64(await arq.arrayBuffer());
      leitura = await obter("/api/ler_pdf", {
        method: "POST",
        body: JSON.stringify({ nome: arq.name, pdf_base64: pdf }),
      });
    } catch (e) {
      leitura = null;
      erro(e.campos && e.campos.pdf ? `${arq.name}: ${e.campos.pdf}` : `${arq.name}: ${e.message}`);
    }
    if (leitura) $("conjunto-frequencia").value = leitura.cabecalho.frequencia_hz === 50 ? "50" : "60";
    render();
    if (leitura) await calcular();
  }

  const prontos = () =>
    resultado ? resultado.setups.filter((s) => s.setup && marcado(s)).map((s) => s.setup) : [];

  function gerar() {
    const lista = prontos();
    if (!lista.length) return;
    const { criados, trocados } = Setups.importar(lista);
    Projeto.aviso(`conjunto: ${criados} setup(s) novos, ${trocados} substituído(s) na biblioteca`);
  }

  function salvarArquivo() {
    const lista = prontos();
    if (!lista.length) return;
    const c = leitura.cabecalho;
    const base = [c.diagrama, c.observacao].filter(Boolean).join("_") || "conjunto";
    const nome = `setups_${base.replace(/[^\w.-]+/g, "-")}.json`;
    Setups.baixar(lista, nome);
    Projeto.aviso(`biblioteca do conjunto salva: ${nome} (${lista.length} setup(s))`);
  }

  async function iniciar() {
    $("btn-conjunto").addEventListener("click", abrir);
    $("btn-conjunto-fechar").addEventListener("click", fechar);
    $("btn-conjunto-pdf").addEventListener("click", () => $("arquivo-conjunto").click());
    $("arquivo-conjunto").addEventListener("change", (ev) => {
      const arq = ev.target.files[0];
      ev.target.value = "";
      if (arq) lerArquivo(arq);
    });
    $("conjunto-correia").addEventListener("input", agendar);
    $("conjunto-frequencia").addEventListener("change", () => {
      // rpm escolhidos são da outra frequência: voltam ao padrão
      for (const a of Object.values(ajustes)) a.rpm_motor = null;
      agendar();
    });
    $("conjunto-todos").addEventListener("change", (ev) => {
      desmarcados = new Set();
      altura = null;
      if (!ev.target.checked && resultado) for (const s of resultado.setups) desmarcados.add(chave(s));
      render();
    });
    $("conjunto-altura-form").addEventListener("submit", calcularAltura);
    $("btn-conjunto-layout").addEventListener("click", levarParaLayout);
    for (const el of document.querySelectorAll("input[name='conjunto-metodo'], #conjunto-invertido, #conjunto-comprimento")) {
      el.addEventListener(el.type === "radio" || el.type === "checkbox" ? "change" : "input", () => {
        altura = null;
        renderAltura();
      });
    }
    $("btn-conjunto-gerar").addEventListener("click", gerar);
    $("btn-conjunto-salvar").addEventListener("click", salvarArquivo);
    $("conjunto").addEventListener("click", (ev) => {
      if (ev.target === $("conjunto")) fechar(); // clique fora da caixa
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && aberto()) fechar();
    });
    try {
      const t = await obter("/api/transmissao");
      polias = t.polia_motor || [];
      rpms = t.rpm_motor || [];
    } catch (_e) {
      polias = [];
      rpms = [];
    }
    render();
  }

  return { iniciar, leitura: () => leitura, resultado: () => resultado };
})();
