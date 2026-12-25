// A INTERFACE do Studio (desenho "Grafite + Foco"): a tela INICIO e a navegacao entre todas as telas (Shorts, Videos
// longos, Publicacao, Reels e TikTok, Rodando agora, Configuracoes e o Editor; elas ficam em telas.js e as janelas
// por cima em janelas.js). O Inicio mostra o PROXIMO PASSO em destaque, o que vem DEPOIS, o que esta RODANDO AGORA,
// os PROXIMOS 7 DIAS e a busca rapida (Ctrl+K). Os dados vem do motor em Python (/api/inicio, interface_web/inicio.py)
// e sao lidos de novo a cada 4 s. Tambem avisa o motor que a janela continua aberta (sem isso, ele se desliga).
"use strict";

const BOTAO_PASSO = { revisar: "Revisar", gerar: "Gerar os Shorts", cortes: "Escolher os cortes", transcrever: "Transcrever",
  publicar: "Publicar", lote: "Retomar o lote", serie_revisar: "Revisar", serie_escolher: "Assistir e escolher" };
const TELAS = ["inicio", "prontos", "canal", "shorts", "longos", "publicacao", "redes", "tarefas", "config", "editor"];
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const PASSOS = [["transcrito", "Transcrito"], ["cortes", "Cortes"], ["shorts", "Shorts"], ["publicado", "Publicado"]];

