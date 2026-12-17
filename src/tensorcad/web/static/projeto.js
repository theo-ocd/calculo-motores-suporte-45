"use strict";
// tensorcad — projeto com vários casos (W4): lista de casos, rascunho no navegador,
// salvar/abrir .json (formato tensorcad-projeto v1) e exportar .xlsx.
// Opções de layout (T1): "inclinado_45" (casos na raiz do projeto, como antes) e
// "horizontal" (casos e parâmetros próprios em p.horizontal); cada uma com sua lista.
// Usa os globais de app.js ($, estado, aoTrocarCarcaca, agendarCalculo, obter, numero).

const Projeto = (() => {
  const FORMATO = "tensorcad-projeto";
  const VERSAO = 1;
  const LAYOUTS = ["inclinado_45", "horizontal"];
  const CHAVE_RASCUNHO = "tensorcad.projeto.v1";
  let p = null;
  let carregando = false;
  let timerRascunho = null;
  let timerAviso = null;

  const copia = (o) => JSON.parse(JSON.stringify(o));
  const texto = (v) => (v === null || v === undefined ? "" : String(v));
  const primeiraCarcaca = () => (estado.carcacas.find((c) => carcacaCalculavel(c)) || {}).carcaca || "";

  function casoVazio(nome) {
    return { caso_id: nome, carcaca: primeiraCarcaca(), motor_id: null, R_min: "", R_max: "",
      R2_min: "", R2_max: "", ajustes: { chapa: {}, motor: {} }, centro: "O1", par: null,
      banco_duplo: false, dois_motores: false, _status: "" };
  }
  function horizontalVazio() {
    return { altura_tubo: "", comprimento_tubo: "", invertido: false, ativo: 0, casos: [casoVazio("th-1")] };
  }
  function novoProjeto() {
    return { formato: FORMATO, versao: VERSAO, nome: "PROJETO", layout: "inclinado_45", cota: "",
      ativo: 0, casos: [casoVazio("caso-1")], horizontal: horizontalVazio() };
  }
  // lista de casos da opção de layout em uso (o projeto, no 45°; p.horizontal, no tubo horizontal)
  const L = () => (p.layout === "horizontal" ? p.horizontal : p);
  const ativo = () => L().casos[L().ativo];

  function nomeLivre(base) {
    const usados = new Set(L().casos.map((c) => c.caso_id.toLowerCase()));
    if (!usados.has(base.toLowerCase())) return base;
    for (let i = 2; ; i++) if (!usados.has(`${base}-${i}`.toLowerCase())) return `${base}-${i}`;
  }

  // ---------------------------------------------------------------- avisos e downloads
  function aviso(msg, tipo = "info", ms = 4500) {
    const el = $("aviso");
    el.textContent = msg;
    el.dataset.tipo = tipo;
    el.hidden = false;
    clearTimeout(timerAviso);
    timerAviso = setTimeout(() => (el.hidden = true), ms);
  }
  function baixar(blob, nome) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = nome;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }
  const nomeArquivo = () => (p.nome || "projeto").replace(/[^\w\-. ]/g, "_").trim() || "projeto";

  // ---------------------------------------------------------------- formulário ↔ caso ativo
  function lerFormulario() {
    if (!p || carregando) return;
    p.nome = $("nome-projeto").value;
    p.cota = $("cota").value.trim();
    p.horizontal.altura_tubo = $("altura-tubo").value.trim();
    p.horizontal.comprimento_tubo = $("comprimento-tubo").value.trim();
    p.horizontal.invertido = $("motor-invertido").checked;
    const c = ativo();
    // banco duplo é do caso; no par de 2 motores, vale para os dois
    c.banco_duplo = $("banco-duplo").checked;
    const gemeo = parceiro(c);
    if (gemeo) gemeo.banco_duplo = c.banco_duplo;
    c.carcaca = $("carcaca").value;
    c.motor_id = $("motor_id").value || null;
    if (c.setup) {
      // caso de um setup: sufixo e raios travados (só o nome antes do sufixo é editável)
      c.caso_id = $("caso_id").value.trim() + c.setup.sufixo;
      aplicarRaiosDoSetup(c);
    } else {
      c.caso_id = $("caso_id").value.trim();
      c.R_min = $("R_min").value.trim();
      c.R_max = $("R_max").value.trim();
      c.R2_min = $("R2_min").value.trim();
      c.R2_max = $("R2_max").value.trim();
    }
    c.ajustes = copia(estado.ajustes);
    renderLista();
    agendarRascunho();
  }

  function carregarNoFormulario() {
    carregando = true;
    $("nome-projeto").value = p.nome;
    $("cota").value = texto(p.cota);
    aplicarLayout();
    $("altura-tubo").value = texto(p.horizontal.altura_tubo);
    $("comprimento-tubo").value = texto(p.horizontal.comprimento_tubo);
    $("motor-invertido").checked = Boolean(p.horizontal.invertido);
    const c = ativo();
    $("banco-duplo").checked = Boolean(c.banco_duplo);
    mostrarBancoDuplo();
    $("info-centro").hidden = c.centro !== "O2";
    mostrarPar();
    $("caso_id").value = c.setup ? baseDoNome(c) : c.caso_id;
    aplicarTravas(c);
    $("R_min").value = texto(c.R_min);
    $("R_max").value = texto(c.R_max);
    $("R2_min").value = texto(c.R2_min);
    $("R2_max").value = texto(c.R2_max);
    const info = estado.carcacas.find((x) => x.carcaca === c.carcaca && carcacaCalculavel(x));
    $("carcaca").value = info ? c.carcaca : primeiraCarcaca();
    estado.ajustes = info ? copia(c.ajustes || { chapa: {}, motor: {} }) : { chapa: {}, motor: {} };
    aoTrocarCarcaca(null, { manterAjustes: true, motorId: c.motor_id });
    carregando = false;
    lerFormulario();
    agendarCalculo();
    renderLista();
  }

  // ---------------------------------------------------------------- casos de setups (S4)
  const r2 = (v) => (typeof v === "number" ? v.toFixed(2) : "");
  const baseDoNome = (c) =>
    c.setup && c.caso_id.endsWith(c.setup.sufixo) ? c.caso_id.slice(0, -c.setup.sufixo.length) : c.caso_id;
  function aplicarRaiosDoSetup(c) {
    c.R_min = r2(c.setup.R_min);
    c.R_max = r2(c.setup.R_max);
    if (c.setup.banco2) {
      c.R2_min = r2(c.setup.banco2.R2_min);
      c.R2_max = r2(c.setup.banco2.R2_max);
    }
  }
  function aplicarTravas(c) {
    const s = c.setup;
    const suf = $("caso-sufixo");
    suf.hidden = !s;
    suf.textContent = s ? s.sufixo : "";
    $("caso_id").maxLength = 31 - (s ? s.sufixo.length : 0);
    for (const id of ["R_min", "R_max"]) $(id).readOnly = Boolean(s);
    for (const id of ["R2_min", "R2_max"]) $(id).readOnly = Boolean(s && s.banco2);
    $("info-setup").hidden = !s;
    if (s) {
      $("info-setup-texto").textContent =
        `Setup ${s.nome}${s.sufixo}: polias ${s.polia_maquina}/${s.polia_motor}, correia ${s.correia}, ` +
        `${s.rpm_motor} rpm${s.banco2 ? `; banco 2: ${s.banco2.polia_maquina}/${s.banco2.polia_motor}, correia ${s.banco2.correia}` : ""}. ` +
        "R e sufixo travados.";
    }
    verificarSetup();
  }
  // campos que definem o setup (o que muda o cálculo ou o sufixo)
  const CHAVES_SETUP = ["nome", "polia_maquina", "polia_motor", "correia", "rpm_motor"];
  function mudou(a, b) {
    if (CHAVES_SETUP.some((k) => String(a[k]) !== String(b[k]))) return true;
    if (Boolean(a.banco2) !== Boolean(b.banco2)) return true;
    return Boolean(a.banco2) && ["polia_maquina", "polia_motor", "correia"].some((k) => String(a.banco2[k]) !== String(b.banco2[k]));
  }
  function verificarSetup() {
    if (!p) return;
    const c = ativo();
    const av = $("aviso-setup");
    const bt = $("btn-atualizar-setup");
    av.hidden = bt.hidden = true;
    if (!c.setup || typeof Setups === "undefined") return;
    const atual = Setups.porId(c.setup.id);
    if (!atual) {
      av.hidden = false;
      av.textContent = "Este setup não está na biblioteca deste navegador; o caso mantém os valores gravados.";
    } else if (mudou(c.setup, atual)) {
      av.hidden = bt.hidden = false;
      av.textContent = `O setup "${atual.nome}" mudou desde que este caso foi criado (agora ${atual.nome}${atual.sufixo}, R ${fmt(atual.R_min)}/${fmt(atual.R_max)}).`;
    }
    renderLista();
  }
  function atualizarDoSetup() {
    const c = ativo();
    const atual = c.setup && Setups.porId(c.setup.id);
    if (!atual) return;
    const base = baseDoNome(c);
    c.setup = copia(atual);
    c.caso_id = base + atual.sufixo;
    aplicarRaiosDoSetup(c);
    carregarNoFormulario();
    aviso(`caso atualizado do setup ${atual.nome}${atual.sufixo}`);
  }
  function casoDeSetup(setup) {
    lerFormulario();
    const usados = new Set(L().casos.map((c) => c.caso_id.toLowerCase()));
    let base = setup.nome;
    for (let k = 2; usados.has(`${base}${setup.sufixo}`.toLowerCase()); k++) base = `${setup.nome}-${k}`;
    const c = casoVazio(base + setup.sufixo);
    c.carcaca = ativo().carcaca || c.carcaca;
    c.setup = copia(setup);
    aplicarRaiosDoSetup(c);
    L().casos.push(c);
    L().ativo = L().casos.length - 1;
    carregarNoFormulario();
    aviso(`caso ${c.caso_id} criado do setup (R ${c.R_min} / ${c.R_max} travados)`);
  }

  // ---------------------------------------------------------------- banco duplo, 2 motores
  // Dois casos ligados pela mesma marca `par` (o gêmeo): um a partir de O1, o outro de O2,
  // cada um com a sua carcaça; com "2 motores", o cálculo de cada um recebe o outro e usa a
  // mesma H. Com "1 motor" o gêmeo continua marcado, fora do par: voltar a "2 motores"
  // religa o mesmo caso (nunca cria outro).
  const parceiro = (c) => (c && c.par ? L().casos.find((x) => x !== c && x.par === c.par) || null : null);
  const parAtivo = (c) => (c && c.banco_duplo && c.dois_motores ? parceiro(c) : null);
  const temPar = () => Boolean(p && parAtivo(ativo()));
  function dadosPar(c = ativo()) {
    const o = p ? parAtivo(c) : null;
    if (!o || !o.R_min || !o.R_max) return null;
    return { caso_id: o.caso_id, carcaca: o.carcaca, motor_id: o.motor_id, R_min: o.R_min,
      R_max: o.R_max, centro: o.centro === "O2" ? "O2" : "O1", ajustes: o.ajustes };
  }
  function mostrarPar() {
    if (!p) return;
    const c = ativo();
    const o = parAtivo(c);
    const ligado = $("banco-duplo").checked;
    const dois = Boolean(ligado && o);
    for (const r of document.querySelectorAll("input[name='banco-modo']")) r.checked = r.value === (dois ? "2" : "1");
    $("info-par").hidden = !dois;
    $("linha-r2").hidden = !ligado || dois;
    if (dois) {
      const banco = (x) => (x.centro === "O2" ? "banco 2 (O2)" : "banco 1 (O1)");
      $("info-par-texto").textContent =
        `2 motores: este caso é o ${banco(c)}; o outro motor é ${o.caso_id} — ${banco(o)}, ` +
        `carcaça ${o.carcaca || "?"}. Os dois ficam na mesma H.` +
        (o.R_min && o.R_max ? "" : ` Preencha R_min e R_max de ${o.caso_id}.`);
    }
  }
  function doisMotores() {
    lerFormulario();
    const c = ativo();
    const existente = parceiro(c);
    if (existente) {
      // gêmeo já criado: só religa (seleção repetida não cria outro caso)
      c.dois_motores = existente.dois_motores = true;
      existente.banco_duplo = c.banco_duplo = true;
      carregarNoFormulario();
      atualizarStatusTodos();
      aviso(`2 motores: ${c.caso_id} e ${existente.caso_id} ligados de novo, na mesma H`);
      return;
    }
    const marca = `par-${Date.now().toString(36)}`;
    const base = (c.setup ? baseDoNome(c) : c.caso_id) || "caso";
    const o = casoVazio(nomeLivre(`${base}-B${c.centro === "O2" ? 1 : 2}`));
    o.carcaca = c.carcaca;
    o.centro = c.centro === "O2" ? "O1" : "O2";
    // os raios do banco 2 que estavam no caso passam para o outro motor
    o.R_min = c.R2_min || "";
    o.R_max = c.R2_max || "";
    c.par = o.par = marca;
    c.dois_motores = o.dois_motores = true;
    c.banco_duplo = o.banco_duplo = true;
    L().casos.splice(L().ativo + 1, 0, o);
    carregarNoFormulario();
    atualizarStatusTodos();
    aviso(`2 motores: caso ${o.caso_id} criado para o ${o.centro === "O2" ? "banco 2 (O2)" : "banco 1 (O1)"}, na mesma H de ${c.caso_id}`);
  }
  function umMotor() {
    lerFormulario();
    const c = ativo();
    const o = parceiro(c);
    if (!o || !c.dois_motores) return mostrarPar();
    c.dois_motores = o.dois_motores = false;
    carregarNoFormulario();
    atualizarStatusTodos();
    aviso(`1 motor: ${o.caso_id} fica como caso separado; "2 motores" religa o mesmo caso`);
  }
  function irParaPar() {
    const o = parAtivo(ativo());
    if (o) ativar(L().casos.indexOf(o));
  }

  // ---------------------------------------------------------------- conjunto (C5)
  // Projeto novo a partir do conjunto: um caso por setup, altura única e layout do método.
  function deConjunto(d) {
    lerFormulario();
    const atuais = p.casos.filter((c) => c.R_min || c.R_max).length +
      p.horizontal.casos.filter((c) => c.R_min || c.R_max).length;
    if (atuais) {
      const msg =
        `Criar o projeto "${d.nome}" com ${d.casos.length} caso(s) do conjunto?\n\n` +
        `O projeto atual "${p.nome}" (${atuais} caso(s) preenchido(s)) será substituído neste navegador.\n` +
        "Para guardá-lo, cancele e use \"salvar .json\" ou \"exportar .xlsx\" antes.";
      if (!window.confirm(msg)) return false;
    }
    const novo = novoProjeto();
    novo.nome = d.nome;
    novo.layout = d.layout;
    novo.conjunto = d.conjunto;
    const casos = d.casos.map((x) => ({ ...casoVazio(x.caso_id), ...x, ajustes: { chapa: {}, motor: {} },
      banco_duplo: Boolean(x.R2_min || x.R2_max), _status: "" }));
    if (d.layout === "horizontal") {
      novo.horizontal.altura_tubo = texto(d.altura);
      novo.horizontal.comprimento_tubo = texto(d.comprimento_tubo);
      novo.horizontal.invertido = Boolean(d.invertido);
      novo.horizontal.casos = casos;
    } else {
      novo.cota = texto(d.altura);
      novo.casos = casos;
    }
    p = novo;
    carregarNoFormulario();
    atualizarStatusTodos();
    aviso(`projeto ${p.nome} criado do conjunto: ${casos.length} caso(s), altura ${texto(d.altura)}`);
    return true;
  }

  function errosLocais() {
    if (!p) return {};
    const nome = ativo().caso_id;
    if (!nome) return { caso_id: "o caso precisa de um nome" };
    const repetido = L().casos.some((c, i) => i !== L().ativo && c.caso_id.toLowerCase() === nome.toLowerCase());
    return repetido ? { caso_id: "já existe um caso com este nome" } : {};
  }

  function definirStatus(st) {
    if (!p) return;
    ativo()._status = st;
    renderLista();
  }

  function renderLista() {
    const ul = $("lista-casos");
    ul.replaceChildren();
    L().casos.forEach((c, i) => {
      const li = document.createElement("li");
      li.dataset.indice = i;
      li.classList.toggle("ativo", i === L().ativo);
      const ponto = document.createElement("span");
      ponto.className = "ponto";
      ponto.dataset.status = c._status === "ERRO" ? "SEM_SOLUCAO" : c._status;
      ponto.title = c._status || "não calculado";
      const nome = document.createElement("span");
      nome.className = "nome-caso";
      nome.textContent = c.caso_id || "(sem nome)";
      if (c.setup) {
        const m = document.createElement("span");
        m.className = "marca-setup";
        m.textContent = " ⚙";
        m.title = `caso do setup ${c.setup.nome}${c.setup.sufixo}`;
        nome.append(m);
      }
      const o = parAtivo(c);
      if (o) {
        const m = document.createElement("span");
        m.className = "marca-par";
        m.textContent = " ⇄";
        m.title = `banco duplo com 2 motores: mesma H de ${o.caso_id}`;
        nome.append(m);
      }
      const info = document.createElement("span");
      info.className = "info-caso";
      info.textContent = `${c.carcaca || "—"} · ${c.R_min || "?"}/${c.R_max || "?"}`;
      li.append(ponto, nome, info);
      li.addEventListener("click", () => ativar(i));
      ul.append(li);
    });
    $("contagem-casos").textContent = `(${L().casos.length})`;
    $("btn-caso-excluir").disabled = L().casos.length < 2;
  }

  function ativar(i) {
    if (i === L().ativo) return;
    lerFormulario();
    L().ativo = i;
    carregarNoFormulario();
  }

  // ---------------------------------------------------------------- casos
  function novoCaso() {
    lerFormulario();
    const prefixo = p.layout === "horizontal" ? "th" : "caso";
    const c = casoVazio(nomeLivre(`${prefixo}-${L().casos.length + 1}`));
    c.carcaca = ativo().carcaca || c.carcaca;
    L().casos.push(c);
    L().ativo = L().casos.length - 1;
    carregarNoFormulario();
    $("caso_id").focus();
  }
  function duplicar() {
    lerFormulario();
    const c = copia(ativo());
    c.par = null; // a cópia não entra no par
    c.dois_motores = false;
    if (c.setup) {
      // mantém o sufixo travado no fim do nome
      const usados = new Set(L().casos.map((x) => x.caso_id.toLowerCase()));
      let base = `${baseDoNome(c)}-copia`;
      for (let k = 2; usados.has(`${base}${c.setup.sufixo}`.toLowerCase()); k++) base = `${baseDoNome(c)}-copia-${k}`;
      c.caso_id = base + c.setup.sufixo;
    } else {
      c.caso_id = nomeLivre(`${c.caso_id || "caso"}-copia`);
    }
    L().casos.splice(L().ativo + 1, 0, c);
    L().ativo += 1;
    carregarNoFormulario();
  }
  function excluir() {
    if (L().casos.length < 2) return;
    if (!window.confirm(`Excluir o caso "${ativo().caso_id}"?`)) return;
    const o = parceiro(ativo());
    if (o) Object.assign(o, { par: null, dois_motores: false }); // o gêmeo fica como caso separado
    L().casos.splice(L().ativo, 1);
    L().ativo = Math.min(L().ativo, L().casos.length - 1);
    carregarNoFormulario();
  }

  // ---------------------------------------------------------------- serialização
  const num = (t) => {
    const s = texto(t).trim();
    if (s === "") return null;
    const x = numero(s);
    return Number.isFinite(x) ? x : s;
  };
  function serializarCasos(casos) {
    const grupo = (g) => Object.fromEntries(Object.entries(g || {}).map(([k, v]) => [k, num(v)]));
    return casos.map((c) => ({
      caso_id: c.caso_id,
      carcaca: c.carcaca,
      motor_id: c.motor_id,
      R_min: num(c.R_min),
      R_max: num(c.R_max),
      R2_min: num(c.R2_min),
      R2_max: num(c.R2_max),
      ajustes: { chapa: grupo(c.ajustes?.chapa), motor: grupo(c.ajustes?.motor) },
      g_manual: Array.isArray(c.g_manual) && c.g_manual.some((v) => v !== null) ? c.g_manual : null,
      setup: c.setup || null,
      centro: c.centro === "O2" ? "O2" : "O1",
      par: c.par || null,
      banco_duplo: Boolean(c.banco_duplo),
      dois_motores: Boolean(c.par && c.dois_motores),
    }));
  }
  function serializar() {
    const h = p.horizontal;
    return {
      formato: FORMATO,
      versao: VERSAO,
      nome: p.nome,
      layout: p.layout,
      cota: num(p.cota),
      casos: serializarCasos(p.casos),
      horizontal: {
        altura_tubo: num(h.altura_tubo),
        comprimento_tubo: num(h.comprimento_tubo),
        invertido: Boolean(h.invertido),
        casos: serializarCasos(h.casos),
      },
      ...(p.conjunto ? { conjunto: p.conjunto } : {}),
    };
  }
  // banco duplo por caso (v0.8.59); arquivo anterior: switch do projeto, nos casos com R2
  // ou no par (a marca `par` só existia com o par ligado)
  function normalizarCasos(casos, prefixo, bdProjeto = false) {
    const grupo = (g) => Object.fromEntries(Object.entries(g || {}).map(([k, v]) => [k, texto(v)]));
    return casos.map((c, i) => ({
      caso_id: texto(c.caso_id) || `${prefixo}-${i + 1}`,
      carcaca: texto(c.carcaca),
      motor_id: c.motor_id || null,
      R_min: texto(c.R_min),
      R_max: texto(c.R_max),
      R2_min: texto(c.R2_min),
      R2_max: texto(c.R2_max),
      ajustes: { chapa: grupo(c.ajustes?.chapa), motor: grupo(c.ajustes?.motor) },
      g_manual: Array.isArray(c.g_manual)
        ? [0, 1].map((k) => (c.g_manual[k] === null || c.g_manual[k] === undefined ? null : Number(c.g_manual[k])))
        : null,
      setup: c.setup && typeof c.setup === "object" && c.setup.sufixo ? c.setup : null,
      centro: c.centro === "O2" ? "O2" : "O1",
      par: typeof c.par === "string" && c.par ? c.par : null,
      banco_duplo: typeof c.banco_duplo === "boolean"
        ? c.banco_duplo
        : Boolean(bdProjeto && (c.R2_min || c.R2_max || c.par)),
      dois_motores: Boolean(c.par) && (typeof c.dois_motores === "boolean" ? c.dois_motores : true),
      _status: "",
    }));
  }
  const indice = (v, n) => Math.min(Math.max(0, Number(v) || 0), n - 1);
  function normalizar(obj) {
    if (!obj || obj.formato !== FORMATO) throw new Error("arquivo não é um projeto do tensorcad");
    if (obj.versao !== VERSAO) throw new Error(`versão de projeto não suportada: ${obj.versao}`);
    if (!Array.isArray(obj.casos) || obj.casos.length === 0) throw new Error("projeto sem casos");
    const layout = obj.layout ?? "inclinado_45"; // arquivos anteriores à T1: 45°
    if (!LAYOUTS.includes(layout)) throw new Error(`opção de layout desconhecida: ${layout}`);
    const h = obj.horizontal || {};
    const casosH = Array.isArray(h.casos) && h.casos.length ? normalizarCasos(h.casos, "th", Boolean(obj.banco_duplo)) : horizontalVazio().casos;
    return {
      formato: FORMATO,
      versao: VERSAO,
      nome: texto(obj.nome) || "PROJETO",
      layout,
      cota: texto(obj.cota),
      ativo: indice(obj.ativo, obj.casos.length),
      casos: normalizarCasos(obj.casos, "caso", Boolean(obj.banco_duplo)),
      horizontal: {
        altura_tubo: texto(h.altura_tubo),
        comprimento_tubo: texto(h.comprimento_tubo),
        invertido: Boolean(h.invertido),
        ativo: indice(h.ativo, casosH.length),
        casos: casosH,
      },
      ...(obj.conjunto && typeof obj.conjunto === "object" ? { conjunto: obj.conjunto } : {}),
    };
  }

  // ---------------------------------------------------------------- rascunho
  function agendarRascunho() {
    clearTimeout(timerRascunho);
    timerRascunho = setTimeout(() => {
      try {
        const dados = serializar();
        dados.ativo = p.ativo;
        dados.horizontal.ativo = p.horizontal.ativo;
        localStorage.setItem(CHAVE_RASCUNHO, JSON.stringify(dados));
      } catch (_e) {
        /* armazenamento indisponível: segue sem rascunho */
      }
    }, 400);
  }
  function lerRascunho() {
    try {
      const bruto = localStorage.getItem(CHAVE_RASCUNHO);
      return bruto ? normalizar(JSON.parse(bruto)) : null;
    } catch (_e) {
      return null;
    }
  }

  // ---------------------------------------------------------------- arquivos
  function salvarJson() {
    lerFormulario();
    const blob = new Blob([JSON.stringify(serializar(), null, 2)], { type: "application/json" });
    baixar(blob, `${nomeArquivo()}.json`);
    aviso(`projeto salvo: ${nomeArquivo()}.json (${p.casos.length} caso(s) 45°, ${p.horizontal.casos.length} tubo horizontal)`);
  }

  async function abrirArquivo(arquivo) {
    try {
      const obj = normalizar(JSON.parse(await arquivo.text()));
      p = obj;
      carregarNoFormulario();
      atualizarStatusTodos();
      aviso(`projeto aberto: ${p.nome} (${L().casos.length} caso(s))`);
    } catch (e) {
      aviso(`Não foi possível abrir: ${e.message}`, "erro", 7000);
    }
  }

  async function exportar() {
    lerFormulario();
    try {
      const r = await fetch("/api/exportar", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(serializar()),
      });
      if (!r.ok) {
        const d = await r.json();
        const linhas = Object.entries(d.erros || {}).map(([k, v]) => {
          const m = /^(horizontal\.)?casos\[(\d+)\]\.(.*)$/.exec(k);
          if (!m) return `${k}: ${v}`;
          const lista = m[1] ? p.horizontal.casos : p.casos;
          const onde = m[1] ? "tubo horizontal" : "45°";
          return `${lista[Number(m[2])].caso_id} (${onde}): ${m[3]} — ${v}`;
        });
        aviso(`Exportação recusada:\n${linhas.join("\n") || d.erro}`, "erro", 9000);
        return;
      }
      baixar(await r.blob(), `${nomeArquivo()}.xlsx`);
      aviso(`planilha exportada: ${nomeArquivo()}.xlsx (uma aba por caso preenchido, nos dois layouts)`);
    } catch (e) {
      aviso(`Erro ao exportar: ${e.message}`, "erro", 7000);
    }
  }

  async function atualizarStatusTodos() {
    const h = p.layout === "horizontal";
    const banco = (c) => ({ ativo: Boolean(c.banco_duplo && (c.R2_min || c.R2_max)), R2_min: c.R2_min, R2_max: c.R2_max });
    for (const [i, c] of L().casos.entries()) {
      if (i === L().ativo) continue;
      if (!c.R_min || !c.R_max) continue;
      if (h && !p.horizontal.comprimento_tubo) continue;
      const corpo = h
        ? { ...c, banco_duplo: banco(c), altura_tubo: p.horizontal.altura_tubo || null,
            g_manual: p.horizontal.altura_tubo ? c.g_manual || null : null,
            comprimento_tubo: p.horizontal.comprimento_tubo, invertido: p.horizontal.invertido }
        : { ...c, banco_duplo: banco(c), cota: p.cota || null };
      const par = dadosPar(c);
      if (par) Object.assign(corpo, { par, banco_duplo: null });
      try {
        const r = await obter(h ? "/api/calcular_horizontal" : "/api/calcular", {
          method: "POST",
          body: JSON.stringify(corpo),
        });
        c._status = r.status;
      } catch (_e) {
        c._status = "ERRO";
      }
    }
    renderLista();
  }

  // ---------------------------------------------------------------- opção de layout
  const NOMES_LAYOUT = { inclinado_45: "tubo inclinado 45°", horizontal: "tubo horizontal" };
  function aplicarLayout() {
    document.body.dataset.layout = p.layout;
    for (const r of document.querySelectorAll("input[name='layout']")) r.checked = r.value === p.layout;
    $("nome-layout").textContent = NOMES_LAYOUT[p.layout];
    atualizarOpcoesCarcaca();
  }
  function trocarLayout(layout) {
    if (!LAYOUTS.includes(layout) || layout === p.layout) return;
    lerFormulario();
    p.layout = layout;
    carregarNoFormulario();
    atualizarStatusTodos();
    aviso(`opção de layout: ${NOMES_LAYOUT[layout]} (${L().casos.length} caso(s))`);
  }

  function limpar() {
    lerFormulario();
    const n = p.casos.length + p.horizontal.casos.length;
    const msg =
      `Limpar a memória?\n\nOs ${p.casos.length} caso(s) do tubo inclinado 45° e ` +
      `${p.horizontal.casos.length} do tubo horizontal do projeto "${p.nome}" serão apagados deste navegador.\n` +
      "Para guardá-los, cancele e use \"salvar .json\" ou \"exportar .xlsx\" antes.";
    if (!window.confirm(msg)) return;
    p = novoProjeto();
    try {
      localStorage.removeItem(CHAVE_RASCUNHO);
    } catch (_e) {
      /* ignora */
    }
    carregarNoFormulario();
    aviso(`memória limpa: ${n} caso(s) apagado(s)`);
  }

  function iniciar() {
    const rascunho = lerRascunho();
    p = rascunho || novoProjeto();
    $("btn-limpar").addEventListener("click", limpar);
    $("btn-salvar").addEventListener("click", salvarJson);
    $("btn-exportar").addEventListener("click", exportar);
    $("btn-abrir").addEventListener("click", () => $("arquivo-projeto").click());
    $("arquivo-projeto").addEventListener("change", (ev) => {
      const f = ev.target.files[0];
      ev.target.value = "";
      if (f) abrirArquivo(f);
    });
    $("btn-caso-novo").addEventListener("click", novoCaso);
    $("btn-caso-novo-lista").addEventListener("click", novoCaso);
    $("btn-caso-duplicar").addEventListener("click", duplicar);
    $("btn-caso-excluir").addEventListener("click", excluir);
    $("btn-atualizar-setup").addEventListener("click", atualizarDoSetup);
    for (const r of document.querySelectorAll("input[name='layout']")) {
      r.addEventListener("change", () => r.checked && trocarLayout(r.value));
    }
    for (const id of ["altura-tubo", "comprimento-tubo", "motor-invertido"]) {
      $(id).addEventListener(id === "motor-invertido" ? "change" : "input", agendarCalculo);
    }
    carregarNoFormulario();
    if (rascunho) {
      aviso(`rascunho restaurado: ${p.nome} (${L().casos.length} caso(s))`);
      atualizarStatusTodos();
    }
  }

  // ajuste manual de g do caso ativo (tubo horizontal): [g 0 %, g 3 %], null = calculado
  const gManual = () => {
    const g = ativo().g_manual;
    return Array.isArray(g) ? [...g] : [null, null];
  };
  function definirGManual(g) {
    ativo().g_manual = g.some((v) => v !== null) ? g : null;
    agendarRascunho();
  }

  return {
    iniciar,
    aviso,
    casoDeSetup,
    deConjunto,
    centro: () => (p && ativo().centro === "O2" ? "O2" : "O1"),
    temPar,
    dadosPar: () => dadosPar(),
    parceiro: () => (p ? parceiro(ativo()) : null),
    mostrarPar,
    doisMotores,
    umMotor,
    irParaPar,
    verificarSetup,
    gManual,
    definirGManual,
    lerFormulario,
    atualizarStatusTodos: () => p && atualizarStatusTodos(),
    errosLocais,
    definirStatus,
    serializar,
    trocarLayout,
    layout: () => (p ? p.layout : "inclinado_45"),
    estado: () => p,
  };
})();
