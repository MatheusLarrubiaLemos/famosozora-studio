// Tela INICIO do prototipo e a navegacao entre as telas. Tambem avisa o motor que a janela continua aberta
// (sem esse "estou aqui", o motor em Python se desliga sozinho depois que a janela fecha).
"use strict";

const NOMES_MOLDURA = { electron: "Electron", tauri: "Tauri", pywebview: "pywebview" };
const ICONES_NUMERO = {
  projetos: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  horas: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  shorts: '<rect x="7" y="2.5" width="10" height="19" rx="2"/><path d="M11 18h2"/>',
  editor: '<path d="M4 6h16M4 12h16M4 18h10"/><circle cx="17" cy="18" r="2.5"/>',
};
const PASSOS = [["transcrito", "Transcrito"], ["cortes", "Cortes"], ["shorts", "Shorts"], ["publicado", "Publicado"]];

class App {
  constructor() {
    this.tela = "inicio";
    const moldura = new URLSearchParams(location.search).get("moldura") || "";
    $("moldura-nome").textContent = NOMES_MOLDURA[moldura] || "navegador";
    document.title = `FamosoZora Studio — protótipo (${NOMES_MOLDURA[moldura] || "navegador"})`;
    this.editor = new Editor(this);
    $("menu").onclick = (e) => {
      const b = e.target.closest(".menu-item");
      if (!b || b.disabled || b.dataset.falso !== undefined) return;
      this.mostrarTela(b.dataset.tela);
    };
    document.querySelectorAll("[data-falso]").forEach((b) =>
      b.addEventListener("click", () => this.avisar("No protótipo, só o Início e o Editor funcionam.")));
    const h = new Date().getHours();
    $("saudacao").textContent = h < 12 ? "Bom dia" : h < 18 ? "Boa tarde" : "Boa noite";
    setInterval(() => fetch("/api/ping").catch(() => {}), 5000);
    this.carregarInfo();
    this.carregarProjetos();
  }

  mostrarTela(nome) {
    this.tela = nome;
    for (const t of ["inicio", "editor"]) $(`tela-${t}`).classList.toggle("escondida", t !== nome);
    document.querySelectorAll(".menu-item[data-tela]").forEach((b) => b.classList.toggle("ativo", b.dataset.tela === nome));
    if (nome === "editor") { $("menu-editor").disabled = false; requestAnimationFrame(() => this.editor.linha.medir()); }
  }

  avisar(texto) {
    const a = $("aviso");
    a.textContent = texto;
    a.classList.add("visivel");
    clearTimeout(this._aviso);
    this._aviso = setTimeout(() => a.classList.remove("visivel"), 2600);
  }

  async carregarInfo() {
    const r = await (await fetch("/api/info")).json();
    $("versao-app").textContent = `Studio ${r.versao} · protótipo`;
    $("pasta-trabalho").textContent = r.pasta_trabalho;
  }

  async carregarProjetos() {
    const r = await (await fetch("/api/projetos")).json();
    const lista = r.projetos || [];
    this._numeros(lista);
    this._cartoes(lista, r.demo);
    if (r.demo === "criando") setTimeout(() => this.carregarProjetos(), 3000);
  }

  _numeros(lista) {
    const reais = lista.filter((p) => p.origem === "canal");
    const horas = reais.reduce((s, p) => s + p.duracao, 0) / 3600;
    const dados = [
      ["projetos", reais.length, "projetos no canal"],
      ["horas", horas >= 10 ? Math.round(horas) : horas.toFixed(1).replace(".", ","), "horas de live"],
      ["shorts", reais.reduce((s, p) => s + p.shorts, 0), "Shorts prontos"],
      ["editor", lista.filter((p) => p.analisado).length, "prontos para o editor"],
    ];
    $("numeros").innerHTML = dados.map(([ic, v, rotulo]) => `
      <div class="numero"><div class="numero-icone"><svg viewBox="0 0 24 24">${ICONES_NUMERO[ic]}</svg></div>
      <div><div class="numero-valor">${v}</div><div class="numero-rotulo">${rotulo}</div></div></div>`).join("");
    $("resumo-geral").textContent = reais.length
      ? `${reais.length} ${reais.length === 1 ? "projeto" : "projetos"} na pasta de trabalho. Abra um no editor para testar a interface nova.`
      : "Nenhum projeto seu foi achado neste PC: use a live de demonstração para testar.";
  }

  _cartoes(lista, demo) {
    const grade = $("grade-projetos");
    const html = lista.map((p, k) => {
      const q = `o=${encodeURIComponent(p.origem)}&p=${encodeURIComponent(p.nome)}`;
      const folha = p.capa === "folha" ? "background-size:1000% 1000%;background-position:22.2% 0%;" : "";
      const capa = p.capa
        ? `<div class="capa" style="background-image:url('/midia/capa?${q}');${folha}">`
        : `<div class="capa capa-vazia"><svg viewBox="0 0 24 24"><rect x="2.5" y="5" width="19" height="14" rx="2"/><path d="m10 9 5 3-5 3z"/></svg>`;
      const trilha = PASSOS.map(([k2, nome], i) =>
        `${i ? '<span class="trilha-linha"></span>' : ""}<span class="trilha-passo ${p.etapas[k2] ? "feito" : ""}"><span class="trilha-bola"></span>${nome}</span>`).join("");
      return `<article class="cartao">
        ${capa}${p.origem === "demo" ? '<span class="capa-selo">Demonstração</span>' : ""}<span class="capa-duracao">${tempoTxt(p.duracao, true)}</span></div>
        <div class="cartao-corpo">
          <div><div class="cartao-nome" title="${p.nome}">${p.nome}</div>
          <div class="cartao-info">${p.shorts ? `${p.shorts} Shorts prontos` : "nenhum Short ainda"} · ${p.analisado ? "analisada" : "sem análise do Auto-Edit"}</div></div>
          <div class="trilha">${trilha}</div>
          <button class="botao ${p.analisado ? "principal" : ""}" data-k="${k}" ${p.analisado ? "" : "disabled"}>
            ${p.analisado ? "Abrir no editor" : "Analise no Studio para abrir aqui"}</button>
        </div></article>`;
    });
    if (demo === "criando") {
      html.push(`<article class="cartao esqueleto"><div class="capa"></div><div class="cartao-corpo">
        <div><div class="cartao-nome">Live de demonstração</div>
        <div class="cartao-info"><span class="girando"></span> preparando (só na primeira vez, cerca de 1 a 2 minutos)…</div></div></div></article>`);
    }
    if (!html.length) html.push('<div class="vazio">Nenhum projeto encontrado.</div>');
    grade.innerHTML = html.join("");
    grade.querySelectorAll("button[data-k]").forEach((b) => (b.onclick = () => this.editor.abrir(lista[Number(b.dataset.k)])));
  }
}

window.addEventListener("DOMContentLoaded", () => { window.app = new App(); });