class App {
  constructor() {
    this.tela = "inicio";
    this.telaAnterior = "inicio";
    this.projetoInicial = new URLSearchParams(location.search).get("p");
    this.dialogo = new Dialogo();
    this.avisos = new Avisos();
    this.editor = new Editor(this);
    this.janelas = new Janelas(this);
    this.telas = {
      shorts: new TelaProjetos(this, "shorts"),
      longos: new TelaProjetos(this, "longos"),
      publicacao: new TelaPublicacao(this),
      prontos: new TelaProntos(this),
      canal: new TelaCanal(this),
      redes: new TelaRedes(this),
      tarefas: new TelaTarefas(this),
      config: new TelaConfig(this),
    };
    this.tarefas = new Tarefas(this);
    $("menu").onclick = (e) => {
      const b = e.target.closest(".menu-item");
      if (!b || b.disabled) return;
      this.mostrarTela(b.dataset.tela);
    };
    $("inicio-adicionar").onclick = () => this.adicionarLive(false);
    $("disco").onclick = () => this.janelas.espaco();
    $("disco").onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); this.janelas.espaco(); } };
    this.projetos = [];
    this.inicio = null;
    this.pulados = 0; // "Pular para o proximo" anda na lista sem mudar nada nos arquivos
    $("passo-fazer").onclick = () => this.fazer(this._passoAtual());
    $("passo-pular").onclick = () => { this.pulados += 1; this._desenharPasso(); };
    this.busca = new Busca(this);
    setInterval(() => fetch("/api/ping").catch(() => {}), 5000);
    setInterval(() => { if (this.tela === "inicio" && !document.hidden) this.carregarInicio(); }, 4000);
    // a tela aberta (Shorts, Videos longos...) e lida de novo a cada 5 s, menos com uma janela ou pergunta aberta
    setInterval(() => {
      const t = this.telas[this.tela];
      if (t && t.carregar && !document.hidden && !this.ocupado() && this.tela !== "tarefas") t.carregar();
    }, 5000);
    this.carregarInfo();
    this.carregarProjetos();
    this.carregarInicio();
    setTimeout(() => this.aoAbrir(), 1500);
    setInterval(() => this.procurarAtualizacao(), 60 * 60 * 1000); // o Studio fica aberto o dia todo
  }

  /** O que o Studio faz sozinho ao abrir (interface_web/abertura.py). */
  async aoAbrir() {
    const r = await api("abertura", {}, { calado: true });
    for (const a of (r && r.envio) || []) this.avisar(a.texto, a.tipo);
    if (!r) return;
    if (r.pacotes) this.tarefas.comecou(r.pacotes);
    if (r.numeros) this.tarefas.comecou(r.numeros);
    if (r.atualizacao) this._mostrarAtualizacao(r.atualizacao);
    if (r.espaco) this.avisos.mostrar(`Pouco espaço: ${r.espaco}`, "aviso", [{ texto: "Liberar espaço", fazer: () => this.janelas.espaco() }], 0);
    if (r.novidades) await this.dialogo.texto({ titulo: `Novidades do Studio ${this.versao || ""}`, texto: r.novidades });
    if (r.codigo) this.avisos.mostrar(r.codigo, "aviso", [], 12);
    this.primeiraVez(); // (programa.js)
  }

  async procurarAtualizacao() {
    const r = await api("procurar_atualizacao", {}, { calado: true });
    if (r && r.atualizacao && !this._atualizacao) {
      this._mostrarAtualizacao(r.atualizacao);
      this.avisos.mostrar(r.atualizacao.texto, "info", [{ texto: "Atualizar", fazer: () => this.atualizar() }], 0);
    }
  }

  _mostrarAtualizacao(a) {
    this._atualizacao = a;
    const b = $("atualizar");
    b.classList.remove("escondida");
    b.title = a.texto;
    b.querySelector("span").textContent = a.versao === "código novo" ? "Baixar código novo" : `Atualizar para ${a.versao}`;
    b.onclick = () => this.atualizar();
  }

  mostrarTela(nome) {
    if (!TELAS.includes(nome)) return;
    if (nome !== this.tela && this.tela !== "editor") this.telaAnterior = this.tela;
    this.tela = nome;
    for (const t of TELAS) $(`tela-${t}`).classList.toggle("escondida", t !== nome);
    document.querySelectorAll(".menu-item[data-tela]").forEach((b) => b.classList.toggle("ativo", b.dataset.tela === nome));
    if (nome === "editor") { $("menu-editor").disabled = false; requestAnimationFrame(() => this.editor.linha.medir()); }
    else if (nome === "inicio") this.carregarInicio();
    else if (this.telas[nome]) this.telas[nome].carregar();
  }

  /** Le de novo o que esta na tela (depois de uma acao ou de uma tarefa terminar). */
  recarregar() {
    this.carregarProjetos();
    this.carregarInicio();
    const t = this.telas[this.tela];
    if (t && t.carregar) t.carregar();
  }

  /** Tem janela ou pergunta aberta? (a tela nao e redesenhada por baixo para nao perder o que voce escolheu) */
  ocupado() {
    return !$("janela").classList.contains("escondida") || !$("dialogo").classList.contains("escondida");
  }

  avisar(texto, tipo = "info") {
    this.avisos.mostrar(texto, tipo);
  }

  /** "Adicionar live": escolhe o video (ou varios). Varios podem ser partes da mesma live: pergunta se junta. */
  async adicionarLive(longo) {
    const r = await api("adicionar_live", { longo });
    if (r) this._adicionou(r, longo);
  }

  /** Videos arrastados do Explorer para dentro da janela (quem chama e a janela: janela.py). */
  async soltou(caminhos) {
    const r = await api("videos_soltos", { caminhos });
    if (!r) return;
    const longo = await this.dialogo.escolher({ titulo: "Adicionar live", texto: r.videos.map((v) => v.split(/[\\/]/).pop()).join("\n"),
      opcoes: [{ valor: null, texto: "Cancelar" }, { valor: "longo", texto: "Para vídeo longo" }, { valor: "shorts", texto: "Para Shorts", tipo: "principal" }] });
    if (!longo) return;
    if (r.videos.length > 1) return this._adicionou({ partes: r.videos }, longo === "longo");
    if (await api("transcrever_videos", { videos: r.videos, longo: longo === "longo" })) this.avisar("Transcrevendo o vídeo. Acompanhe em Rodando agora.");
  }

  async _adicionou(r, longo) {
    if (r.partes) {
      const junto = await this.dialogo.escolher({ titulo: "Adicionar live", texto: `Você escolheu ${r.partes.length} vídeos. São partes da MESMA live?\n\nSe forem, o certo é juntar num vídeo só antes de transcrever (é o mesmo que "Vídeos longos > Juntar partes").`,
        opcoes: [{ valor: null, texto: "Cancelar" }, { valor: "separados", texto: "Não, são lives diferentes" }, { valor: "juntar", texto: "Sim, juntar num vídeo só", tipo: "principal" }] });
      if (junto === "juntar") this.janelas.juntar(r.partes);
      else if (junto === "separados") {
        if (await api("transcrever_videos", { videos: r.partes, longo })) this.avisar(`Transcrevendo ${r.partes.length} vídeos, um depois do outro. Acompanhe em Rodando agora.`);
      }
      return;
    }
    if (r.tarefa) this.avisar("Transcrevendo o vídeo. Acompanhe em Rodando agora.");
  }

  /** Abre o projeto no editor de video (precisa da analise do Auto-Edit: se faltar, pergunta se quer fazer). */
  async abrirEditor(nome) {
    await this.carregarProjetos();
    const p = this.projetos.find((x) => x.nome === nome);
    if (p && p.analisado) return this.editor.abrir(p);
    const ok = await this.dialogo.confirmar({ titulo: "Analisar a live", sim: "Analisar agora",
      texto: `Para abrir “${nome}” no editor, o Studio precisa analisar a live antes (o som, as falas e a cópia leve do vídeo).\n\nLeva alguns minutos. Analisar agora?` });
    if (ok && (await api("analisar", { p: nome }))) this.avisar("Analisando a live. Quando terminar, abra o editor de novo.");
  }

  async carregarInfo() {
    const r = await (await fetch("/api/info")).json();
    $("versao-app").textContent = `Studio ${r.versao}`;
    this.versao = r.versao;
    document.querySelector('.menu-item[data-tela="redes"]').hidden = !r.redes; // "redes_sociais_ativo": false
    $("pasta-trabalho").textContent = r.pasta_trabalho;
  }

  async carregarProjetos() {
    const r = await (await fetch("/api/projetos")).json();
    const lista = r.projetos || [];
    this.projetos = lista;
    this._cartoes(lista);
    const inicial = this.projetoInicial && lista.find((p) => p.nome === this.projetoInicial);
    this.projetoInicial = null;
    if (inicial) this.editor.abrir(inicial);
  }

  // ---------------------------------------------------------- inicio: proximo passo, depois, rodando, semana
  async carregarInicio() {
    try {
      this.inicio = await (await fetch("/api/inicio")).json();
    } catch (e) {
      return; // o motor ainda nao respondeu: tenta de novo daqui a 4 s
    }
    this._desenharPasso();
    this._desenharRodando();
    this._desenharSemana();
    this._desenharDisco();
  }

  _passos() {
    const d = this.inicio || {};
    return d.proximo ? [d.proximo, ...(d.depois || [])] : [];
  }

  _passoAtual() {
    const lista = this._passos();
    return lista.length ? lista[this.pulados % lista.length] : null;
  }

  /** O botao grande do Inicio: faz o mesmo que o botao principal do projeto na tela Shorts ou Videos longos. */
  async fazer(p) {
    if (!p) return;
    if (p.tipo === "video") {
      if (await api("transcrever_videos", { videos: [p.video], longo: false })) this.avisar("Transcrevendo o vídeo. Acompanhe em Rodando agora.");
      return;
    }
    if (p.tipo === "lote") return this.janelas.retomarLote();
    const tela = this.telas[p.tipo === "shorts" ? "shorts" : "longos"];
    if (!tela.item(p.projeto)) await tela.carregar();
    const i = tela.item(p.projeto);
    const acao = i && i.botao ? i.botao.acao : p.editor ? "editor" : null;
    if (!acao) { tela.escolhido = p.projeto; return this.mostrarTela(p.tipo === "shorts" ? "shorts" : "longos"); }
    tela.fazer(acao, p.projeto);
  }

  _etapasHtml(etapas) {
    return (etapas || []).map((e, i) => `${i ? '<span class="etapa-traco">—</span>' : ""}
      <span class="etapa ${e.feito ? "feita" : ""} ${e.vez ? "vez" : ""}"><span class="etapa-bola"></span>${esc(e.nome)}</span>`).join("");
  }

  _desenharPasso() {
    const lista = this._passos();
    const total = (this.inicio && this.inicio.total) || 0;
    const p = this._passoAtual();
    $("passo-pular").disabled = lista.length < 2;
    if (!p) {
      $("passo-rotulo").textContent = "Tudo em dia";
      $("passo-titulo").textContent = "Nada esperando por você";
      $("passo-detalhe").textContent = "Clique em “Adicionar live” para começar.";
      $("passo-etapas").innerHTML = "";
      $("passo-fazer").classList.add("escondida");
    } else {
      const n = (this.pulados % lista.length) + 1;
      $("passo-rotulo").textContent = `Próximo passo · ${n} de ${total}`;
      $("passo-titulo").textContent = p.titulo;
      $("passo-detalhe").textContent = p.aviso || p.detalhe || "";
      $("passo-etapas").innerHTML = this._etapasHtml(p.etapas);
      $("passo-fazer").classList.remove("escondida");
      $("passo-fazer").textContent = p.editor ? "Abrir no editor →" : `${p.botao && !/Studio/.test(p.botao) ? p.botao : BOTAO_PASSO[p.codigo] || "Começar"} →`;
    }
    // "Depois": os que vem depois do que esta em destaque
    const outros = lista.filter((x) => x !== p).slice(0, 3);
    $("depois-conta").textContent = total > 1 ? `${total - 1} pendente${total - 1 === 1 ? "" : "s"}` : "";
    $("depois").innerHTML = outros.length
      ? outros.map((x, k) => `<div class="item-depois"><div><strong title="${esc(x.titulo)}">${esc(x.titulo)}</strong>
          <small class="${x.aviso ? "aviso" : ""}">${esc(x.aviso || x.detalhe || "")}</small></div>
          <button class="botao" data-depois="${k}">${x.editor ? "Abrir no editor" : esc(BOTAO_PASSO[x.codigo] || "Abrir")}</button></div>`).join("")
      : '<div class="nada">Nada mais na fila.</div>';
    $("depois").querySelectorAll("button[data-depois]").forEach((b) => (b.onclick = () => this.fazer(outros[Number(b.dataset.depois)])));
  }

  _desenharRodando() {
    const tarefas = (this.inicio && this.inicio.rodando) || [];
    $("rodando").innerHTML = tarefas.length
      ? tarefas.map((t) => {
          const pct = t.pct == null ? null : Math.round(t.pct);
          return `<div class="tarefa">
            ${pct == null ? "" : `<div class="tarefa-numero"><strong>${pct}%</strong><span>${esc(t.falta || "")}</span></div>`}
            <div class="tarefa-nome">${esc(t.nome)}</div>
            <div class="barra"><div class="barra-cheia" style="width:${pct == null ? 100 : pct}%"></div></div>
            <div class="tarefa-frase">${esc(t.frase || "")}</div></div>`;
        }).join("")
      : '<div class="nada">Nada rodando. As tarefas do Studio aparecem aqui enquanto ele está aberto.</div>';
  }

  _desenharSemana() {
    const semana = (this.inicio && this.inicio.semana) || [];
    const faltam = (this.inicio && this.inicio.dias_sem_short) || [];
    const aviso = $("semana-aviso");
    aviso.textContent = !semana.length ? "" : faltam.length ? `Faltam Shorts: ${faltam.join(", ")}` : "Um Short em cada dia";
    aviso.classList.toggle("ok", semana.length > 0 && !faltam.length);
    $("semana").innerHTML = semana.map((d) => `<div class="dia ${d.sem_short ? "sem-short" : ""} ${d.hoje ? "hoje" : ""}">
        <div class="dia-rotulo">${esc(d.rotulo)}</div>
        ${d.itens.map((i) => `<div class="dia-item"><small>${esc(i.hora)} · ${esc(i.tipo)}</small><span>${esc(i.titulo)}</span></div>`).join("")}
        ${d.sem_short ? '<div class="dia-sem">sem Short</div>' : ""}</div>`).join("");
  }

  _desenharDisco() {
    const d = (this.inicio && this.inicio.disco) || {};
    $("disco").classList.toggle("escondida", d.livre_gb == null);
    if (d.livre_gb == null) return;
    $("disco-livre").textContent = `${d.livre_gb} GB livres`;
    $("disco-barra").style.width = `${d.usado_pct}%`;
  }

  _cartoes(lista) {
    const grade = $("grade-projetos");
    const html = lista.map((p, k) => {
      const q = `p=${encodeURIComponent(p.nome)}`;
      const folha = p.capa === "folha" ? "background-size:1000% 1000%;background-position:22.2% 0%;" : "";
      const capa = p.capa
        ? `<div class="capa" style="background-image:url('/midia/capa?${q}');${folha}">`
        : `<div class="capa capa-vazia"><svg viewBox="0 0 24 24"><rect x="2.5" y="5" width="19" height="14" rx="2"/><path d="m10 9 5 3-5 3z"/></svg>`;
      const trilha = PASSOS.map(([k2, nome], i) =>
        `${i ? '<span class="trilha-linha"></span>' : ""}<span class="trilha-passo ${p.etapas[k2] ? "feito" : ""}"><span class="trilha-bola"></span>${nome}</span>`).join("");
      return `<article class="cartao">
        ${capa}<span class="capa-duracao">${tempoTxt(p.duracao, true)}</span></div>
        <div class="cartao-corpo">
          <div><div class="cartao-nome" title="${esc(p.nome)}">${esc(p.nome)}</div>
          <div class="cartao-info">${p.shorts ? `${p.shorts} Shorts prontos` : "nenhum Short ainda"} · ${p.analisado ? "analisada" : "sem análise do Auto-Edit"}</div></div>
          <div class="trilha">${trilha}</div>
          <button class="botao ${p.analisado ? "principal" : ""}" data-k="${k}">
            ${p.analisado ? "Abrir no editor" : "Analisar para abrir no editor"}</button>
        </div></article>`;
    });
    if (!html.length) html.push('<div class="vazio">Nenhum projeto encontrado.</div>');
    grade.innerHTML = html.join("");
    grade.querySelectorAll("button[data-k]").forEach((b) => (b.onclick = () => this.abrirEditor(lista[Number(b.dataset.k)].nome)));
  }
}

