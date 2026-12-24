// EDITOR DE VIDEO da interface nova: player (o do navegador, tocando a copia leve analise\proxy.mp4), lista de
// cortes e linha do tempo. As contas (o que sai, o que acelera, quanto o video fica) e a gravacao sao feitas pelo
// motor em Python (app/interface_web/servidor.py), com o mesmo codigo do Studio. Grava so no "Salvar edicao".
"use strict";

const ICONE = {
  tocar: '<path d="M7 4.5v15l12-7.5z"/>',
  pausar: '<rect x="6" y="4.5" width="4" height="15" rx="1"/><rect x="14" y="4.5" width="4" height="15" rx="1"/>',
  manter: '<path d="M20 6 9 17l-5-5"/>',
  cortar: '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M20 4 8.1 15.9M14.5 14.5 20 20M8.1 8.1 12 12"/>',
  acelerar: '<path d="m13 19 9-7-9-7zM2 19l9-7-9-7z"/>',
};
const VELOCIDADES = [0.5, 1, 1.5, 2, 3, 4];

const $ = (id) => document.getElementById(id);

class Editor {
  constructor(app) {
    this.app = app;
    this.video = $("video");
    this.historico = [];
    this.futuro = [];
    this.filtro = "todos";
    this.velBase = 1;
    this.selecionado = -1;
    this.linha = new LinhaDoTempo($("linha"), {
      aoPular: (t) => this.pular(t),
      aoSelecionar: (k) => this.selecionar(k, false),
      aoAjustar: () => this.aplicar(this.trechos.map((t) => ({ ...t })), true, this.copiaAntesDoArrasto),
      barra: $("linha-rolagem"),
      aoZoom: (z) => { $("tl-zoom").value = Math.round(z * 1000); },
    });
    this._ligar();
    this._legenda();
    const laco = () => { this._quadro(); requestAnimationFrame(laco); };
    requestAnimationFrame(laco);
  }

  // ------------------------------------------------ abrir
  async abrir(projeto) {
    this.projeto = projeto;
    this.app.mostrarTela("editor");
    $("ed-nome").textContent = projeto.nome;
    $("ed-versoes").innerHTML = '<span class="sub"><span class="girando"></span> calculando versões…</span>';
    $("lista-cortes").innerHTML = "";
    const q = `p=${encodeURIComponent(projeto.nome)}`;
    this.q = q;
    const d = await (await fetch(`/api/editor?${q}`)).json();
    if (d.erro) return this.app.avisar(d.erro);
    this.dados = d;
    this.historico = [];
    this.futuro = [];
    this.selecionado = -1;
    this.versao = d.versao_edicao;
    $("video-aviso").classList.toggle("escondida", d.tem_video);
    this.video.src = d.tem_video ? `/midia/video?${q}` : "";
    this.linha.carregar(d, (nome) => `/midia/folha?${q}&f=${encodeURIComponent(nome)}`);
    this._receber(d);
    this._marcarSalvo();
    $("pl-total").textContent = tempoTxt(d.duracao);
    $("ed-dur-original").textContent = tempoTxt(d.duracao);
    this._carregarVersoes();
    this._cortesDoClaude(d.cortes_do_claude);
  }

  /** Os cortes da edicao do Claude nao sao trechos daqui (eles contam na faixa Resultado): quem mexe neles e a revisao. */
  _cortesDoClaude(c) {
    const caixa = $("ed-claude"), tem = !!(c && c.n);
    caixa.classList.toggle("escondida", !tem);
    if (!tem) return;
    caixa.innerHTML = `<span>A edição do Claude também tira ${c.n === 1 ? "1 trecho" : `${c.n} trechos`} (${tempoTxt(c.segundos, true)}).</span><button class="botao">Ver e mudar</button>`;
    caixa.querySelector("button").onclick = () => this.app.janelas.revisarEpisodio(this.projeto.nome);
  }

  /** A revisao do episodio mudou o edicao.json deste projeto: le de novo (senao o Salvar daqui apagaria as escolhas de la). */
  async recarregarSeForDe(nome) {
    if (!this.dados || this.projeto.nome !== nome) return;
    const d = await (await fetch(`/api/editor?${this.q}`)).json().catch(() => null);
    if (!d || d.erro) return;
    this.dados = d;
    this.historico = [];
    this.futuro = [];
    this.selecionado = -1;
    this.versao = d.versao_edicao;
    this._receber(d);
    this._marcarSalvo();
    this._cortesDoClaude(d.cortes_do_claude);
    this._carregarVersoes();
  }

