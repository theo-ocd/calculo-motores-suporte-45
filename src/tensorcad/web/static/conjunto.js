"use strict";
// tensorcad — importar conjunto (C2): botão na aba Setups abre a tela por cima, lê o PDF da
// Tabela de Raiação no servidor (/api/ler_pdf) e mostra o que foi lido para revisão.
// A geração dos setups (correia comum, polias, carcaças) entra na C3.
// Usa os globais de app.js ($, obter, fmt).

const Conjunto = (() => {
  let leitura = null; // último resultado de /api/ler_pdf

  const ROTULOS = [
    ["observacao", "Observação"],
    ["diagrama", "Diagrama"],
    ["cliente", "Cliente"],
    ["data", "Data"],
  ];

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

  function observacao(ln) {
    const obs = [];
    if (!ln.tem_acionamento) obs.push("sem acionamento: não gera setup");
    if (ln.rpm_mesclado && ln.kw_mesclado) obs.push("RPM e kW mesclados com a linha vizinha");
    else if (ln.rpm_mesclado) obs.push("RPM mesclada com a linha vizinha");
    else if (ln.kw_mesclado) obs.push("kW mesclado com a linha vizinha");
    return obs.join("; ");
  }

  function render() {
    const dl = $("conjunto-cabecalho");
    const corpo = $("conjunto-linhas").tBodies[0];
    const avisos = $("conjunto-avisos");
    dl.replaceChildren();
    corpo.replaceChildren();
    avisos.replaceChildren();
    if (!leitura) {
      $("conjunto-arquivo").textContent = "nenhum arquivo lido";
      return;
    }
    const c = leitura.cabecalho;
    $("conjunto-arquivo").textContent = `${leitura.nome_arquivo || "PDF"} — ${leitura.linhas.length} linha(s)`;
    for (const [k, r] of ROTULOS) if (c[k]) item(dl, r, c[k]);
    item(
      dl,
      "Motor",
      c.rpm_sincrona ? `${c.frequencia_hz} Hz / ${c.polos} polos → ${fmt(c.rpm_sincrona, 0)} rpm` : "Hz / polos não lidos",
    );
    for (const a of leitura.avisos) {
      const li = document.createElement("li");
      li.textContent = a;
      avisos.append(li);
    }
    for (const ln of leitura.linhas) {
      const tr = document.createElement("tr");
      tr.dataset.indice = ln.indice;
      if (!ln.tem_acionamento) tr.classList.add("sem-acionamento");
      if (ln.duplo) tr.classList.add("par-duplo");
      const cels = [
        [String(ln.indice), "num"],
        [ln.modelo || "—", ""],
        [ln.passagem, ""],
        [ln.rpm == null ? "—" : fmt(ln.rpm, 0), "num"],
        [ln.potencia_kw == null ? "—" : fmt(ln.potencia_kw, 1), "num"],
        [ln.duplo ? "duplo" : "simples", ""],
        [observacao(ln), ""],
      ];
      for (const [txt, cls] of cels) {
        const td = document.createElement("td");
        td.textContent = txt;
        if (cls) td.className = cls;
        tr.append(td);
      }
      corpo.append(tr);
    }
  }

  function base64(buf) {
    const bytes = new Uint8Array(buf);
    let bin = "";
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return btoa(bin);
  }

  async function lerArquivo(arq) {
    erro("");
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
    render();
  }

  function iniciar() {
    $("btn-conjunto").addEventListener("click", abrir);
    $("btn-conjunto-fechar").addEventListener("click", fechar);
    $("btn-conjunto-pdf").addEventListener("click", () => $("arquivo-conjunto").click());
    $("arquivo-conjunto").addEventListener("change", (ev) => {
      const arq = ev.target.files[0];
      ev.target.value = "";
      if (arq) lerArquivo(arq);
    });
    $("conjunto").addEventListener("click", (ev) => {
      if (ev.target === $("conjunto")) fechar(); // clique fora da caixa
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && aberto()) fechar();
    });
    render();
  }

  return { iniciar, leitura: () => leitura };
})();
