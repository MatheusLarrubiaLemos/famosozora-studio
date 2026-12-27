// O PROPRIO STUDIO nas telas novas (1.30.0): atualizar sem sair daqui, a primeira vez (pasta de trabalho e placa de
// video), pessoas e cores da legenda, marcar a camera e o jogo do Short, as regras dos cortes automaticos, o menu do
// botao direito e reportar um bug. O motor e interface_web/programa.py. Entra nas classes Janelas e App.
"use strict";

// ---------------------------------------------------------- a trilha: ultimos cliques e erros, para o relato de bug
const Trilha = {
  cliques: [], erros: [],
  agora() { return new Date().toTimeString().slice(0, 8); },
  anotar(texto) {
    const t = String(texto).replace(/\s+/g, " ").trim().slice(0, 160);
    if (!t || (this.cliques.length && this.cliques[this.cliques.length - 1][1] === t)) return;
    this.cliques.push([this.agora(), t]);
    if (this.cliques.length > 40) this.cliques.shift();
  },
  erro(texto) {
    this.erros.push([this.agora(), String(texto).slice(-4000)]);
    if (this.erros.length > 5) this.erros.shift();
  },
};
document.addEventListener("click", (e) => {
  const alvo = e.target.closest && e.target.closest("button, a, label, [role=button], [data-nome], tr[data-id]");
  if (!alvo || !window.app) return;
  const janela = document.querySelector("#janela:not(.escondida) .janela-topo h2");
  const nome = alvo.getAttribute("aria-label") || alvo.textContent.trim() || alvo.title;
  Trilha.anotar(`[${janela ? janela.textContent : window.app.tela}] clicou em "${nome.slice(0, 80)}"`);
}, true);
window.addEventListener("error", (e) => Trilha.erro((e.error && e.error.stack) || e.message));
window.addEventListener("unhandledrejection", (e) => Trilha.erro((e.reason && e.reason.stack) || e.reason));

// ---------------------------------------------------------- menu do botao direito
/** Abre um menu no ponto (x, y). itens: [{texto, fazer} ou null (um traco)]. "Reportar bug" entra sempre no fim. */
function abrirMenu(x, y, itens = []) {
  fecharMenu();
  const todos = [...itens, ...(itens.length ? [null] : []), { texto: "🐞 Reportar bug", fazer: () => window.app.janelas.reportarBug() }];
  const el = document.createElement("div");
  el.className = "menu-direito";
  el.setAttribute("role", "menu");
  el.innerHTML = todos.map((i, k) => (i ? `<button role="menuitem" data-k="${k}">${esc(i.texto)}</button>` : "<hr>")).join("");
  document.body.appendChild(el);
  el.style.left = `${Math.max(4, Math.min(x, innerWidth - el.offsetWidth - 8))}px`;
  el.style.top = `${Math.max(4, Math.min(y, innerHeight - el.offsetHeight - 8))}px`;
  el.onclick = (e) => { const b = e.target.closest("[data-k]"); if (b) { fecharMenu(); todos[Number(b.dataset.k)].fazer(); } };
}
function fecharMenu() { document.querySelectorAll(".menu-direito").forEach((m) => m.remove()); }
document.addEventListener("pointerdown", (e) => { if (!e.target.closest(".menu-direito")) fecharMenu(); }, true);
window.addEventListener("keydown", (e) => { if (e.key === "Escape" && document.querySelector(".menu-direito")) { e.stopPropagation(); fecharMenu(); } }, true);
window.addEventListener("blur", fecharMenu);
document.addEventListener("contextmenu", (e) => {
  if (e.defaultPrevented) return; // (a linha do tempo do editor tem o menu dela)
  e.preventDefault();
  const itens = [];
  const campo = e.target.closest("input, textarea");
  const marcado = campo ? campo.value.slice(campo.selectionStart || 0, campo.selectionEnd || 0) : String(getSelection());
  if (marcado) itens.push({ texto: "Copiar", fazer: () => copiarTexto(marcado) });
  abrirMenu(e.clientX, e.clientY, itens);
});

