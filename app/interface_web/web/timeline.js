// LINHA DO TEMPO do editor no prototipo (um <canvas> desenhado pela placa de video do navegador).
// Faixas, de cima para baixo: regua | miniaturas | onda do som | sugestoes (cortes) | resultado | marcadores | episodios.
// O "Ajustar o corte" do Short (ajustar.js) usa a mesma linha com outras faixas (FAIXAS_SHORT) e o comeco e o fim do corte.
// Roda = zoom onde o mouse esta; Shift + roda (ou a roda de lado) = andar; clicar = pular para o ponto; clicar num trecho = selecionar;
// divisoes = onde voce apertou D: clicar entre duas escolhe o pedaco (aoPedaco), e o Delete tira ele.
// arrastar a borda de um trecho = ajustar. Embaixo tem a barra de rolagem (arrastar = andar pela live). Botao direito = o que da para fazer ali.
"use strict";

const COR = {
  fundo: "#0f0f0f", calha: "#181818", borda: "#2a2a2a", texto: "#b4b4b4", textoForte: "#ededed",
  regua: "#1c1c1c", tracinho: "#4a4a4a", onda: "#6b8fb3", ondaCortada: "#3a3f47",
  mantido: "#4f7a3f", corte: "#5a2523", corteLinha: "#a04040", acelera: "#3d6e9e", intro: "#6fa8dc",
  marcador: "#c9a6f2", cabeca: "#ffffff", passando: "rgba(255,255,255,0.35)", selecao: "#ffffff",
  sugestao: { silencio: "#d9534f", sem_jogo: "#8a8a8a", sem_acao: "#9b6bd6", papo_fora: "#e0b050",
              duvida: "#e0b050", fora_melhores: "#5b6e86", tentativas: "#4fa3a5", espera_inicio: "#7f8fb0", saida: "#c17fb0", espera_amigo: "#8a9ac0", farm: "#9a8f5b", manual: "#ff9f1c" },
};
const NOMES_MOTIVO = { silencio: "Silêncio", sem_jogo: "Sem jogo", sem_acao: "Sem ação", papo_fora: "Papo fora",
                       duvida: "Dúvida", fora_melhores: "Fora dos melhores", tentativas: "Tentativas repetidas", espera_inicio: "Espera do começo", saida: "Saída", espera_amigo: "Esperando", farm: "Farm",
                       manual: "Manual" };
const CALHA = 88; // coluna da esquerda, com o nome de cada faixa
const FAIXAS = [
  ["regua", "Tempo", 0, 22], ["mini", "Imagens", 24, 54], ["onda", "Som", 80, 44],
  ["sugestoes", "Sugestões", 128, 22], ["resultado", "Resultado", 154, 18], ["marcadores", "Marcadores", 176, 24], ["episodios", "Episódios", 204, 22],
];
const FAIXAS_SHORT = [["regua", "Tempo", 0, 22], ["onda", "Som", 24, 62], ["sugestoes", "Sugestões", 90, 26], ["resultado", "Resultado", 120, 20], ["falas", "Falas", 144, 26]];
const PEGA = 6; // pixels perto da borda que contam como "pegar a borda"
const PASSOS_REGUA = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200];

function tempoTxt(s, curto) {
  s = Math.max(0, s || 0);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), seg = Math.floor(s % 60);
  const mm = String(m).padStart(2, "0"), ss = String(seg).padStart(2, "0");
  if (curto) return h ? `${h}:${mm}:${ss}` : `${m}:${ss}`;
  return `${h}:${mm}:${ss}`;
}

class LinhaDoTempo {
  constructor(canvas, eventos, opcoes = {}) {
    this.faixas = opcoes.faixas || FAIXAS;
    this.faixa = Object.fromEntries(this.faixas.map(([k, , y, h]) => [k, { y, h }]));
    this.pixelsMax = opcoes.pixelsMax || 60; // o zoom mais de perto (pixels por segundo)
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.ev = eventos; // {aoPular(t), aoSelecionar(k), aoAjustar(k, lado, livre), aoEpisodio(k), aoDivisa(k, t, livre), aoLimite(lado, t, livre), aoMenu(ponto)}
    this.duracao = 1;
    this.ini = 0; // segundo que aparece na borda esquerda
    this.pps = 1; // pixels por segundo
    this.tempo = 0;
    this.trechos = [];
    this.resultado = [];
    this.protegidos = [];
    this.marcadores = [];
    this.episodios = []; // a live separada em varios (vazio = um episodio so)
    this.lugares = []; // lugares bons para dividir (sem o Claude)
    this.limites = null; // Short: [comeco, fim] do corte
    this.falas = [];
    this.marcas = {}; // I e O: { a, b }
    this.divisoes = []; // onde voce dividiu o que fica (D), em ordem
    this.pedaco = null; // o pedaco escolhido: { inicio, fim }
    this.selecionado = -1;
    this.andares = [];
    this.mouse = null;
    this.arrasto = null;
    this.folhas = new Map();
    this.solto = false; // voce rolou para longe da cabeca de leitura: a trilha para de seguir o video
    this.sujo = true;
    new ResizeObserver(() => this.medir()).observe(canvas.parentElement);
    this._ligarMouse();
    this._ligarBarra(eventos.barra);
    const quadro = () => { if (this.sujo) this.desenhar(); requestAnimationFrame(quadro); };
    requestAnimationFrame(quadro);
  }