  async _carregarVersoes() {
    const caixa = $("ed-versoes");
    try {
      const r = await (await fetch(`/api/versoes?${this.q}`)).json();
      this.versoes = r.versoes || [];
    } catch { this.versoes = []; }
    caixa.innerHTML = "";
    for (const v of this.versoes) {
      const b = document.createElement("button");
      b.className = "versao" + (v.chave === this.versao ? " ativa" : "");
      b.disabled = !v.sugestoes;
      b.title = v.sugestoes ? `Trocar para a versão ${v.nome}` : "Precisa da análise do Claude (melhores momentos)";
      b.innerHTML = `${v.nome.replace(" (~15 min)", "")}<small>${v.duracao_final ? tempoTxt(v.duracao_final, true) : "—"}</small>`;
      b.onclick = () => this.trocarVersao(v);
      caixa.appendChild(b);
    }
  }

  trocarVersao(v) {
    // igual ao editor de hoje (estado.trocar_versao): ficam so os seus cortes manuais + as sugestoes da versao nova
    const manuais = this.trechos.filter((t) => t.origem === "manual");
    this.versao = v.chave;
    [...$("ed-versoes").children].forEach((b, k) => b.classList.toggle("ativa", this.versoes[k].chave === v.chave));
    this.aplicar(manuais.concat(v.sugestoes.map((s) => ({ ...s }))));
    this.app.avisar(`Versão "${v.nome}"`);
  }