// ---------------------------------------------------------- atualizar e primeira vez
Object.assign(App.prototype, {
  /** Baixa a versao nova aqui mesmo (com a %), abre o instalador e fecha o Studio. */
  async atualizar() {
    if (this.atualizando || !(await esperarOAutomatico(this))) return;
    const continuar = () => api("automatico_segurar", { sim: false }, { calado: true }); // nao atualizou: a edicao automatica volta a andar
    if (window.temMudancas && window.temMudancas() && !(await this.dialogo.confirmar({ titulo: "Atualizar o Studio", sim: "Atualizar sem salvar", perigo: true,
      texto: "Você mexeu na edição e não salvou. Para atualizar, o Studio fecha e isso se perde." }))) return continuar();
    if (this.tarefas.rodando().length && !(await this.dialogo.confirmar({ titulo: "Atualizar o Studio", sim: "Atualizar mesmo assim", perigo: true,
      texto: "Tem tarefa rodando. Para atualizar, o Studio fecha e as tarefas param (o que já foi feito fica).\n\nAtualizar agora?" }))) return continuar();
    const r = await api("atualizar");
    if (!r) return continuar();
    this.atualizando = true;
    const el = this.janelas.abrir({ titulo: "Atualizando o Studio", tamanho: "p", sub: "Pode deixar: quando terminar de baixar, o Studio fecha e o instalador abre.",
      aoFechar: () => { clearInterval(relogio); this.atualizando = false; } });
    el.innerHTML = `<div class="atualizando"><div class="tarefa-frase" data-frase>Procurando a versão nova...</div>
      <div class="barra"><div class="barra-cheia indefinida" data-barra style="width:100%"></div></div></div>
      <footer class="janela-pe"><span class="espaco"></span><button class="botao" data-b="parar">Cancelar</button></footer>`;
    el.querySelector("[data-b=parar]").onclick = async () => { await api("parar", { id: r.tarefa }); continuar(); this.janelas.fechar(); };
    this.tarefas.seguir(r.tarefa, () => true); // o resultado aparece nesta janela
    const relogio = setInterval(async () => {
      const t = await (await fetch(`/api/tarefa?id=${r.tarefa}`)).json().catch(() => null);
      if (!t || !el.isConnected) return;
      const barra = el.querySelector("[data-barra]"), frase = el.querySelector("[data-frase]");
      if (barra) { barra.classList.toggle("indefinida", t.pct == null); barra.style.width = `${t.pct == null ? 100 : t.pct}%`; }
      frase.textContent = t.situacao === "ok" ? t.aviso || "Pronto. O Studio vai abrir de novo." : t.situacao === "rodando" ? [t.frase, t.pct != null ? `${Math.round(t.pct)}%` : ""].filter(Boolean).join(" · ") || "Procurando a versão nova..." : t.erro;
      if (t.situacao === "ok") { clearInterval(relogio); el.querySelector(".janela-pe").remove(); }
      if (t.situacao !== "erro" && t.situacao !== "parado") return;
      clearInterval(relogio);
      continuar();
      frase.classList.add("erro");
      el.querySelector(".barra").remove();
      el.querySelector(".janela-pe").innerHTML = '<span class="espaco"></span><button class="botao" data-b="pagina">Abrir a página do download</button><button class="botao principal" data-b="de-novo">Tentar de novo</button>';
      el.querySelector("[data-b=pagina]").onclick = () => api("atualizar_pagina");
      el.querySelector("[data-b=de-novo]").onclick = async () => { await this.janelas.fechar(); this.atualizar(); };
    }, 500);
  },

  /** Na primeira vez pergunta onde ficam os videos; com placa NVIDIA desligada, oferece ligar (uma vez so). */
  async primeiraVez() {
    const r = await api("primeira_vez", {}, { calado: true });
    const p = r && r.perguntar;
    if (!p) return;
    if (p.pasta) {
      let escolha = null;
      while (!escolha) {
        escolha = await this.dialogo.escolher({ titulo: "Bem-vindo ao FamosoZora Studio", texto: `Os vídeos e projetos em produção vão ficar nesta pasta:\n\n${p.pasta}`,
          opcoes: [{ valor: "outra", texto: "Escolher outra pasta…" }, { valor: "essa", texto: "Usar essa pasta", tipo: "principal" }] });
        if (escolha === "outra") { const m = await api("config_mudar_pasta"); if (m && m.mudou) return; escolha = null; }
      }
      if (await api("config_pasta_padrao")) { this.carregarInfo(); this.recarregar(); }
      return this.primeiraVez(); // (a placa de video vem depois da pasta)
    }
    await api("config_gpu_perguntou", {}, { calado: true });
    if (await this.dialogo.confirmar({ titulo: "Placa de vídeo NVIDIA encontrada", sim: "Ativar a placa", nao: "Agora não",
      texto: "Quer ativar a placa de vídeo para transcrever muito mais rápido?\n\nVai baixar cerca de 1 GB (só uma vez)." }) && (await api("config_gpu"))) this.avisar("Ativando a placa de vídeo. Acompanhe em Rodando agora.");
  },
});