// ---------------------------------------------------------- busca rapida (Ctrl+K)
class Busca {
  constructor(app) {
    this.app = app;
    this.itens = [];
    this.marcado = 0;
    $("abrir-busca").onclick = () => this.abrir();
    $("busca").onclick = (e) => { if (e.target === $("busca")) this.fechar(); };
    $("busca-campo").oninput = () => { this.marcado = 0; this.filtrar(); };
    window.addEventListener("keydown", (e) => {
      if (e.ctrlKey && e.key.toLowerCase() === "k") { e.preventDefault(); this.abrir(); return; }
      if (!this.aberta()) return;
      if (e.key === "Escape") { e.preventDefault(); this.fechar(); }
      else if (e.key === "ArrowDown") { e.preventDefault(); this.mover(1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); this.mover(-1); }
      else if (e.key === "Enter") { e.preventDefault(); this.escolher(this.marcado); }
    });
  }

  aberta() { return !$("busca").classList.contains("escondida"); }

  abrir() {
    $("busca").classList.remove("escondida");
    $("busca-campo").value = "";
    this.marcado = 0;
    this.filtrar();
    $("busca-campo").focus();
  }

  fechar() { $("busca").classList.add("escondida"); }

  todos() {
    const app = this.app;
    const telas = [["inicio", "Início"], ["shorts", "Shorts"], ["longos", "Vídeos longos"], ["publicacao", "Publicação"],
      ["redes", "Reels e TikTok"], ["tarefas", "Rodando agora"], ["config", "Configurações"]];
    const lista = telas.map(([t, nome]) => ({ texto: nome, onde: "tela", fazer: () => app.mostrarTela(t) }));
    const acoes = [["Adicionar live", () => app.adicionarLive(false)], ["Juntar partes de uma live", () => app.janelas.juntar([])],
      ["Melhores momentos de série", () => app.janelas.novaSerie()], ["Nova retrospectiva", () => app.janelas.novaRetrospectiva()], ["Liberar espaço", () => app.janelas.espaco()],
      ["Publicar todos os Shorts prontos", () => app.janelas.publicarDe(api("publicar_todos"))],
      ["Contas do robô (Reels e TikTok)", () => { app.mostrarTela("redes"); setTimeout(() => app.janelas.contasDoRobo(app.telas.redes), 600); }],
      ["Gerar os Shorts de vários vídeos (lote)", () => app.janelas.lote()], ["Pessoas e cores da legenda", () => app.janelas.pessoas()],
      ["Marcar a câmera e o jogo", () => app.janelas.camera()], ["Reportar bug", () => app.janelas.reportarBug()]];
    for (const [texto, fazer] of acoes) lista.push({ texto, onde: "ação", fazer });
    for (const p of app._passos()) lista.push({ texto: p.titulo, onde: "próximo passo", fazer: () => app.fazer(p) });
    for (const p of app.projetos) {
      lista.push({ texto: p.nome, onde: "Shorts", fazer: () => { app.telas.shorts.escolhido = p.nome; app.mostrarTela("shorts"); } });
      lista.push({ texto: p.nome, onde: p.analisado ? "abrir no editor" : "editor (precisa analisar)", fazer: () => app.abrirEditor(p.nome) });
    }
    return lista;
  }