  // ------------------------------------------------ dados
  carregar(d, urlFolha) {
    this.duracao = Math.max(1, d.duracao || 1);
    this.urlFolha = urlFolha;
    this.mini = d.miniaturas;
    this.folhas = new Map();
    this.capitulos = d.capitulos || [];
    this.marcas = {};
    this.divisoes = [];
    this.pedaco = null;
    this.lugares = [];
    this.falas = d.falas || [];
    this.definirResto(d);
    this._montarOnda(d.onda, d.onda_ms);
    this.definirTrechos(d.trechos, d.resultado);
    this.medir();
    this.definirZoom(0);
  }

  /** Marcadores, partes protegidas, episodios e (no Short) o comeco e o fim do corte. */
  definirResto(d) {
    const meus = d.marcadores || [];
    const repetido = (c) => meus.some((m) => m.tipo === "capitulo" && Math.abs(m.tempo - c.tempo) < 10);
    this.marcadores = meus.concat((this.capitulos || []).filter((c) => !repetido(c)).map((c) => ({ ...c, tipo: "capitulo", fixo: true })));
    this.protegidos = d.protegidos || [];
    this.episodios = (d.lista_episodios || []).length > 1 ? d.lista_episodios.map((e) => ({ ...e })) : [];
    this.limites = d.limites ? [...d.limites] : null;
    this.sujo = true;
  }

  definirTrechos(trechos, resultado) {
    this.trechos = trechos || [];
    this.resultado = resultado || [];
    this.sujo = true;
  }