Object.assign(Janelas.prototype, {
  // ==================================================================== PESSOAS E CORES
  async pessoas(aoMudar = null) {
    const app = this.app;
    let d = await api("pessoas");
    if (!d) return;
    const el = this.abrir({ titulo: "Pessoas e cores da legenda", tamanho: "p", sub: "Cada pessoa tem uma cor na legenda, em todos os vídeos. A pessoa padrão fica com as falas que você não ligou a ninguém." , aoFechar: aoMudar });
    el.innerHTML = `<div class="pessoas" data-lista></div><footer class="janela-pe"><input class="campo" data-novo placeholder="Nome da pessoa nova" aria-label="Nome da pessoa nova"><button class="botao principal" data-b="adicionar">${icone("mais")} Adicionar</button></footer>`;
    const desenhar = () => {
      el.querySelector("[data-lista]").innerHTML = d.pessoas.map((p, k) => `<div class="pessoa" data-k="${k}">
        <input type="color" value="${esc(p.cor)}" list="cores-legenda" aria-label="Cor de ${esc(p.nome)}">
        <input class="campo" data-nome value="${esc(p.nome)}" aria-label="Nome" style="color:${esc(p.cor)}">
        <label class="opcao"><input type="radio" name="padrao" ${p.padrao ? "checked" : ""}><span>padrão</span></label>
        <button class="botao fantasma icone" data-b="excluir" ${p.padrao ? "disabled" : ""} title="${p.padrao ? "A pessoa padrão não pode ser excluída" : `Excluir ${esc(p.nome)}`}">${icone("lixo")}</button>
        ${p.dificil ? '<small class="aviso">Cor escura: difícil de ler com a borda preta da legenda.</small>' : ""}</div>`).join("")
        + `<datalist id="cores-legenda">${d.cores.map((c) => `<option value="${c}">`).join("")}</datalist>`;
    };
    const mudar = async (dados) => { d = (await api("config_pessoa", dados)) || d; desenhar(); };
    el.onclick = async (e) => {
      const b = e.target.closest("[data-b]");
      if (!b) return;
      if (b.dataset.b === "adicionar") {
        const campo = el.querySelector("[data-novo]"), nome = campo.value.trim();
        if (!nome) return campo.focus();
        await mudar({ op: "adicionar", nome, cor: d.cores.find((c) => !d.pessoas.some((p) => p.cor === c)) || d.cores[1] });
        if (d.pessoas.some((p) => p.nome === nome)) campo.value = "";
      } else {
        const p = d.pessoas[b.closest("[data-k]").dataset.k];
        if (await app.dialogo.confirmar({ titulo: `Excluir ${p.nome}?`, texto: "As falas dela voltam para a pessoa padrão.", sim: "Excluir", perigo: true })) mudar({ op: "excluir", nome: p.nome });
      }
    };
    el.onchange = (e) => {
      const linha = e.target.closest("[data-k]");
      if (!linha) return;
      const nome = d.pessoas[linha.dataset.k].nome;
      if (e.target.type === "color") mudar({ op: "cor", nome, cor: e.target.value });
      else if (e.target.type === "radio") mudar({ op: "padrao", nome });
      else mudar({ op: "renomear", nome, novo: e.target.value });
    };
    el.querySelector("[data-novo]").onkeydown = (e) => { if (e.key === "Enter") el.querySelector("[data-b=adicionar]").click(); };
    desenhar();
  },

  // ==================================================================== MARCAR A CAMERA E O JOGO
  async camera(aoFechar = null) {
    const app = this.app;
    const d = await api("camera_abrir");
    if (!d || d.cancelou) { if (aoFechar) aoFechar(); return; }
    const el = this.abrir({ titulo: "Marcar a câmera e o jogo", tamanho: "g", sub: `${d.nome} · vale para todos os próximos Shorts: a câmera em cima, o jogo embaixo.`, aoFechar });
    const areas = { camera: null, jogo: null };
    let passo = "camera";
    const proporcao = () => (passo === "camera" ? d.formato_camera : d.formato_jogo) * (d.altura / d.largura); // em fracoes do quadro
    const desenhar = () => {
      const caixa = (qual) => (areas[qual] ? `<div class="marca-area ${qual}" style="left:${areas[qual][0] * 100}%;top:${areas[qual][1] * 100}%;width:${areas[qual][2] * 100}%;height:${areas[qual][3] * 100}%"><span>${qual === "camera" ? "Câmera" : "Jogo"}</span></div>` : "");
      el.querySelector("[data-areas]").innerHTML = caixa("camera") + caixa("jogo");
      el.querySelector("[data-dica]").innerHTML = passo === "camera"
        ? "<strong>1 de 2 · Câmera.</strong> Arraste um retângulo em cima do seu rosto. O formato é fixo; errou, é só arrastar de novo."
        : "<strong>2 de 2 · Jogo.</strong> Arraste em volta da parte do jogo que deve aparecer, ou use o centro da tela.";
      el.querySelector("[data-b=voltar]").classList.toggle("escondida", passo === "camera");
      el.querySelector("[data-b=centro]").classList.toggle("escondida", passo === "camera");
      el.querySelector("[data-b=ok]").disabled = !areas[passo];
      el.querySelector("[data-b=ok]").textContent = passo === "camera" ? "Continuar" : "Ver como fica";
    };
    el.innerHTML = `<div class="marcar"><div data-dica></div><div class="marcar-quadro"><div class="marcar-imagem" data-imagem><img src="${d.imagem}" alt="" draggable="false"><div data-areas></div></div></div></div>
      <footer class="janela-pe"><button class="botao" data-b="voltar">Voltar</button><span class="espaco"></span><button class="botao" data-b="centro">Usar o centro da tela</button><button class="botao principal" data-b="ok"></button></footer>`;
    const quadro = el.querySelector("[data-imagem]");
    quadro.onpointerdown = (e) => {
      e.preventDefault();
      quadro.setPointerCapture(e.pointerId);
      const r = quadro.getBoundingClientRect();
      const em = (v) => [Math.max(0, Math.min(1, (v.clientX - r.left) / r.width)), Math.max(0, Math.min(1, (v.clientY - r.top) / r.height))];
      const [x0, y0] = em(e);
      quadro.onpointermove = (v) => {
        const [x, y] = em(v), dir = x < x0 ? -1 : 1, baixo = y < y0 ? -1 : 1;
        const cabeL = dir > 0 ? 1 - x0 : x0, cabeA = baixo > 0 ? 1 - y0 : y0; // nao passa da borda
        const larg = Math.min(Math.max(Math.abs(x - x0), Math.abs(y - y0) * proporcao()), cabeL, cabeA * proporcao());
        const alt = larg / proporcao();
        if (larg < 0.02) return;
        areas[passo] = [dir > 0 ? x0 : x0 - larg, baixo > 0 ? y0 : y0 - alt, larg, alt].map((n) => Math.round(n * 1e5) / 1e5);
        desenhar();
      };
      quadro.onpointerup = () => { quadro.onpointermove = quadro.onpointerup = null; };
    };
    const previa = async () => {
      const ok = el.querySelector("[data-b=ok]");
      ok.disabled = true;
      ok.innerHTML = '<span class="girando"></span> Montando...';
      const r = await api("camera_previa", areas);
      desenhar();
      if (!r) return;
      const gostou = await app.dialogo._abrir(`<h2>Assim vai ficar o Short</h2><img class="marcar-previa" src="${r.imagem}" alt="Prévia do Short"><div class="dialogo-botoes"><button class="botao" data-nao>Marcar de novo</button><button class="botao principal" data-sim>Salvar</button></div>`,
        (caixa, fechar) => { caixa.querySelector("[data-nao]").onclick = () => fechar(false); caixa.querySelector("[data-sim]").onclick = () => fechar(true); });
      if (!gostou) { areas.camera = areas.jogo = null; passo = "camera"; return desenhar(); }
      const s = await api("config_camera", areas);
      if (s) { app.avisar(s.texto, "ok"); this.fechar(); }
    };
    el.querySelector(".janela-pe").onclick = (e) => {
      const b = e.target.closest("[data-b]");
      if (!b) return;
      if (b.dataset.b === "voltar") { passo = "camera"; areas.jogo = null; desenhar(); }
      else if (b.dataset.b === "centro") { areas.jogo = null; previa(); }
      else if (passo === "camera") { passo = "jogo"; desenhar(); }
      else previa();
    };
    desenhar();
  },

  // ==================================================================== REGRAS DOS CORTES AUTOMATICOS
  async regrasDeCorte() {
    const app = this.app;
    let d = await api("regras"), qual = 0;
    if (!d) return;
    const el = this.abrir({ titulo: "Cortes automáticos", tamanho: "m", sub: "As regras que o Studio usa para sugerir cortes. Valem para as próximas análises (ou “Analisar de novo” no editor)." });
    const desenhar = () => {
      const t = d.tipos[qual];
      el.innerHTML = `<div class="regras"><label class="linha-numero"><span>O editor abre na versão</span><select class="campo medio" data-versao>${d.versoes.map(([c, n]) => `<option value="${c}" ${c === d.versao ? "selected" : ""}>${esc(n)}</option>`).join("")}</select></label>
        <label class="linha-numero"><span>Saídas, esperas e farm num episódio de série</span><select class="campo medio" data-serie-modo>${[["marcar", "Só marcar"], ["cortar", "Cortar sozinho"]].map(([c, n]) => `<option value="${c}" ${c === d.serie_modo ? "selected" : ""}>${n}</option>`).join("")}</select></label>
        <div class="abas">${d.tipos.map((x, k) => `<button class="aba ${k === qual ? "ativa" : ""}" data-tipo="${k}">${esc(x.nome)}</button>`).join("")}</div>
        <div>${t.campos.map((c) => (c.liga ? `<label class="opcao"><input type="checkbox" data-campo="${c.chave}" ${c.valor ? "checked" : ""}><span>${esc(c.texto)}</span></label>`
          : `<label class="linha-numero"><span>${esc(c.texto)}</span><input class="campo curto" inputmode="decimal" data-campo="${c.chave}" value="${esc(String(c.valor).replace(".", ","))}"></label>`)).join("")}</div></div>
        <footer class="janela-pe"><button class="botao" data-b="padrao">Voltar ao padrão</button><span class="espaco"></span><button class="botao principal" data-b="salvar">Salvar</button></footer>`;
    };
    el.onclick = async (e) => {
      const aba = e.target.closest("[data-tipo]"), b = e.target.closest("[data-b]");
      if (aba) { qual = Number(aba.dataset.tipo); return desenhar(); }
      if (!b) return;
      const tipo = d.tipos[qual].tipo;
      if (b.dataset.b === "padrao") {
        if (!(await app.dialogo.confirmar({ titulo: "Voltar ao padrão", texto: `As regras de “${d.tipos[qual].nome}” voltam a ser as que vêm com o Studio.`, sim: "Voltar ao padrão" }))) return;
        d = (await api("config_regras", { tipo, voltar: true })) || d;
        return desenhar();
      }
      const regras = Object.fromEntries([...el.querySelectorAll("[data-campo]")].map((c) => [c.dataset.campo, c.type === "checkbox" ? c.checked : c.value]));
      const r = await api("config_regras", { tipo, regras });
      if (r) { d = r; desenhar(); app.avisar("Regras salvas.", "ok"); }
    };
    el.onchange = async (e) => {
      if ("serieModo" in e.target.dataset) { const r = await api("config_serie_modo", { modo: e.target.value }); if (r) { d.serie_modo = r.modo; app.avisar("Salvo. Vale para as próximas análises.", "ok"); } return; }
      if ("versao" in e.target.dataset && (await api("config_versao_padrao", { versao: e.target.value }))) { d.versao = e.target.value; app.avisar("Salvo.", "ok"); }
    };
    desenhar();
  },

  // ==================================================================== REPORTAR UM BUG
  /** Vai numa pergunta por cima de tudo: assim a janela que estava aberta (com o que voce mexeu) nao se perde. */
  async reportarBug() {
    const app = this.app;
    const topo = document.querySelector("#janela:not(.escondida) .janela-topo h2");
    const t = app.telas[app.tela];
    const contexto = { "Tela aberta": app.tela, "Janela aberta": topo ? topo.textContent : "nenhuma",
      "Projeto escolhido": app.tela === "editor" && app.editor.projeto ? app.editor.projeto.nome : (t && t.escolhido) || "nenhum",
      "Projetos na lista": app.projetos.length, "Tamanho da janela": `${innerWidth} x ${innerHeight}` };
    const cliques = [...Trilha.cliques];
    const resposta = await app.dialogo._abrir(`<h2>Reportar bug</h2>
      <div class="dialogo-texto">Conte o que aconteceu e o que você esperava. A primeira linha vira o título.<br>O GitHub do Studio é público: confira o texto no navegador antes de enviar.</div>
      <textarea class="campo" rows="7" aria-label="O que aconteceu"></textarea>
      <label class="opcao"><input type="checkbox" checked><span>Incluir o fim do registro de erros (studio.log)<small>Junto vão a versão, a tela aberta, os últimos cliques e os erros. Nome de usuário, e-mail e senhas são escondidos.</small></span></label>
      <div class="dialogo-botoes"><button class="botao" data-nao>Cancelar</button><button class="botao principal" data-sim>Enviar (abre o GitHub)</button></div>`,
      (caixa, fechar) => {
        caixa.querySelector("[data-nao]").onclick = () => fechar(null);
        caixa.querySelector("[data-sim]").onclick = () => { const c = caixa.querySelector("textarea"); if (c.value.trim()) fechar({ descricao: c.value, log: caixa.querySelector("[type=checkbox]").checked }); else c.focus(); };
      });
    if (resposta && (await api("reportar_bug", { ...resposta, contexto, cliques, erros: Trilha.erros }))) app.avisar("O navegador abriu com o bug preenchido: confira e clique em “Create” para enviar.", "ok");
  },
});
window.abrirMenu = abrirMenu;
window.Trilha = Trilha;

// ---------------------------------------------------------------- F11 = tela cheia; Ctrl+1..9 = telas; arrastar um video para a janela
window.addEventListener("keydown", (e) => {
  if (e.key === "F11") { e.preventDefault(); api("tela_cheia"); }
  if (e.ctrlKey && !e.shiftKey && !e.altKey && /^[1-9]$/.test(e.key)) { // Ctrl+1, Ctrl+2...: as telas, na ordem do menu
    const item = [...document.querySelectorAll(".menu-item[data-tela]")].filter((b) => !b.hidden)[Number(e.key) - 1];
    if (item) { e.preventDefault(); item.click(); }
  }
});
for (const qual of ["dragover", "drop"]) window.addEventListener(qual, (e) => { // sem isto a janela abriria o video no lugar do Studio
  if ([...(e.dataTransfer ? e.dataTransfer.types : [])].includes("Files")) e.preventDefault();
});