  // ------------------------------------------------ mudar os trechos (sempre passando pelo motor)
  async aplicar(novos, registrar = true, antes) {
    if (registrar) {
      this.historico.push(antes || this.trechos.map((t) => ({ ...t })));
      this.futuro = [];
    }
    const alvo = this.trechos[this.selecionado];
    const r = await (await fetch("/api/resolver", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ p: this.projeto.nome, trechos: novos }),
    })).json();
    if (r.erro) return this.app.avisar(r.erro);
    this._receber(r, alvo);
  }

  _receber(r, alvo) {
    this.trechos = r.trechos;
    this.resultado = r.resultado;
    this.duracaoFinal = r.duracao_final;
    this.copiaAntesDoArrasto = this.trechos.map((t) => ({ ...t }));
    if (alvo) this.selecionado = this.trechos.findIndex((t) => Math.abs(t.inicio - alvo.inicio) < 0.5 || Math.abs(t.fim - alvo.fim) < 0.5);
    this.linha.definirTrechos(this.trechos, this.resultado);
    this.linha.selecionar(this.selecionado);
    $("ed-dur-final").textContent = tempoTxt(this.duracaoFinal);
    const menos = this.dados.duracao ? Math.round((1 - this.duracaoFinal / this.dados.duracao) * 100) : 0;
    $("ed-economia").textContent = menos > 0 ? `−${menos}%` : "sem cortes";
    if (this.salvo !== undefined) this._botaoSalvar();
    $("ed-desfazer").disabled = !this.historico.length;
    $("ed-refazer").disabled = !this.futuro.length;
    this._lista();
  }

  // ------------------------------------------------ salvar
  _foto() { return JSON.stringify({ t: this.trechos, v: this.versao }); }

  _marcarSalvo() {
    this.salvo = this._foto();
    this._botaoSalvar();
  }

  temMudancas() { return !!this.dados && this._foto() !== this.salvo; }

  _botaoSalvar() {
    const b = $("ed-salvar");
    const mudou = this.temMudancas();
    b.textContent = mudou ? "Salvar edição •" : "Salvo";
    b.disabled = !mudou || this.salvando;
  }

  /** calado: quem chamou ja vai abrir a revisao (nao precisa oferecer). */
  async salvar(calado = false) {
    if (!this.temMudancas() || this.salvando) return;
    this.salvando = true;
    this._botaoSalvar();
    try {
      const r = await (await fetch("/api/salvar", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ p: this.projeto.nome, trechos: this.trechos, marcadores: this.dados.marcadores, versao: this.versao }),
      })).json();
      if (r.erro) throw new Error(r.erro);
      this.salvando = false;
      this._marcarSalvo();
      const nome = this.projeto.nome;
      if (!calado) this.app.avisos.mostrar(`Edição salva. O episódio vai ter ${tempoTxt(this.duracaoFinal, true)}.`, "ok",
        [{ texto: "Revisar e gerar", fazer: () => this.app.janelas.revisarEpisodio(nome) }], 12);
    } catch (e) {
      this.salvando = false;
      this._botaoSalvar();
      this.app.avisar(`Não consegui salvar: ${e.message}`);
    }
  }

  desfazer() {
    if (!this.historico.length) return;
    this.futuro.push(this.trechos.map((t) => ({ ...t })));
    this.aplicar(this.historico.pop(), false);
  }

  refazer() {
    if (!this.futuro.length) return;
    this.historico.push(this.trechos.map((t) => ({ ...t })));
    this.aplicar(this.futuro.pop(), false);
  }

  definirAcao(k, acao) {
    const novos = this.trechos.map((t) => ({ ...t }));
    const t = novos[k];
    if (!t) return;
    t.acao = acao;
    t.revisado = true; // voce decidiu: vale mais que a sugestao automatica
    if (acao === "acelerar" && !t.velocidade) t.velocidade = 2;
    this.selecionado = k;
    this.aplicar(novos);
  }

  // ------------------------------------------------ lista de cortes
  _lista() {
    const caixa = $("lista-cortes");
    const itens = this.trechos
      .map((t, k) => ({ t, k }))
      .filter(({ t }) => this.filtro === "todos" || (this.filtro === "manual" ? t.origem === "manual" : t.origem !== "manual"));
    if (!itens.length) {
      caixa.innerHTML = `<div class="sub" style="padding:24px 8px;text-align:center">Nenhum trecho aqui.</div>`;
      return;
    }
    // so monta o HTML de uma vez (rapido mesmo com milhares de trechos de uma live longa)
    caixa.innerHTML = itens.map(({ t, k }) => {
      const cor = t.acao === "acelerar" ? COR_TL.acelera : COR_TL.sugestao[t.motivo] || "#888";
      const nome = t.acao === "acelerar" ? `Acelerar ${t.velocidade || 2}x` : NOMES_MOTIVO[t.motivo] || t.motivo;
      const etiqueta = t.origem === "manual" ? '<span class="item-etiqueta">meu</span>' : t.revisado ? '<span class="item-etiqueta">revisado</span>' : "";
      const botao = (acao, titulo) =>
        `<button data-acao="${acao}" data-k="${k}" title="${titulo}" class="${t.acao === acao ? "ativo" : ""}"><svg viewBox="0 0 24 24">${ICONE[acao]}</svg></button>`;
      return `<div class="item ${k === this.selecionado ? "selecionado" : ""} ${t.acao === "manter" ? "mantido" : ""}" data-k="${k}">
        <div class="item-cor" style="background:${cor}"></div>
        <div><div class="item-titulo">${nome} ${etiqueta}</div>
        <div class="item-info">${tempoTxt(t.inicio)} → ${tempoTxt(t.fim)} · ${tempoTxt(t.fim - t.inicio, true)}</div></div>
        <div class="item-acoes">${botao("manter", "Manter (M)")}${botao("cortar", "Cortar (C)")}${botao("acelerar", "Acelerar (A)")}</div>
      </div>`;
    }).join("");
  }

  selecionar(k, pular = true) {
    this.selecionado = k;
    this.linha.selecionar(k);
    const t = this.trechos[k];
    if (t && pular) { this.pular(t.inicio); this.linha.mostrar(t.inicio, t.fim); }
    document.querySelectorAll("#lista-cortes .item").forEach((el) => el.classList.toggle("selecionado", Number(el.dataset.k) === k));
    document.querySelector(`#lista-cortes .item[data-k="${k}"]`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  // ------------------------------------------------ player
  pular(t) {
    if (!this.dados) return;
    t = Math.max(0, Math.min(this.dados.duracao, t));
    if (this.video.src) this.video.currentTime = t;
    this.linha.solto = false; // escolheu um ponto: a trilha volta a seguir o video
    this.linha.definirTempo(t, false);
    $("pl-agora").textContent = tempoTxt(t);
  }

  tocarPausar() {
    if (!this.video.src) return;
    if (this.video.paused) this.video.play(); else this.video.pause();
  }

  _noResultado(t) {
    const r = this.resultado || [];
    let a = 0, b = r.length - 1;
    while (a <= b) {
      const m = (a + b) >> 1;
      if (r[m].fim <= t) a = m + 1; else if (r[m].inicio > t) b = m - 1; else return r[m];
    }
    return null;
  }

  _quadro() {
    if (!this.dados || this.app.tela !== "editor") return;
    const v = this.video;
    const t = v.currentTime || 0;
    const tocando = !v.paused && !v.ended;
    let estado = "";
    let taxa = this.velBase;
    if (tocando && $("pl-como-ficou").checked) {
      const r = this._noResultado(t);
      if (r && r.acao === "cortar") {
        v.currentTime = Math.min(this.dados.duracao, r.fim + 0.02);
        estado = "Pulou um corte";
        this._estadoAte = performance.now() + 700;
      } else if (r && r.acao === "acelerar") {
        taxa = Math.min(16, this.velBase * r.velocidade);
        estado = `Acelerado ${r.velocidade}x`;
      }
    }
    if (v.playbackRate !== taxa) v.playbackRate = taxa;
    const caixa = $("video-estado");
    if (estado) { caixa.textContent = estado; caixa.classList.add("visivel"); }
    else if (!this._estadoAte || performance.now() > this._estadoAte) caixa.classList.remove("visivel");
    this.linha.definirTempo(t, tocando);
    $("pl-agora").textContent = tempoTxt(t);
  }

  // ------------------------------------------------ botoes e teclado
  _ligar() {
    $("ed-voltar").onclick = () => {
      if (this.temMudancas() && !window.confirm("Você não salvou a edição. Voltar e perder o que mudou?")) return;
      this.video.pause();
      this.dados = null;
      this.app.mostrarTela(this.app.telaAnterior || "inicio");
    };
    $("ed-salvar").onclick = () => this.salvar();
    window.temMudancas = () => this.temMudancas();
    $("pl-tocar").onclick = () => this.tocarPausar();
    $("pl-voltar5").onclick = () => this.pular(this.video.currentTime - 5);
    $("pl-avancar5").onclick = () => this.pular(this.video.currentTime + 5);
    $("ed-desfazer").onclick = () => this.desfazer();
    $("ed-refazer").onclick = () => this.refazer();
    this.video.addEventListener("play", () => { $("ic-tocar").innerHTML = ICONE.pausar; });
    this.video.addEventListener("pause", () => { $("ic-tocar").innerHTML = ICONE.tocar; });
    this.video.addEventListener("error", () => this.app.avisar("O player não conseguiu abrir este vídeo."));

    const vel = $("pl-velocidades");
    vel.innerHTML = VELOCIDADES.map((v) => `<button data-v="${v}" class="${v === 1 ? "ativa" : ""}">${v}x</button>`).join("");
    vel.onclick = (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      this.velBase = Number(b.dataset.v);
      vel.querySelectorAll("button").forEach((x) => x.classList.toggle("ativa", x === b));
    };

    $("tl-zoom").oninput = (e) => this.linha.definirZoom(e.target.value / 1000);
    $("tl-mais").onclick = () => this.linha.definirZoom(this.linha.zoomAtual() + 0.12);
    $("tl-menos").onclick = () => this.linha.definirZoom(this.linha.zoomAtual() - 0.12);

    $("painel-abas").onclick = (e) => {
      const b = e.target.closest(".aba");
      if (!b) return;
      this.filtro = b.dataset.filtro;
      document.querySelectorAll("#painel-abas .aba").forEach((x) => x.classList.toggle("ativa", x === b));
      this._lista();
    };
    $("lista-cortes").onclick = (e) => {
      const acao = e.target.closest("button[data-acao]");
      if (acao) return this.definirAcao(Number(acao.dataset.k), acao.dataset.acao);
      const item = e.target.closest(".item");
      if (item) this.selecionar(Number(item.dataset.k));
    };

    window.addEventListener("keydown", (e) => {
      if (this.app.tela !== "editor" || ["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName) || this.app.ocupado()) return;
      const k = e.key.toLowerCase();
      if (e.ctrlKey && k === "s") { e.preventDefault(); this.salvar(); return; }
      if (e.ctrlKey && k === "z") { e.preventDefault(); this.desfazer(); return; }
      if (e.ctrlKey && (k === "y" || (e.shiftKey && k === "z"))) { e.preventDefault(); this.refazer(); return; }
      if (e.ctrlKey) return;
      if (k === " ") { e.preventDefault(); this.tocarPausar(); }
      else if (k === "arrowleft") this.pular(this.video.currentTime - 5);
      else if (k === "arrowright") this.pular(this.video.currentTime + 5);
      else if (k === "+" || k === "=") this.linha.definirZoom(this.linha.zoomAtual() + 0.1);
      else if (k === "-") this.linha.definirZoom(this.linha.zoomAtual() - 0.1);
      else if (this.selecionado >= 0 && { c: 1, a: 1, m: 1 }[k]) this.definirAcao(this.selecionado, { c: "cortar", a: "acelerar", m: "manter" }[k]);
    });
  }

  _legenda() {
    const itens = [["Fica", COR_TL.mantido], ["Sai", COR_TL.corteLinha], ["Acelera", COR_TL.acelera], ["Silêncio", COR_TL.sugestao.silencio],
      ["Sem jogo", COR_TL.sugestao.sem_jogo], ["Sem ação", COR_TL.sugestao.sem_acao], ["Dúvida / papo fora", COR_TL.sugestao.duvida],
      ["Tentativas", COR_TL.sugestao.tentativas],
      ["Introdução", COR_TL.intro], ["Marcador", COR_TL.marcador]];
    $("legenda").innerHTML = itens.map(([n, c]) => `<span><i style="background:${c}"></i>${n}</span>`).join("");
  }
}

window.Editor = Editor;