  filtrar() {
    const sem = (t) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    const termos = sem($("busca-campo").value).split(/\s+/).filter(Boolean);
    this.itens = this.todos().filter((i) => termos.every((t) => sem(i.texto + " " + i.onde).includes(t))).slice(0, 30);
    $("busca-lista").innerHTML = this.itens.length
      ? this.itens.map((i, k) => `<button class="busca-item ${k === this.marcado ? "marcado" : ""}" role="option" data-k="${k}">
          <span>${esc(i.texto)}</span><small>${esc(i.onde)}</small></button>`).join("")
      : '<div class="nada" style="padding:12px">Nada encontrado.</div>';
    $("busca-lista").querySelectorAll("button[data-k]").forEach((b) => (b.onclick = () => this.escolher(Number(b.dataset.k))));
  }

  mover(passo) {
    if (!this.itens.length) return;
    this.marcado = (this.marcado + passo + this.itens.length) % this.itens.length;
    this.filtrar();
    const el = $("busca-lista").querySelector(".marcado");
    if (el) el.scrollIntoView({ block: "nearest" });
  }

  escolher(k) {
    const item = this.itens[k];
    if (!item) return;
    this.fechar();
    item.fazer();
  }
}

window.App = App;
window.addEventListener("DOMContentLoaded", () => { window.app = new App(); });