  _montarOnda(b64, ms) {
    // a onda vem em bytes (0-255, um pico a cada "ms" milissegundos). Monta "andares" (cada um com a metade dos
    // pontos, guardando o maior de cada par): assim o desenho e rapido mesmo numa live de 9 h, com qualquer zoom.
    this.ondaMs = ms || 10;
    this.andares = [];
    if (!b64) return;
    const bin = atob(b64);
    let atual = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) atual[i] = bin.charCodeAt(i);
    this.andares.push(atual);
    while (atual.length > 1) {
      const prox = new Uint8Array(Math.ceil(atual.length / 2));
      for (let i = 0; i < prox.length; i++) prox[i] = Math.max(atual[2 * i], atual[2 * i + 1] || 0);
      this.andares.push(prox);
      atual = prox;
    }
    this.ondaMaior = Math.max(1, atual[0]); // a onda e desenhada em proporcao ao som mais alto da live
  }

  _pico(t0, t1) {
    if (!this.andares.length) return 0;
    const s0 = Math.max(0, Math.floor((t0 * 1000) / this.ondaMs));
    const s1 = Math.max(s0 + 1, Math.ceil((t1 * 1000) / this.ondaMs));
    const andar = Math.min(this.andares.length - 1, Math.max(0, Math.floor(Math.log2(s1 - s0))));
    const v = this.andares[andar];
    let maior = 0;
    for (let i = s0 >> andar, fim = Math.min(v.length - 1, (s1 - 1) >> andar); i <= fim; i++) if (v[i] > maior) maior = v[i];
    return maior / this.ondaMaior;
  }

  // ------------------------------------------------ zoom e posicao
  medir() {
    const caixa = this.canvas.parentElement.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    this.larg = caixa.width;
    this.alt = caixa.height;
    this.canvas.width = Math.round(caixa.width * dpr);
    this.canvas.height = Math.round(caixa.height * dpr);
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const antes = this.ppsMin;
    this.ppsMin = this.util() / this.duracao;
    if (!antes || this.pps < this.ppsMin) this.pps = this.ppsMin;
    this._limitar();
    this.sujo = true;
  }

  util() { return Math.max(50, (this.larg || 800) - CALHA); }
  ppsMax() { return Math.max(this.pixelsMax, this.ppsMin * 1.01); }
  x(t) { return CALHA + (t - this.ini) * this.pps; }
  t(x) { return this.ini + (x - CALHA) / this.pps; }
  fimVisivel() { return this.ini + this.util() / this.pps; }

  _limitar() {
    const max = Math.max(0, this.duracao - this.util() / this.pps);
    this.ini = Math.min(max, Math.max(0, this.ini));
  }

  zoomAtual() { // 0 (live inteira) a 1 (bem perto), em escala logaritmica
    const a = Math.log(this.ppsMin), b = Math.log(Math.max(this.ppsMin * 1.0001, this.ppsMax()));
    return (Math.log(this.pps) - a) / (b - a);
  }

  definirZoom(z, ancoraX) {
    z = Math.min(1, Math.max(0, z));
    const a = Math.log(this.ppsMin), b = Math.log(Math.max(this.ppsMin * 1.0001, this.ppsMax()));
    const ax = ancoraX ?? (this.x(this.tempo) >= CALHA && this.x(this.tempo) <= this.larg ? this.x(this.tempo) : CALHA + this.util() / 2);
    const tAncora = this.t(ax);
    this.pps = Math.exp(a + (b - a) * z);
    this.ini = tAncora - (ax - CALHA) / this.pps;
    this._limitar();
    this.sujo = true;
    this.ev.aoZoom?.(z);
  }

  definirTempo(t, seguir) {
    this.tempo = t;
    const x = this.x(t);
    if (x >= CALHA && x <= CALHA + this.util() * 0.88) this.solto = false; // ela voltou para a vista: segue de novo
    if (seguir && !this.arrasto && !this.solto) {
      if (x > CALHA + this.util() * 0.88 || x < CALHA) { this.ini = t - (this.util() * 0.12) / this.pps; this._limitar(); }
    }
    this.sujo = true;
  }

  mostrar(inicio, fim) { // garante que o trecho aparece (ao clicar na lista)
    if (inicio < this.ini || fim > this.fimVisivel()) {
      this.ini = inicio - (this.util() * 0.2) / this.pps;
      this._limitar();
      this.sujo = true;
    }
  }

  selecionar(k) { this.selecionado = k; this.sujo = true; }

  // ------------------------------------------------ mouse
  _faixaEm(y) {
    for (const [k, , fy, fh] of this.faixas) if (y >= fy - 2 && y < fy + fh + 2) return k;
    return null;
  }

  _trechoEm(x) {
    const t = this.t(x);
    let melhor = -1;
    this.trechos.forEach((tr, k) => { if (t >= tr.inicio && t <= tr.fim && (melhor < 0 || tr.fim - tr.inicio < this.trechos[melhor].fim - this.trechos[melhor].inicio)) melhor = k; });
    return melhor;
  }

  _divisaEm(x) { return this.episodios.findIndex((e, k) => k + 1 < this.episodios.length && Math.abs(this.x(e.fim) - x) <= PEGA); }

  _limiteEm(x) {
    if (!this.limites) return null;
    const perto = this.limites.map((t) => Math.abs(this.x(t) - x));
    if (Math.min(...perto) > PEGA + 2) return null;
    return perto[0] <= perto[1] ? "inicio" : "fim";
  }

  _bordaEm(x) {
    for (let k = 0; k < this.trechos.length; k++) {
      const tr = this.trechos[k];
      if (Math.abs(this.x(tr.inicio) - x) <= PEGA) return { k, lado: "inicio" };
      if (Math.abs(this.x(tr.fim) - x) <= PEGA) return { k, lado: "fim" };
    }
    return null;
  }

  _ligarMouse() {
    const c = this.canvas;
    const pos = (e) => { const r = c.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
    c.addEventListener("mousemove", (e) => {
      this.mouse = pos(e);
      if (this.arrasto) return this._arrastar(this.mouse);
      const f = this._faixaEm(this.mouse.y), mx = this.mouse.x;
      const borda = f === "sugestoes" ? this._bordaEm(mx) || this._limiteEm(mx) : f === "episodios" ? this._divisaEm(mx) >= 0 : this._limiteEm(mx);
      c.style.cursor = borda ? "ew-resize" : this.mouse.x < CALHA ? "default" : "pointer";
      this.sujo = true;
    });
    c.addEventListener("mouseleave", () => { this.mouse = null; this.sujo = true; });
    c.addEventListener("mousedown", (e) => {
      const p = pos(e);
      if (p.x < CALHA || e.button !== 0) return;
      const faixa = this._faixaEm(p.y);
      if (["mini", "onda", "resultado"].includes(faixa)) this.ev.aoPedaco?.(this.t(p.x), faixa === "resultado");
      if (faixa === "sugestoes") {
        const borda = this._bordaEm(p.x);
        if (borda) {
          const tr = this.trechos[borda.k];
          this.arrasto = { tipo: "borda", livre: e.altKey, ...borda, original: { inicio: tr.inicio, fim: tr.fim } };
          this.selecionado = borda.k;
          this.ev.aoSelecionar(borda.k);
          return;
        }
        const k = this._trechoEm(p.x);
        if (k >= 0) {
          this.selecionado = k;
          this.ev.aoSelecionar(k);
          this.ev.aoPular(this.trechos[k].inicio);
          this.sujo = true;
          return;
        }
      }
      if (faixa === "episodios" && this.episodios.length) {
        const divisa = this._divisaEm(p.x);
        if (divisa >= 0) { this.arrasto = { tipo: "divisa", k: divisa, t: this.episodios[divisa].fim }; return; }
        this.ev.aoEpisodio?.(this.episodios.findIndex((ep) => this.t(p.x) < ep.fim));
        return;
      }
      const lado = this._limiteEm(p.x);
      if (lado) { this.arrasto = { tipo: "limite", lado }; return; }
      this.arrasto = { tipo: "pular" };
      this._arrastar(p);
    });
    c.addEventListener("contextmenu", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const p = pos(e), t = Math.min(this.duracao, Math.max(0, this.t(Math.max(CALHA, p.x))));
      const naFaixa = ["sugestoes", "resultado"].includes(this._faixaEm(p.y));
      const marca = this.marcadores.find((m) => !m.fixo && Math.abs(this.x(m.tempo) - p.x) <= 9 && this._faixaEm(p.y) === "marcadores");
      this.ev.aoMenu?.({ t, k: naFaixa ? this._trechoEm(p.x) : -1, marcador: marca || null, x: e.clientX, y: e.clientY });
    });
    window.addEventListener("mouseup", (e) => {
      const a = this.arrasto;
      this.arrasto = null;
      if (a?.tipo === "borda") {
        const tr = this.trechos[a.k];
        if (tr.inicio !== a.original.inicio || tr.fim !== a.original.fim) this.ev.aoAjustar(a.k, a.lado, e.altKey);
      } else if (a?.tipo === "divisa" && a.mudou) this.ev.aoDivisa?.(a.k, a.t, e.altKey);
      else if (a?.tipo === "limite" && a.mudou) this.ev.aoLimite?.(a.lado, this.limites[a.lado === "inicio" ? 0 : 1], e.altKey);
    });
    c.addEventListener("wheel", (e) => {
      e.preventDefault();
      const p = pos(e);
      const deLado = Math.abs(e.deltaX) > Math.abs(e.deltaY);
      if (deLado || e.shiftKey) this.rolarPara(this.ini + (deLado ? e.deltaX : e.deltaY) / this.pps);
      else {
        this.definirZoom(this.zoomAtual() - e.deltaY * 0.0006, Math.max(CALHA, p.x));
        this.solto = true; // aproximou longe do video: a trilha fica onde voce esta olhando
      }
    }, { passive: false });
  }

  // ------------------------------------------------ barra de rolagem (embaixo da trilha)
  rolarPara(ini) {
    this.ini = ini;
    this.solto = true;
    this._limitar();
    this.sujo = true;
  }

  _medidasBarra() { // a barra inteira e a live; a "pega" e o pedaco que aparece (nunca menor que 36 px)
    const larg = this.util(), visivel = larg / this.pps;
    const pega = Math.min(larg, Math.max(36, (larg * visivel) / this.duracao));
    return { larg, visivel, pega, sobra: larg - pega, max: Math.max(0, this.duracao - visivel) };
  }

  _ligarBarra(barra) {
    this.barra = barra;
    if (!barra) return;
    this.pega = barra.firstElementChild;
    barra.style.marginLeft = `${CALHA}px`;
    let agarrou = null; // onde, dentro da pega, o mouse segurou
    const mover = (e) => {
      const m = this._medidasBarra();
      if (m.sobra > 0) this.rolarPara(((e.clientX - barra.getBoundingClientRect().left - agarrou) / m.sobra) * m.max);
    };
    barra.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      const r = this.pega.getBoundingClientRect();
      // clicou fora da pega: ela vem para o mouse (e da para continuar arrastando)
      agarrou = e.clientX >= r.left && e.clientX <= r.right ? e.clientX - r.left : r.width / 2;
      barra.setPointerCapture(e.pointerId);
      barra.classList.add("pegando");
      mover(e);
    });
    barra.addEventListener("pointermove", (e) => { if (agarrou !== null) mover(e); });
    const soltar = () => { agarrou = null; barra.classList.remove("pegando"); };
    barra.addEventListener("pointerup", soltar);
    barra.addEventListener("pointercancel", soltar);
    barra.addEventListener("wheel", (e) => {
      e.preventDefault();
      this.rolarPara(this.ini + (Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY) / this.pps);
    }, { passive: false });
  }

  _desenharBarra() {
    if (!this.barra) return;
    const m = this._medidasBarra(), inteira = m.max < 0.01;
    this.pega.style.width = `${m.pega}px`;
    this.pega.style.transform = `translateX(${inteira ? 0 : (this.ini / m.max) * m.sobra}px)`;
    this.barra.classList.toggle("inteira", inteira);
    this.barra.title = inteira ? "A live inteira já aparece. Aproxime no + para rolar." : "Arraste para andar pela live";
  }

  _arrastar(p) {
    const t = Math.min(this.duracao, Math.max(0, this.t(Math.max(CALHA, p.x))));
    if (this.arrasto.tipo === "pular") { this.ev.aoPular(t); return; }
    if (this.arrasto.tipo === "divisa") {
      const a = this.episodios[this.arrasto.k], b = this.episodios[this.arrasto.k + 1];
      this.arrasto.t = a.fim = b.inicio = Math.max(a.inicio + 1, Math.min(b.fim - 1, t));
      this.arrasto.mudou = this.sujo = true;
      return;
    }
    if (this.arrasto.tipo === "limite") {
      if (this.arrasto.lado === "inicio") this.limites[0] = Math.min(t, this.limites[1] - 1);
      else this.limites[1] = Math.max(t, this.limites[0] + 1);
      this.arrasto.mudou = this.sujo = true;
      return;
    }
    const tr = this.trechos[this.arrasto.k];
    if (this.arrasto.lado === "inicio") tr.inicio = Math.min(t, tr.fim - 0.2);
    else tr.fim = Math.max(t, tr.inicio + 0.2);
    tr.inicio = Math.round(tr.inicio * 1000) / 1000;
    tr.fim = Math.round(tr.fim * 1000) / 1000;
    this.sujo = true;
  }

  // ------------------------------------------------ desenho
  _folha(nome) {
    let img = this.folhas.get(nome);
    if (!img) {
      img = new Image();
      img.onload = () => { this.sujo = true; };
      img.src = this.urlFolha(nome);
      this.folhas.set(nome, img);
    }
    return img.complete && img.naturalWidth ? img : null;
  }

  desenhar() {
    this.sujo = false;
    const g = this.ctx, W = this.larg, H = this.alt;
    if (!W) return;
    g.clearRect(0, 0, W, H);
    g.fillStyle = COR.fundo;
    g.fillRect(0, 0, W, H);
    g.save();
    g.beginPath();
    g.rect(CALHA, 0, W - CALHA, H);
    g.clip();
    this._regua(g);
    if (this.faixa.mini) this._miniaturas(g);
    this._onda(g);
    this._sugestoes(g);
    this._resultado(g);
    if (this.faixa.marcadores) this._marcadores(g);
    if (this.faixa.episodios) this._episodios(g);
    if (this.faixa.falas) this._falas(g);
    this._limites(g);
    this._divisoes(g);
    this._marcas(g);
    this._cabeca(g);
    g.restore();
    this._calha(g);
    this._desenharBarra();
  }

  _calha(g) {
    g.fillStyle = COR.calha;
    g.fillRect(0, 0, CALHA, this.alt);
    g.fillStyle = COR.borda;
    g.fillRect(CALHA - 1, 0, 1, this.alt);
    g.font = "11px 'Segoe UI', system-ui, sans-serif";
    g.textBaseline = "middle";
    for (const [k, nome, y, h] of this.faixas) {
      g.fillStyle = k === "regua" ? "#777" : COR.texto;
      g.fillText(nome, 12, y + h / 2);
    }
  }

  _regua(g) {
    const { y, h } = this.faixa.regua;
    g.fillStyle = COR.regua;
    g.fillRect(CALHA, y, this.larg, h);
    const passo = PASSOS_REGUA.find((p) => p * this.pps >= 90) || 7200;
    const sub = passo / 5;
    g.fillStyle = COR.tracinho;
    for (let t = Math.floor(this.ini / sub) * sub; t <= this.fimVisivel(); t += sub) g.fillRect(Math.round(this.x(t)), y + h - 5, 1, 5);
    g.font = "11px 'Cascadia Mono', Consolas, monospace";
    g.textBaseline = "middle";
    for (let t = Math.floor(this.ini / passo) * passo; t <= this.fimVisivel(); t += passo) {
      const x = Math.round(this.x(t));
      g.fillStyle = "#6a6a6a";
      g.fillRect(x, y + 4, 1, h - 4);
      g.fillStyle = COR.texto;
      g.fillText(tempoTxt(t, true), x + 5, y + h / 2);
    }
  }

  _miniaturas(g) {
    const { y, h } = this.faixa.mini;
    const info = this.mini;
    g.fillStyle = "#111";
    g.fillRect(CALHA, y, this.larg, h);
    if (!info) return;
    const largMini = Math.round((h * 16) / 9);
    const vao = largMini / this.pps; // segundos que cada miniatura cobre na tela
    const porFolha = info.colunas * info.linhas;
    for (let k = Math.floor(this.ini / vao); k * vao <= this.fimVisivel(); k++) {
      const t = Math.min(this.duracao - 0.01, (k + 0.5) * vao);
      let n = Math.floor(t / info.a_cada);
      let f = Math.floor(n / porFolha);
      if (f >= info.folhas.length) { f = info.folhas.length - 1; n = porFolha * info.folhas.length - 1; }
      const img = this._folha(info.folhas[f]);
      const x = Math.round(this.x(k * vao));
      if (!img) continue;
      const r = n % porFolha;
      g.drawImage(img, (r % info.colunas) * info.largura, Math.floor(r / info.colunas) * info.altura, info.largura, info.altura,
        x, y, largMini - 1, h);
    }
  }

  _cortadoEm(t) { // acao do resultado no instante t (busca binaria: rapido mesmo com milhares de cortes)
    const r = this.resultado;
    let a = 0, b = r.length - 1;
    while (a <= b) {
      const m = (a + b) >> 1;
      if (r[m].fim <= t) a = m + 1; else if (r[m].inicio > t) b = m - 1; else return r[m].acao;
    }
    return null;
  }

  _onda(g) {
    const { y, h } = this.faixa.onda;
    const meio = y + h / 2;
    const passo = 2; // uma barrinha a cada 2 pixels
    for (let x = CALHA; x < this.larg; x += passo) {
      const t0 = this.t(x), t1 = this.t(x + passo);
      if (t0 > this.duracao) break;
      const v = this._pico(t0, t1);
      const alt = Math.max(1, v * (h - 4));
      g.fillStyle = this._cortadoEm((t0 + t1) / 2) === "cortar" ? COR.ondaCortada : COR.onda;
      g.fillRect(x, meio - alt / 2, passo - 0.6, alt);
    }
  }

  _sugestoes(g) {
    const { y, h } = this.faixa.sugestoes;
    g.fillStyle = "#151515";
    g.fillRect(CALHA, y, this.larg, h);
    const ini = this.ini, fim = this.fimVisivel();
    this.trechos.forEach((tr, k) => {
      if (tr.fim < ini || tr.inicio > fim) return;
      const x0 = this.x(tr.inicio), x1 = Math.max(x0 + 2, this.x(tr.fim));
      let cor = tr.acao === "acelerar" ? COR.acelera : COR.sugestao[tr.motivo] || "#888";
      g.globalAlpha = tr.acao === "manter" ? 0.25 : tr.origem === "auto" && !tr.revisado ? 0.85 : 1;
      g.fillStyle = cor;
      this._retangulo(g, x0, y + 2, x1 - x0, h - 4, 4);
      g.fill();
      g.globalAlpha = 1;
      if (tr.origem === "manual") {
        g.strokeStyle = "rgba(255,255,255,0.55)";
        g.lineWidth = 1;
        g.stroke();
      }
      if (x1 - x0 > 70) {
        g.fillStyle = tr.acao === "manter" ? COR.texto : "#111";
        g.font = "600 11px 'Segoe UI', system-ui, sans-serif";
        g.textBaseline = "middle";
        const rotulo = tr.acao === "acelerar" ? `Acelerar ${tr.velocidade || 2}x` : NOMES_MOTIVO[tr.motivo] || tr.motivo;
        g.fillText(rotulo, Math.max(x0, CALHA) + 7, y + h / 2 + 0.5);
      }
      if (k === this.selecionado) {
        g.strokeStyle = COR.selecao;
        g.lineWidth = 2;
        this._retangulo(g, x0 - 1, y + 1, x1 - x0 + 2, h - 2, 5);
        g.stroke();
      }
    });
    // borda pegavel em destaque quando o mouse passa por ela
    if (this.mouse && this._faixaEm(this.mouse.y) === "sugestoes" && !this.arrasto) {
      const b = this._bordaEm(this.mouse.x);
      if (b) {
        g.fillStyle = "#fff";
        g.fillRect(this.x(this.trechos[b.k][b.lado]) - 1.5, y, 3, h);
      }
    }
  }

  _resultado(g) {
    const { y, h } = this.faixa.resultado;
    const x0 = Math.max(CALHA, this.x(0)), x1 = Math.min(this.larg, this.x(this.duracao));
    g.fillStyle = COR.mantido;
    g.fillRect(x0, y, x1 - x0, h);
    const ini = this.ini, fim = this.fimVisivel();
    for (const r of this.resultado) {
      if (r.fim < ini || r.inicio > fim) continue;
      const a = this.x(r.inicio), b = Math.max(a + 1, this.x(r.fim));
      if (r.acao === "acelerar") {
        g.fillStyle = COR.acelera;
        g.fillRect(a, y, b - a, h);
        if (b - a > 34) {
          g.fillStyle = "#e8f1fa";
          g.font = "600 10px 'Segoe UI', system-ui, sans-serif";
          g.textBaseline = "middle";
          g.fillText(`${r.velocidade}x`, a + 6, y + h / 2 + 0.5);
        }
      } else {
        g.fillStyle = COR.corte;
        g.fillRect(a, y, b - a, h);
        g.save();
        g.beginPath();
        g.rect(a, y, b - a, h);
        g.clip();
        g.strokeStyle = COR.corteLinha;
        g.lineWidth = 1;
        g.beginPath();
        for (let xx = a - h; xx < b; xx += 7) { g.moveTo(xx, y + h); g.lineTo(xx + h, y); }
        g.stroke();
        g.restore();
      }
    }
    g.fillStyle = COR.intro;
    for (const p of this.protegidos) g.fillRect(this.x(p.inicio), y - 2, Math.max(2, (p.fim - p.inicio) * this.pps), 2);
  }

  _marcadores(g) {
    const { y, h } = this.faixa.marcadores;
    g.font = "11px 'Segoe UI', system-ui, sans-serif";
    g.textBaseline = "middle";
    for (const m of this.marcadores) {
      const x = this.x(m.tempo);
      if (x < CALHA - 200 || x > this.larg + 10) continue;
      const cy = y + h / 2;
      g.fillStyle = m.tipo === "short" ? "#e0b050" : COR.marcador;
      g.beginPath();
      g.moveTo(x, cy - 6); g.lineTo(x + 6, cy); g.lineTo(x, cy + 6); g.lineTo(x - 6, cy);
      g.closePath();
      g.fill();
      g.fillStyle = COR.textoForte;
      if (m.texto) g.fillText(m.texto, x + 10, cy + 0.5);
    }
  }

  _episodios(g) {
    const { y, h } = this.faixa.episodios;
    g.font = "600 11px 'Segoe UI', system-ui, sans-serif";
    g.textBaseline = "middle";
    this.episodios.forEach((e, k) => {
      const x0 = this.x(e.inicio), x1 = this.x(e.fim);
      if (x1 < CALHA || x0 > this.larg) return;
      g.fillStyle = e.aprovado ? COR.mantido : COR.tracinho;
      this._retangulo(g, x0 + 1, y + 1, Math.max(3, x1 - x0 - 2), h - 2, 4);
      g.fill();
      if (k === this.episodio) { g.strokeStyle = COR.selecao; g.lineWidth = 1.5; g.stroke(); }
      if (x1 - x0 > 46) {
        g.save();
        g.beginPath(); g.rect(x0, y, x1 - x0 - 4, h); g.clip();
        g.fillStyle = COR.textoForte;
        g.fillText(`Ep ${k + 1}${e.titulo ? ` · ${e.titulo}` : ""}`, Math.max(x0, CALHA) + 8, y + h / 2 + 0.5);
        g.restore();
      }
    });
    if (!this.episodios.length) { g.fillStyle = COR.texto; g.fillText("A live inteira é um episódio", CALHA + 8, y + h / 2); }
    g.fillStyle = "#e0b050"; // lugares bons para dividir
    for (const l of this.lugares) g.fillRect(this.x(l.tempo) - 1.5, y - 1, 3, h + 2);
  }

  _falas(g) {
    const { y, h } = this.faixa.falas;
    g.font = "12px 'Segoe UI', system-ui, sans-serif";
    g.textBaseline = "middle";
    for (const f of this.falas) {
      const x0 = this.x(f.inicio), x1 = this.x(f.fim);
      if (x1 < CALHA || x0 > this.larg) continue;
      g.fillStyle = COR.borda;
      this._retangulo(g, x0, y + 1, Math.max(3, x1 - x0), h - 2, 4);
      g.fill();
      g.save();
      g.beginPath(); g.rect(x0, y, x1 - x0, h); g.clip();
      g.fillStyle = this._cortadoEm((f.inicio + f.fim) / 2) === "cortar" ? COR.tracinho : COR.textoForte;
      g.fillText(f.texto, Math.max(x0, CALHA) + 6, y + h / 2 + 0.5);
      g.restore();
    }
  }

  _limites(g) { // Short: o que fica fora do corte escurece; as pontas laranja se arrastam
    if (!this.limites) return;
    const topo = this.faixa.regua.h, [a, b] = this.limites.map((t) => this.x(t));
    g.fillStyle = "rgba(0, 0, 0, 0.62)";
    g.fillRect(CALHA, topo, Math.max(0, a - CALHA), this.alt);
    g.fillRect(b, topo, Math.max(0, this.larg - b), this.alt);
    g.fillStyle = COR.sugestao.manual;
    for (const [x, lado] of [[a, 1], [b, -1]]) {
      g.fillRect(x - 1.5, topo, 3, this.alt - topo);
      this._retangulo(g, lado > 0 ? x - 8 : x, topo, 8, 30, 3);
      g.fill();
    }
  }

  _divisoes(g) { // os cortes de tesoura (D) e o pedaco escolhido entre eles
    const topo = this.faixa.regua.h + 2, base = this.faixa.resultado.y + this.faixa.resultado.h;
    if (this.pedaco) {
      const x0 = Math.max(CALHA + 1, this.x(this.pedaco.inicio)), x1 = Math.min(this.larg - 1, this.x(this.pedaco.fim));
      if (x1 > x0) {
        g.fillStyle = "rgba(255, 255, 255, 0.10)";
        g.fillRect(x0, topo, x1 - x0, base - topo);
        g.strokeStyle = COR.selecao;
        g.lineWidth = 2;
        g.strokeRect(x0, topo, x1 - x0, base - topo);
      }
    }
    g.fillStyle = COR.cabeca;
    for (const t of this.divisoes) {
      const x = this.x(t);
      if (x < CALHA || x > this.larg) continue;
      g.fillRect(x - 1, topo, 2, base - topo);
    }
  }

  _marcas(g) { // o pedaco entre o I e o O
    const { a, b } = this.marcas, topo = this.faixa.regua.h;
    if (a != null && b != null) { g.fillStyle = "rgba(255, 159, 28, 0.16)"; g.fillRect(this.x(Math.min(a, b)), topo, Math.abs(b - a) * this.pps, this.alt); }
    g.font = "700 11px 'Segoe UI', system-ui, sans-serif";
    g.textBaseline = "middle";
    for (const [t, letra] of [[a, "I"], [b, "O"]]) {
      if (t == null) continue;
      g.fillStyle = COR.sugestao.manual;
      g.fillRect(this.x(t) - 1, topo, 2, this.alt);
      g.fillRect(this.x(t) - 7, topo, 14, 15);
      g.fillStyle = COR.fundo;
      g.fillText(letra, this.x(t) - 3, topo + 8);
    }
  }

  _cabeca(g) {
    // linha do mouse (com o tempo) e a cabeca de leitura (onde o video esta)
    if (this.mouse && this.mouse.x >= CALHA && !this.arrasto) {
      const x = Math.round(this.mouse.x) + 0.5;
      g.strokeStyle = COR.passando;
      g.lineWidth = 1;
      g.beginPath(); g.moveTo(x, this.faixa.regua.h); g.lineTo(x, this.alt); g.stroke();
    }
    const x = Math.round(this.x(this.tempo)) + 0.5;
    if (x >= CALHA - 8 && x <= this.larg + 8) {
      g.strokeStyle = COR.cabeca;
      g.lineWidth = 1.5;
      g.beginPath(); g.moveTo(x, 6); g.lineTo(x, this.alt); g.stroke();
      g.fillStyle = COR.cabeca;
      g.beginPath();
      g.moveTo(x - 6, 0); g.lineTo(x + 6, 0); g.lineTo(x + 6, 7); g.lineTo(x, 13); g.lineTo(x - 6, 7);
      g.closePath();
      g.fill();
    }
    if (this.mouse && this.mouse.x >= CALHA) {
      const tm = this.t(this.mouse.x);
      const txt = tempoTxt(tm);
      g.font = "600 11px 'Cascadia Mono', Consolas, monospace";
      const w = g.measureText(txt).width + 12;
      const bx = Math.min(this.larg - w - 2, Math.max(CALHA + 2, this.mouse.x - w / 2));
      g.fillStyle = "#e4e4e4";
      this._retangulo(g, bx, 2, w, 18, 5);
      g.fill();
      g.fillStyle = "#161616";
      g.textBaseline = "middle";
      g.fillText(txt, bx + 6, 11.5);
    }
  }

  _retangulo(g, x, y, w, h, r) {
    r = Math.min(r, w / 2, h / 2);
    g.beginPath();
    g.moveTo(x + r, y);
    g.arcTo(x + w, y, x + w, y + h, r);
    g.arcTo(x + w, y + h, x, y + h, r);
    g.arcTo(x, y + h, x, y, r);
    g.arcTo(x, y, x + w, y, r);
    g.closePath();
  }
}

window.LinhaDoTempo = LinhaDoTempo;
window.FAIXAS_SHORT = FAIXAS_SHORT;
window.tempoTxt = tempoTxt;
window.NOMES_MOTIVO = NOMES_MOTIVO;
window.COR_TL = COR;
