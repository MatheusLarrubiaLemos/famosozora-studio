// A TELA CANAL (1.24.0): o que fazer hoje, os videos do canal comparados com os parecidos e, de cada video, a RETENCAO em
// cima dos cortes: onde o publico saiu, onde voltou e o que estava passando ali, com o video tocando ao lado. Tambem a
// janela de ligar o Studio ao canal. O motor e interface_web/canal.py (as contas, app/canal/). Entra depois do janelas.js.
"use strict";

const FORMATOS_CANAL = { short: "Short", longo: "Vídeo longo", live: "Live" };
const numero = (n) => (n == null ? "–" : Math.round(n).toLocaleString("pt-BR"));
const decimal = (n, casas = 1) => Number(n).toLocaleString("pt-BR", { maximumFractionDigits: casas });
const minutos = (s) => tempoTxt(Math.max(0, s), true).replace(/^00:/, "");

class TelaCanal {
  constructor(app) {
    this.app = app;
    this.el = $("tela-canal");
    this.dados = null;
    this.filtro = { formato: "", lado: "" };
    this.mostrar = 40;
    this.el.innerHTML = `${topoDaTela("Canal", " ", `
      <button class="botao escondida" data-b="conta">${icone("pessoa")} <span>Conta</span></button>
      <button class="botao principal escondida" data-b="atualizar">${icone("de_novo")} <span>Atualizar números</span></button>`)}
      <section class="bloco"><div class="bloco-topo"><h2>Hoje</h2>
      <button class="botao" data-b="jogos">${icone("comparar")} <span>Que jogo gravar</span></button>
      <button class="botao" data-b="live">${icone("ideia")} <span>Preparar a live</span></button></div><div data-hoje></div></section>
      <div data-corpo></div>`;
    this.el.onclick = (e) => this._clicou(e);
    this.el.onkeydown = (e) => { if (e.key === "Enter" && e.target.matches("[data-video]")) this.app.janelas.videoDoCanal(e.target.dataset.video); };
  }

  async carregar() {
    const r = await api("canal", {}, { calado: true });
    if (!r) return;
    const igual = JSON.stringify(r) === this._lido; // a tela e relida a cada 5 s: sem mudanca, nao mexe no que esta na tela
    this._lido = JSON.stringify(r);
    this.dados = r;
    if (!igual) this.desenhar();
  }

  desenhar() {
    const { situacao: s, canal, atualizado, rodando, hoje } = this.dados;
    const partes = [canal.nome, canal.inscritos != null ? `${numero(canal.inscritos)} inscritos` : "", atualizado ? `números de ${atualizado}` : ""];
    this.el.querySelector("[data-sub]").textContent = s.ligado ? partes.filter(Boolean).join(" · ") : "o que publicar hoje e, com o canal ligado, o que segura o público";
    const conta = this.el.querySelector('[data-b="conta"]'), atualizar = this.el.querySelector('[data-b="atualizar"]');
    conta.classList.toggle("escondida", !s.ligado && !s.problema);
    atualizar.classList.toggle("escondida", !s.ligado);
    atualizar.disabled = rodando;
    atualizar.querySelector("span").textContent = rodando ? "Buscando os números..." : "Atualizar números";
    this.el.querySelector("[data-hoje]").innerHTML = hoje.length ? hoje.map((i, k) => `<div class="canal-item canal-${esc(i.nivel)}">
      <span class="canal-marca" aria-hidden="true"></span><div><strong>${esc(i.titulo)}</strong>${i.detalhe ? `<small>${esc(i.detalhe)}</small>` : ""}</div>
      ${i.botao ? `<button class="botao" data-hoje-ir="${k}">${esc(i.botao)}</button>` : ""}</div>`).join("") : '<div class="nada">Tudo em dia.</div>';
    this.el.querySelector("[data-corpo]").innerHTML = s.ligado && this.dados.videos.length ? this._videos() : this._convite(s);
  }

  _convite(s) {
    if (s.ligado) return `<section class="bloco canal-convite"><h2>Canal ligado</h2><p class="sub">Falta buscar os números. A primeira vez lê todos os vídeos e pode demorar alguns minutos.</p>
      <div class="linha"><button class="botao principal" data-b="atualizar">Buscar os números</button></div></section>`;
    return `<section class="bloco canal-convite"><h2>${s.problema ? "Entre de novo no Google" : "Ligue o Studio ao seu canal"}</h2>
      <p>${s.problema ? esc(s.problema) : "Com o canal ligado, o Studio mostra em cada vídeo onde o público saiu e o que estava passando ali: “aqui caiu, era a conversa sobre a internet”."}</p>
      <p class="sub">É só leitura: nada muda no canal. A senha é digitada na página do Google e a autorização fica guardada só neste PC.</p>
      <div class="linha"><button class="botao principal" data-b="ligar">${s.problema ? "Entrar" : "Ligar o canal"}</button><button class="botao fantasma" data-b="guia">Ver o guia</button></div></section>`;
  }

  _escolhidos() {
    const { formato, lado } = this.filtro;
    const lista = this.dados.videos.filter((v) => (!formato || v.formato === formato) && (!lado || v.lado === lado));
    return lado ? lista.sort((a, b) => (lado === "acima" ? b.vezes - a.vezes : a.vezes - b.vezes)) : lista;
  }

  _videos() {
    const { contas } = this.dados, f = this.filtro, lista = this._escolhidos();
    const aba = (campo, valor, texto) => `<button class="aba ${f[campo] === valor ? "ativa" : ""}" data-filtro="${campo}" data-valor="${valor}" aria-pressed="${f[campo] === valor}">${texto}</button>`;
    const pergunta = contas == null ? `<section class="bloco canal-pergunta"><span class="canal-cresce">Quer que o Studio compare os vídeos e aponte as quedas? Isso depende de uma escolha sua.</span><button class="botao" data-b="contas">Escolher</button></section>` : "";
    return `${pergunta}<section class="bloco"><div class="linha"><div class="abas">${aba("formato", "", "Todos")}${aba("formato", "short", "Shorts")}${aba("formato", "longo", "Longos")}${aba("formato", "live", "Lives")}</div>
        ${contas ? `<div class="abas">${aba("lado", "", "Do mais novo")}${aba("lado", "acima", "Bem acima")}${aba("lado", "abaixo", "Bem abaixo")}</div>
          <span class="canal-cresce"></span><button class="botao" data-b="aprendido">${icone("ideia")} O que o Studio aprendeu</button>` : ""}</div>
      ${contas ? '<p class="sub canal-nota">Cada vídeo é comparado com a mediana dos vídeos do mesmo formato e da mesma idade. Essa comparação é conta do Studio, não do YouTube.</p>' : ""}
      <div class="canal-lista">${lista.slice(0, this.mostrar).map((v) => this._linha(v)).join("") || '<div class="nada">Nenhum vídeo aqui.</div>'}</div>
      ${lista.length > this.mostrar ? `<div class="linha"><button class="botao" data-b="mais">Mostrar mais (${lista.length - this.mostrar})</button></div>` : ""}</section>`;
  }

  _linha(v) {
    const sub = [FORMATOS_CANAL[v.formato], v.ha, v.projeto].filter(Boolean).map(esc).join(" · ");
    const vezes = v.lado ? `<span class="canal-vezes canal-${v.lado}" title="A mediana de ${v.de} parecidos é ${numero(v.mediana)}">${v.lado === "acima" ? icone("subir") : v.lado === "abaixo" ? icone("descer") : ""}${decimal(v.vezes)}x a mediana</span>` : "";
    const dados = v.janela ? `<span class="canal-num"><b>${numero(v.views_janela)}</b><small>views em ${v.janela} dias</small></span>
      <span class="canal-num"><b>${v.media_pct != null ? `${numero(v.media_pct)}%` : "–"}</b><small>assistido, em média</small></span>`
      : `<span class="canal-num"><b>${v.privado ? "–" : numero(v.views)}</b><small>${v.privado ? "ainda não saiu" : "views até agora"}</small></span><span class="canal-num"></span>`;
    return `<div class="canal-video" role="button" tabindex="0" data-video="${esc(v.codigo)}">
      <span class="canal-capa ${v.formato === "short" ? "em-pe" : ""}">${v.capa ? `<img src="${esc(v.capa)}" loading="lazy" alt="" onerror="this.remove()">` : ""}</span>
      <div class="canal-nome"><strong>${esc(v.titulo)}</strong><small>${sub}</small></div>${dados}<span class="canal-lado">${vezes}</span></div>`;
  }

  _clicou(e) {
    const app = this.app, ir = e.target.closest("[data-hoje-ir]"), filtro = e.target.closest("[data-filtro]");
    if (ir) {
      const alvo = this.dados.hoje[Number(ir.dataset.hojeIr)].ir;
      if (alvo.tela) return app.mostrarTela(alvo.tela);
      return this._fazer(alvo.acao);
    }
    if (filtro) { this.filtro[filtro.dataset.filtro] = filtro.dataset.valor; this.mostrar = 40; return this.desenhar(); }
    const b = e.target.closest("[data-b]");
    if (b) {
      if (b.dataset.b === "mais") { this.mostrar += 80; return this.desenhar(); }
      return this._fazer({ atualizar: "canal_atualizar", ligar: "canal_ligar", conta: "canal_ligar", live: "live", jogos: "jogos", guia: "guia", contas: "contas", aprendido: "aprendido" }[b.dataset.b]);
    }
    const v = e.target.closest("[data-video]");
    if (v) app.janelas.videoDoCanal(v.dataset.video);
  }

  async _fazer(acao) {
    const janelas = this.app.janelas;
    if (acao === "publicar_todos") return janelas.publicarDe(api("publicar_todos"));
    if (acao === "relacionados") return janelas.relacionados(this.app.telas.publicacao);
    if (acao === "canal_ligar") return janelas.ligarCanal();
    if (acao === "jogos") return janelas.queJogoGravar();
    if (acao === "live") return janelas.pacoteDaLive();
    if (acao === "acabamento") return janelas.acabamentos(() => this.carregar());
    if (acao === "correcoes") return janelas.correcoesDoCanal(() => this.carregar());
    if (acao === "contas") return janelas.contasDoCanal();
    if (acao === "aprendido") return janelas.aprendidoDoCanal();
    if (acao === "guia") return api("config_guia", { qual: "canal" });
    const r = await api("canal_atualizar");
    if (r) this.carregar();
  }
}

// ==================================================================== O GRAFICO DE RETENCAO
/** A curva (quanto do publico ainda assiste) com os cortes do video embaixo e as quedas e picos marcados. */
class GraficoRetencao {
  constructor(el, d, { irPara, mirar }) {
    Object.assign(this, { el, d, irPara, mirar, tempo: null });
    el.innerHTML = '<div class="ret-dica escondida" role="status"></div>';
    this.dica = el.firstElementChild;
    this.observa = new ResizeObserver(() => this.desenhar());
    this.observa.observe(el);
    el.onpointermove = (e) => this._mira(e.clientX - el.getBoundingClientRect().left);
    el.onpointerleave = () => this._mira(null);
    el.onclick = (e) => { const t = this._segundo(e.clientX - el.getBoundingClientRect().left); if (t != null) irPara(t); };
    el.tabIndex = 0;
    el.onkeydown = (e) => {
      const passo = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (passo) { e.preventDefault(); this._mira(this._x(Math.min(d.duracao, Math.max(0, (this.mirado ?? 0) + passo * d.duracao / 100)))); }
      if (e.key === "Enter" && this.mirado != null) irPara(this.mirado);
    };
    el.onblur = () => this._mira(null);
  }

  fechar() { this.observa.disconnect(); }
  _x(t) { return this.m.e + (t / this.d.duracao) * this.larg; }
  _y(v) { return this.m.t + (1 - v / this.topo) * this.alt; }
  _segundo(x) { return x == null || x < this.m.e - 4 || x > this.m.e + this.larg + 4 ? null : Math.min(this.d.duracao, Math.max(0, (x - this.m.e) / this.larg * this.d.duracao)); }

  desenhar() {
    const { d } = this, W = this.el.clientWidth;
    if (W < 100) return;
    this.m = { e: 46, d: 10, t: d.achados.length ? 26 : 8 };
    this.larg = W - this.m.e - this.m.d;
    this.alt = 190;
    const maior = Math.max(1, ...d.pontos.map((p) => p[1]));
    this.topo = Math.ceil(maior * 2 - 0.02) / 2;
    const base = this.m.t + this.alt, tira = base + 8, H = tira + (d.partes.length ? 48 : 18), fundo = d.partes.length ? tira + 22 : base;
    const linhas = [];
    for (let v = 0; v <= this.topo + 0.001; v += this.topo > 1.5 ? 0.5 : 0.25) linhas.push(v);
    const passo = [5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600].find((p) => d.duracao / p <= Math.max(4, this.larg / 90)) || 7200;
    const horas = [];
    for (let t = 0; t < d.duracao - passo * 0.3; t += passo) horas.push(t);
    const xy = d.pontos.map(([r, y]) => `${this._x(r * d.duracao).toFixed(1)},${this._y(y).toFixed(1)}`);
    const tracos = `M${xy.join("L")}`, x0 = this._x(d.pontos[0][0] * d.duracao).toFixed(1), x1 = this._x(d.duracao).toFixed(1);
    const faixas = d.achados.map((a, i) => { const x = this._x(a.de); return `<rect class="ret-faixa ${a.tipo}" data-a="${i}" x="${x.toFixed(1)}" y="${this.m.t}" width="${Math.max(3, this._x(a.ate) - x).toFixed(1)}" height="${this.alt}"/>`; }).join("");
    const marcas = d.achados.map((a, i) => { const x = this._x((a.de + a.ate) / 2); return `<g class="ret-marca ${a.tipo}" data-a="${i}" transform="translate(${x.toFixed(1)},${this.m.t - 11})"><circle r="9"/><text dy="4">${i + 1}</text></g>`; }).join("");
    const pedacos = d.partes.map((p, i) => {
      const x = this._x(p.de) + 1, l = Math.max(1, this._x(p.ate) - this._x(p.de) - 2), cabe = p.nome && p.nome.length * 6.7 + 14 < l;
      return `<g class="ret-parte" data-p="${i}"><rect x="${x.toFixed(1)}" y="${tira}" width="${l.toFixed(1)}" height="22" rx="${Math.min(4, l / 2)}"/>${cabe ? `<text x="${(x + 7).toFixed(1)}" y="${tira + 15}">${esc(p.nome)}</text>` : ""}</g>`;
    }).join("");
    this.el.querySelector("svg")?.remove();
    this.el.insertAdjacentHTML("afterbegin", `<svg class="ret" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="Quanto do público ainda assistia em cada ponto do vídeo">
      ${linhas.map((v) => `<line class="ret-grade" x1="${this.m.e}" x2="${W - this.m.d}" y1="${this._y(v)}" y2="${this._y(v)}"/><text class="ret-eixo fim" x="${this.m.e - 8}" y="${this._y(v) + 4}">${Math.round(v * 100)}%</text>`).join("")}
      ${faixas}<path class="ret-area" d="${tracos}L${x1},${base}L${x0},${base}Z"/><path class="ret-linha" d="${tracos}"/>${marcas}${pedacos}
      ${horas.map((t) => `<text class="ret-eixo ${t ? "meio" : ""}" x="${this._x(t).toFixed(1)}" y="${H - 4}">${minutos(t)}</text>`).join("")}
      <line class="ret-agora escondida" y1="${this.m.t}" y2="${fundo}"/><line class="ret-mira escondida" y1="${this.m.t}" y2="${fundo}"/><circle class="ret-ponto escondida" r="4.5"/></svg>`);
    this.destacar(this.destacado);
    this.agora(this.tempo);
  }

  /** A linha laranja: onde o video esta tocando. */
  agora(t) {
    this.tempo = t;
    const l = this.el.querySelector(".ret-agora");
    if (!l) return;
    l.classList.toggle("escondida", t == null);
    if (t != null) for (const k of ["x1", "x2"]) l.setAttribute(k, this._x(Math.min(t, this.d.duracao)));
  }

  /** Acende um acontecimento (o mesmo numero na lista e no grafico). */
  destacar(i) {
    this.destacado = i;
    this.el.querySelectorAll("[data-a]").forEach((x) => x.classList.toggle("aceso", Number(x.dataset.a) === i));
  }

  _mira(x) {
    const t = this._segundo(x), { d } = this, mira = this.el.querySelector(".ret-mira"), ponto = this.el.querySelector(".ret-ponto");
    this.mirado = t;
    for (const x2 of [mira, ponto, this.dica]) x2?.classList.toggle("escondida", t == null);
    const parte = t == null ? -1 : d.partes.findIndex((p) => t >= p.de && t < p.ate);
    this.el.querySelectorAll("[data-p]").forEach((g) => g.classList.toggle("aceso", Number(g.dataset.p) === parte));
    const achado = t == null ? -1 : d.achados.findIndex((a) => t >= a.de && t <= a.ate);
    this.mirar(achado);
    if (t == null || !mira) return;
    const k = Math.min(d.pontos.length - 1, Math.max(0, Math.round(t / d.duracao * d.pontos.length) - 1)), [r, y, rel] = d.pontos[k];
    const px = this._x(t), pt = this._x(r * d.duracao);
    mira.setAttribute("x1", px); mira.setAttribute("x2", px);
    ponto.setAttribute("cx", pt); ponto.setAttribute("cy", this._y(y));
    const p = d.partes[parte], papel = p && p.papel ? d.nomes[p.papel] || p.papel : "";
    this.dica.innerHTML = "<strong></strong><span></span><small></small><small></small>";
    const [a, b, c, e] = this.dica.children;
    a.textContent = `${numero(y * 100)}%`;
    b.textContent = `ainda assistiam aos ${minutos(t)}`;
    c.textContent = p && p.nome ? `${p.nome}${papel ? ` (${papel})` : ""}` : "";
    e.textContent = rel == null ? "" : `Segura mais que ${numero(rel * 100)}% dos vídeos deste tamanho no YouTube`;
    const lado = px > this.el.clientWidth - 270;
    this.dica.style.left = `${lado ? px - 14 : px + 14}px`;
    this.dica.style.transform = lado ? "translateX(-100%)" : "";
  }
}

// ==================================================================== AS JANELAS
Object.assign(Janelas.prototype, {
  /** Um video do canal: os numeros, a retencao em cima dos cortes e de onde o publico veio. */
  async videoDoCanal(codigo) {
    const d = await api("canal_video", { codigo });
    if (!d) return;
    const curto = d.formato === "short", ultima = d.janelas[d.janelas.length - 1], c = d.comparado || {};
    let grafico = null;
    const el = this.abrir({ titulo: d.titulo, sub: [FORMATOS_CANAL[d.formato], d.data, d.ha, d.projeto].filter(Boolean).join(" · "), tamanho: "g",
      aoFechar: () => grafico && grafico.fechar() });
    const cartao = (valor, nome, extra = "") => `<div class="canal-cartao"><small>${nome}</small><b>${valor}</b><span>${extra}</span></div>`;
    const vezes = c.lado ? `${decimal(c.vezes)}x a mediana (${numero(c.mediana)})` : "";
    const cartoes = !ultima ? cartao(numero(d.views), "Views até agora", "Os números completos saem 3 dias depois de cada período fechar.") : [
      cartao(numero(ultima.views), `Views em ${ultima.dias} dias`, vezes),
      cartao(ultima.media_pct != null ? `${numero(ultima.media_pct)}%` : "–", "Assistido, em média", [ultima.media_s != null ? `${minutos(ultima.media_s)} de ${minutos(d.duracao)}` : "", c.lado && c.mediana_media_pct != null ? `mediana: ${numero(c.mediana_media_pct)}%` : ""].filter(Boolean).join(" · ")),
      d.aos.valor != null ? cartao(`${numero(d.aos.valor * 100)}%`, `Ainda assistiam aos ${d.aos.segundos} s`) : "",
      ultima.cliques ? cartao(`${decimal(ultima.cliques.ctr * 100)}%`, "Clicaram na thumb", `apareceu ${numero(ultima.cliques.apareceu)} vezes`) : "",
      ultima.inscritos != null ? cartao(`${ultima.inscritos > 0 ? "+" : ""}${numero(ultima.inscritos)}`, "Inscritos que ele trouxe") : ""].join("");
    const frase = (a) => {
      const nome = a.parte && a.parte.nome ? `<strong>${esc(a.parte.nome)}</strong>${a.parte.papel ? ` <span class="sub">(${esc(d.nomes[a.parte.papel] || a.parte.papel)})</span>` : ""}` : '<strong class="sub">Não sei o que passava aqui</strong>';
      const quanto = `${decimal(a.pontos)} de cada 100 pessoas (umas ${numero(a.pessoas)})`;
      const fez = { queda: `saíram ${quanto}`, pulo: `pularam ${quanto} e voltaram depois`, pico: `viram de novo, ou foram direto para cá, ${quanto}` }[a.tipo];
      return `${nome}<small>${minutos(a.de)} a ${minutos(a.ate)} · ${fez}</small>`;
    };
    const itens = (tipo, titulo) => { // os numeros vao pela ordem do video, os mesmos do grafico
      const lista = d.achados.map((a, i) => [a, i]).filter(([a]) => a.tipo === tipo);
      return lista.length ? `<h3>${titulo}</h3>${lista.map(([a, i]) => `<button class="ret-item ${a.tipo}" data-achado="${i}"><i>${i + 1}</i><span>${frase(a)}</span></button>`).join("")}` : "";
    };
    const semConta = d.contas == null ? `<div class="canal-pergunta"><span class="canal-cresce">O Studio pode apontar as quedas e dizer o que passava ali. Isso depende de uma escolha sua.</span><button class="botao" data-b="contas">Escolher</button></div>` : "";
    const lista = d.achados.length ? itens("queda", "Onde saíram") + itens("pulo", "O que pularam") + itens("pico", "O que mais viram") + '<p class="sub canal-nota">Conta do Studio, não do YouTube. É pista, não sentença: assista ao trecho antes de concluir.</p>'
      : d.contas && d.poucas ? '<p class="sub">Ainda são poucas views para dizer onde o público saiu: com pouca gente, uma queda pode ser só acaso.</p>'
        : d.contas && d.pontos.length ? '<p class="sub">Nenhuma queda ou volta fora do normal: a curva desce no ritmo de sempre.</p>' : semConta;
    const assistiu = !curto ? "" : `<label class="canal-anotar"><span>Assistiram em vez de deslizar</span><input class="campo" inputmode="decimal" data-assistiu value="${d.assistiu ?? ""}" placeholder="72"><span>%</span>
      <small data-regua></small></label>`;
    const origem = d.origem.length ? `<h3>De onde vieram</h3><table class="canal-origem">${d.origem.slice(0, 8).map((o) => `<tr><td>${esc(o.nome)}</td><td><div class="canal-barra"><i style="width:${Math.max(1, 100 * o.views / d.origem[0].views)}%"></i></div></td><td>${o.pct != null ? `${decimal(o.pct)}%` : numero(o.views)}</td></tr>`).join("")}</table>` : "";
    const periodos = d.janelas.length > 1 ? `<h3>Em cada período</h3><table class="canal-tabela"><tr><th></th><th>Views</th><th>Assistido</th><th>Inscritos</th></tr>${d.janelas.map((j) => `<tr><td>${j.dias} dias</td><td>${numero(j.views)}</td><td>${j.media_pct != null ? `${numero(j.media_pct)}%` : "–"}</td><td>${numero(j.inscritos)}</td></tr>`).join("")}</table>` : "";
    const video = d.arquivo ? `<div class="kit-video"><video src="${arq(d.arquivo)}" controls preload="metadata" playsinline></video></div><p class="sub">Clique no gráfico ou numa queda para assistir àquele ponto.</p>`
      : `<div class="canal-semvideo"><p class="sub">O arquivo deste vídeo não está neste PC. Clicando no gráfico, ele abre no YouTube naquele ponto.</p><button class="botao" data-b="youtube">${icone("link")} Abrir no YouTube</button></div>`;
    el.innerHTML = `<div class="ret-corpo"><div class="canal-cartoes">${cartoes}</div>
      ${d.pontos.length ? `<div><div class="ret-titulo"><h3>Quanto do público ainda assistia</h3><span class="sub">primeiros ${d.dias_da_curva} dias${d.partes.length ? " · embaixo, os cortes do vídeo" : ""}</span></div><div class="ret-caixa" data-grafico></div></div>`
    : `<div class="nada">${ultima ? "O YouTube não mandou a curva de retenção deste vídeo (acontece com vídeo de poucas views)." : "A curva de retenção aparece uns 10 dias depois de o vídeo sair."}</div>`}
      <div class="ret-duas"><div class="ret-achados">${lista}${origem}${periodos}
        ${d.pontos.length ? `<details class="ret-tabela"><summary>Ver a retenção em tabela</summary><table class="canal-tabela"><tr><th>De</th><th>Até</th><th>O que passava</th><th>Ainda assistiam</th></tr>${this._tabelaDaRetencao(d)}</table></details>` : ""}</div>
        <div class="ret-video ${curto ? "em-pe" : ""}">${video}${assistiu}</div></div></div>`;
    const tocador = el.querySelector("video"), itensEl = [...el.querySelectorAll("[data-achado]")];
    const irPara = (t) => {
      if (!tocador) return api("canal_abrir", { codigo, t });
      tocador.currentTime = t;
      tocador.play().catch(() => {});
    };
    const caixa = el.querySelector("[data-grafico]");
    if (caixa) grafico = new GraficoRetencao(caixa, d, { irPara, mirar: (i) => itensEl.forEach((b) => b.classList.toggle("aceso", Number(b.dataset.achado) === i)) });
    if (tocador && grafico) tocador.ontimeupdate = () => grafico.agora(tocador.currentTime);
    itensEl.forEach((b) => {
      const i = Number(b.dataset.achado);
      b.onpointerenter = b.onfocus = () => grafico && grafico.destacar(i);
      b.onpointerleave = b.onblur = () => grafico && grafico.destacar(null);
      b.onclick = () => irPara(Math.max(0, d.achados[i].de - 4)); // um pouco antes: da para ver por que sairam
    });
    el.querySelector(".ret-corpo").onclick = (e) => {
      const b = e.target.closest("[data-b]");
      if (b && b.dataset.b === "youtube") api("canal_abrir", { codigo });
      if (b && b.dataset.b === "contas") this.contasDoCanal(codigo);
    };
    const campo = el.querySelector("[data-assistiu]");
    if (campo) {
      const regua = (r) => { el.querySelector("[data-regua]").textContent = `Copie do YouTube Studio (Estatísticas do Short). ${r.do_canal ? `Bom: acima da mediana do canal, ${decimal(r.boa)}%.` : `Bom: ${r.boa}% ou mais. Abaixo de ${r.alerta}%, o começo não prendeu.`}`; };
      regua(d.regua);
      campo.onchange = async () => { const r = await api("canal_anotar", { codigo, assistiu: campo.value }); if (r) { regua(r.regua); this.app.avisar("Anotado.", "ok"); } };
    }
  },

  _tabelaDaRetencao(d) {
    const em = (t) => { const k = Math.min(d.pontos.length - 1, Math.max(0, Math.round(t / d.duracao * d.pontos.length) - 1)); return `${numero(d.pontos[k][1] * 100)}%`; };
    const partes = d.partes.length ? d.partes : Array.from({ length: 10 }, (_, k) => ({ de: k * d.duracao / 10, ate: (k + 1) * d.duracao / 10, nome: "" }));
    return partes.map((p) => `<tr><td>${minutos(p.de)}</td><td>${minutos(p.ate)}</td><td>${esc(p.nome || "–")}</td><td>${em(p.de)} → ${em(p.ate)}</td></tr>`).join("");
  },

  // ---------------------------------------------------------------- o que o Studio aprendeu
  /** A nota dos Shorts (com a sugestao, se houver), onde o publico sai e volta nos videos longos e o comeco de cada formato. */
  async aprendidoDoCanal() {
    const lido = await api("canal_aprendido");
    if (!lido) return;
    const el = this.abrir({ titulo: "O que o Studio aprendeu", sub: "Contas do Studio em cima dos números do seu canal", tamanho: "g",
      aoFechar: () => this.app.telas.canal && this.app.telas.canal.carregar() });
    const desenhar = (d) => { Object.assign(lido, d); d = lido; el.innerHTML = !d.shorts ? `<div class="ret-corpo">${this._tecnicas(d.tecnicas)}</div>` : `<div class="ret-corpo"><p class="sub canal-nota">É pista, não sentença: o que anda junto nem sempre é a causa. Por isso o Studio muda pouco, uma coisa de cada vez, e só com o seu sim.</p>
      ${this._tecnicas(d.tecnicas)}${this._notaAprendida(d)}${this._finalAprendido(d)}${this._trechosAprendidos(d)}${this._comecosAprendidos(d)}</div>`; };
    desenhar(lido);
    el.onclick = async (e) => {
      const tec = await this._mexerNaTecnica(e);
      if (tec) { lido.tecnicas = tec; desenhar(lido); return; }
      const f = e.target.closest("[data-final]");
      if (f) {
        const r = await api("canal_final", { valor: f.dataset.final });
        if (r) { this.app.avisar("Pronto. Vale para os próximos Shorts que você gerar.", "ok"); desenhar(r); }
        return;
      }
      const b = e.target.closest("[data-peso]"), v = e.target.closest("[data-video]");
      if (v) return this.videoDoCanal(v.dataset.video);
      if (!b) return;
      const r = await api("canal_peso", { fazer: b.dataset.peso, criterio: b.dataset.criterio, lado: b.dataset.lado });
      if (!r) return;
      this.app.avisar({ aceitar: "Pronto. Vale para os próximos cortes que você escolher.", recusar: "Certo, fica como está.", desfazer: "Voltei os pesos de antes." }[b.dataset.peso], "ok");
      desenhar(r);
    };
  },

  /** So as tecnicas (tela Automático): funciona sem o canal ligado. */
  async tecnicas() {
    const lido = await api("aprender_tecnicas");
    if (!lido) return;
    const el = this.abrir({ titulo: "O que o Studio aprendeu", sub: "Com os vídeos de referência, com o seu canal e com o que você muda", tamanho: "g" });
    const desenhar = (t) => { el.innerHTML = `<div class="ret-corpo">${this._tecnicas(t)}</div>`; };
    desenhar(lido);
    el.onclick = async (e) => { const t = await this._mexerNaTecnica(e); if (t) desenhar(t); };
  },

  async _mexerNaTecnica(e) {
    const b = e.target.closest("[data-tecnica], [data-usar]");
    if (!b) return null;
    if (b.dataset.tecnica) {
      const r = await api(b.dataset.fazer, { chave: b.dataset.tecnica });
      if (r) this.app.avisar(b.dataset.fazer === "aprender_desfazer" ? "Desfeito. Os próximos vídeos saem sem isso." : "Voltou para a lista.", "ok");
      return r;
    }
    return api(b.dataset.usar, { sim: b.getAttribute("aria-pressed") !== "true" });
  },

  /** Uma linha por tecnica: o que faz, de onde veio, desde quando, a situacao e Desfazer. */
  _tecnicas(t) {
    if (!t) return "";
    const nomes = { em_teste: "em teste", aprendida: "aprendida", candidata: t.ligado && !t.testando ? "em uso" : "esperando", suspensa: "parada por um mês", sem_resposta: "sem resposta", desfeita: "desfeita" };
    const dia = (x) => (x ? new Date(x).toLocaleDateString("pt-BR") : "");
    const linha = (x) => {
      const sit = x.por_que ? "sem uso" : x.formato === "longo" && x.situacao === "candidata" && t.ligado ? "em uso, de leve" : nomes[x.situacao];
      const conta = x.n ? ` · ${numero(x.n)} ${x.formato === "short" ? "Shorts" : "episódios"}` : "";
      const botao = x.pode && !x.por_que ? `<button class="botao" data-tecnica="${esc(x.chave)}" data-fazer="aprender_desfazer">Desfazer</button>` : x.situacao === "desfeita" && x.por === "dono" ? `<button class="botao" data-tecnica="${esc(x.chave)}" data-fazer="aprender_voltar">Usar de novo</button>` : "";
      return `<tr><td>${esc(x.faz)}${x.por_que ? `<small>${esc(x.por_que)}</small>` : ""}</td><td>${!x.videos ? "seu canal" : `${numero(x.videos)} ${x.videos === 1 ? "vídeo" : "vídeos"}${x.canais > 1 ? ` de ${numero(x.canais)} canais` : ""}`}</td><td>${dia(x.desde)}</td><td>${sit}${conta}</td><td>${botao}</td></tr>`;
    };
    const tabela = (f, nome) => { const l = t.linhas.filter((x) => x.formato === f); return l.length ? `<h4>${nome}</h4><table class="canal-tabela"><tr><th>O que faz</th><th>De onde veio</th><th>Desde</th><th>Situação</th><th></th></tr>${l.map(linha).join("")}</table>` : ""; };
    const dele = t.do_dono.length ? `<h4>O que você sempre muda</h4><table class="canal-tabela"><tr><th>O que faz</th><th>De onde veio</th><th>Desde</th><th></th></tr>${t.do_dono.map((x) => `<tr><td>${esc(x.faz)}</td><td>${numero(x.videos)} Shorts que você mudou</td><td>${dia(x.desde)}</td><td><button class="botao" data-tecnica="${esc(x.chave)}" data-fazer="aprender_desfazer">Desfazer</button></td></tr>`).join("")}</table>` : "";
    const series = t.series && t.series.length ? `<h4>Nas suas séries</h4><table class="canal-tabela"><tr><th>O que mudou</th><th>Por quê</th><th>Desde</th><th></th></tr>${t.series.map((x) => `<tr><td>${esc(x.faz)}</td><td>${esc(x.de_onde)}</td><td>${dia(x.desde)}</td><td><button class="botao" data-tecnica="${esc(x.chave)}" data-fazer="aprender_desfazer">Desfazer</button></td></tr>`).join("")}</table>` : "";
    const chave = (acao, sim, texto) => `<button class="botao ${sim ? "ligado" : ""}" data-usar="${acao}" aria-pressed="${sim}">${texto}: ${sim ? "ligado" : "desligado"}</button>`;
    const vazio = t.linhas.length || t.do_dono.length || series ? "" : '<p class="sub">Ainda não aprendi nada. Ponha 5 vídeos do mesmo tipo na pasta aprender.</p>';
    return `<section class="canal-aprendido"><h3>Jeito de editar</h3>
      <div class="linha">${chave("aprender_usar", t.ligado, "Usar na edição")}${chave("aprender_testar", t.testando, "Testar nos Shorts")}</div>
      <p class="sub">${t.testando ? "Cada Short sorteia até 3 técnicas, e os números do canal decidem." : "Vale só para os próximos vídeos. O que você mexe e o que escolheu nas configurações mandam mais."} O aprendizado pelo canal anda em meses: com 1 Short por dia, aprovar uma técnica leva uns 50 dias. Até lá, quem ensina são os vídeos da pasta aprender. Eles ensinam ritmo, zoom, texto e música, e não o que é farm ou espera: num vídeo pronto isso já saiu. Quem ensina isso é você, quando devolve um corte ou responde “Errado”.</p>
      ${vazio}${tabela("short", "Shorts")}${tabela("longo", "Vídeos longos")}${dele}${series}</section>`;
  },

  _notaAprendida(d) {
    const s = d.shorts, g = s.sugestao, nome = (c) => `“${esc(d.criterios[c] || c)}”`, u = s.ultimo;
    const quanto = (a, b, ea, eb) => [["ficou", "assistiram em vez de deslizar"], ["passou", "passaram dos primeiros segundos"], ["assistido", "do Short visto, em média"]]
      .filter(([k]) => a[k] != null && b[k] != null).map(([k, texto]) => `<tr><td>${texto}</td><td>${decimal(a[k])}%</td><td>${decimal(b[k])}%</td></tr>`).join("")
      .replace(/^(.+)$/s, `<table class="canal-tabela canal-lados"><tr><th></th><th>${ea}</th><th>${eb}</th></tr>$1</table>`);
    const sorte = (p) => `Embaralhando os resultados, uma diferença assim aparece em ${p < 0.01 ? "menos de 1" : numero(p * 100)} de cada 100 vezes.`;
    let cartao = "";
    if (g && g.tipo === "mudar") {
      cartao = `<div class="canal-sugestao"><strong>${nome(g.criterio)} ${g.lado > 0 ? "acerta mais do que pesa na nota" : "pesa na nota mais do que acerta"}</strong>
        <p>Nos seus últimos ${g.n} Shorts com número, divididos pela nota nesse critério:</p>${quanto(g.alta, g.baixa, "Nota alta", "Nota baixa")}
        <p>A sugestão é mudar o peso dele de ${decimal(g.de)} para <b>${decimal(g.para)}</b>; os outros se ajustam um pouco para somar 100. ${sorte(g.acaso)}</p>
        <div class="linha"><button class="botao principal" data-peso="aceitar" data-criterio="${esc(g.criterio)}" data-lado="${g.lado}">Aceitar</button><button class="botao" data-peso="recusar">Agora não</button></div></div>`;
    } else if (g) {
      cartao = `<div class="canal-sugestao"><strong>A última mudança parece não ter ajudado</strong><p>Nos ${g.n} Shorts escolhidos depois dela:</p>${quanto(s.depois.antes, s.depois.depois, "Antes", "Depois")}
        <p>A sugestão é voltar ao peso de antes. ${sorte(g.acaso)}</p>
        <div class="linha"><button class="botao principal" data-peso="aceitar" data-criterio="${esc(g.criterio)}" data-lado="${g.lado}">Voltar ao de antes</button><button class="botao" data-peso="recusar">Agora não</button></div></div>`;
    }
    const falta = s.faltam === 1 ? "falta 1 Short" : `faltam ${s.faltam} Shorts`, primeira = !s.feitos.length && s.com_numero < 30;
    const estado = g ? "" : `<p class="sub">${primeira ? `Tenho os números de ${s.com_numero} de 30 Shorts: ${falta} com 7 dias no ar para a primeira conferência.` : `Nada para mudar agora. Para a próxima conferência, ${falta} com 7 dias no ar.`}</p>`;
    const maior = Math.max(...Object.values(s.pesos)), mudou = u ? u.antes : {};
    const barras = Object.entries(s.pesos).map(([c, v]) => `<tr><td>${esc(d.criterios[c] || c)}</td><td><div class="canal-barra"><i style="width:${100 * v / maior}%"></i></div></td><td>${decimal(v)}${mudou[c] != null && Math.abs(mudou[c] - v) >= 0.05 ? `<small>antes ${decimal(mudou[c])}</small>` : ""}</td></tr>`).join("");
    const r = s.depois, ultima = !u ? "" : `<div class="canal-pergunta"><span class="canal-cresce">Em ${new Date(u.em).toLocaleDateString("pt-BR")} você aceitou mudar ${nome(u.criterio)} de ${decimal(u.antes[u.criterio])} para ${decimal(u.depois[u.criterio])}.
        ${!r ? "" : r.melhor ? "Os Shorts de depois seguraram mais o público." : r.melhor === false ? "Os Shorts de depois seguraram menos o público." : "Ainda não dá para dizer se ajudou: a diferença cabe no acaso."}</span><button class="botao" data-peso="desfazer">Desfazer</button></div>`;
    return `<section class="canal-aprendido"><h3>A nota dos Shorts</h3>${cartao}${estado}<h4>Quanto pesa cada critério</h4><table class="canal-origem canal-pesos">${barras}</table>${ultima}</section>`;
  },

  /** O final seco contra o INSCREVA-SE: o Studio alterna, os numeros dizem, o dono escolhe. */
  _finalAprendido(d) {
    const f = d.shorts.final, nome = { seco: "Final seco", inscreva: "Com INSCREVA-SE", alternar: "Alternar os dois" }, a = f.medidas.seco, b = f.medidas.inscreva;
    const linhas = !a ? "" : [["ficou", "assistiram em vez de deslizar", "%"], ["passou", "passaram dos primeiros segundos", "%"], ["assistido", "do Short visto, em média", "%"], ["inscritos_mil", "inscritos a cada mil views", ""]]
      .filter(([k]) => a[k] != null && b[k] != null).map(([k, t, u]) => `<tr><td>${t}</td><td>${decimal(a[k])}${u}</td><td>${decimal(b[k])}${u}</td></tr>`).join("");
    const falta = f.faltam === 1 ? "falta 1 Short" : `faltam ${f.faltam} Shorts`;
    const frase = f.melhor ? `Os Shorts ${f.melhor === "seco" ? "que acabam secos" : "com INSCREVA-SE"} seguraram mais o público.${f.decidir ? " Quer usar só esse jeito?" : ""}`
      : a ? `Ainda não dá para dizer qual é melhor: a diferença cabe no acaso. Para a próxima conferência, ${falta}.`
        : `Já no ar há 7 dias: ${f.n.seco} com final seco e ${f.n.inscreva} com INSCREVA-SE. ${f.faltam && f.n.seco + f.n.inscreva < 30 ? `Para comparar, ${falta}.` : "Falta ter pelo menos 10 de cada jeito."}`;
    return `<section class="canal-aprendido"><h3>O final dos Shorts</h3><div class="${f.decidir ? "canal-sugestao" : ""}"><p class="${f.decidir ? "" : "sub"}">${frase}</p>
      ${linhas ? `<table class="canal-tabela canal-lados"><tr><th></th><th>Seco</th><th>INSCREVA-SE</th></tr>${linhas}</table>` : ""}
      <div class="linha">${["alternar", "inscreva", "seco"].map((v) => `<button class="botao ${f.decidir && v === f.melhor ? "principal" : f.valor === v ? "ligado" : ""}" data-final="${v}" aria-pressed="${f.valor === v}">${nome[v]}</button>`).join("")}</div></div></section>`;
  },

  _trechosAprendidos(d) {
    const bloco = (grupo, titulo, pouco) => {
      const t = d.trechos[grupo];
      if (!t.videos) return "";
      const conta = (n, e) => `${numero(n)} <small>esperado: ${decimal(e)}</small>`;
      const linhas = t.linhas.map((x) => `<tr><td>${esc(x.nome)}${x.diz ? `<small class="canal-diz canal-${x.diz}">${x.diz === "sai" ? "sai mais" : "volta mais"}</small>` : ""}</td><td>${decimal(x.minutos)} min</td><td>${conta(x.sai, x.sai_esperado)}</td><td>${conta(x.volta, x.volta_esperado)}</td></tr>`).join("");
      return `<section class="canal-aprendido"><h3>${titulo}</h3><p class="sub">${t.videos === 1 ? "1 vídeo medido" : `${t.videos} vídeos medidos`}. ${pouco}</p>
        <table class="canal-tabela"><tr><th>O que passava</th><th>Tempo</th><th>Saídas e pulos</th><th>Voltas</th></tr>${linhas}</table></section>`;
    };
    const falta = d.trechos.episodio.videos < d.minimo_longos;
    const texto = bloco("episodio", "Episódios: onde saem e onde voltam", falta ? `Com ${d.minimo_longos}, o que passar do acaso vai como pista no pedido da edição.` : "O que passa do acaso já vai como pista no pedido da edição.")
      + bloco("serie", "Melhores momentos: onde saem e onde voltam", "Os momentos com mais saídas e voltas já vão como pista no pedido da próxima série.");
    return texto ? `${texto}<p class="sub canal-nota">“Esperado” é quantas cairiam ali só pelo tempo que o trecho ocupa.</p>`
      : '<section class="canal-aprendido"><h3>Vídeos longos</h3><p class="sub">Nenhum vídeo longo feito no Studio tem a curva de retenção ainda.</p></section>';
  },

  _comecosAprendidos(d) {
    const nomes = { short: "Shorts", longo: "Vídeos longos", live: "Lives" };
    const lista = (l) => l.map((v) => `<button class="canal-comeco" data-video="${esc(v.codigo)}"><span>${esc(v.titulo)}</span><b>${numero(v.pct)}%</b></button>`).join("");
    const blocos = Object.entries(d.comecos).map(([f, c]) => `<div><h4>${nomes[f]}: ${numero(c.meio)}% ainda assistem aos ${c.segundos} s</h4>
      <small>Os que mais seguraram</small>${lista(c.mais)}<small>Os que menos seguraram</small>${lista(c.menos)}</div>`).join("");
    return blocos ? `<section class="canal-aprendido"><h3>O começo dos vídeos</h3><p class="sub">Metade dos vídeos de cada formato segura mais que isto, e metade segura menos. Clique num deles para ver o começo.</p><div class="canal-comecos">${blocos}</div></section>` : "";
  },

  // ---------------------------------------------------------------- ligar o canal
  async ligarCanal() {
    const el = this.abrir({ titulo: "Ligar o canal", sub: "Uma vez só. O Studio lê os números. Enviar vídeos é uma permissão à parte (passo 4).", tamanho: "m" });
    const passo = (n, feito, titulo, texto, botoes) => `<li class="${feito ? "feito" : ""}"><i>${feito ? icone("feito") : n}</i><div><strong>${titulo}</strong><p class="sub">${texto}</p><div class="linha">${botoes}</div></div></li>`;
    const desenhar = async () => {
      const r = await api("canal", {}, { calado: true });
      if (!r || !el.isConnected) return;
      const s = r.situacao;
      el.innerHTML = `<div class="canal-passos"><ol>
        ${passo(1, s.credencial, "Criar a sua chave no Google", "É de graça e só uma vez. O guia abre cada página no lugar certo. No fim, o Google baixa um arquivo .json.", `<button class="botao" data-b="guia">Abrir o guia</button><button class="botao ${s.credencial ? "" : "principal"}" data-b="credencial">${s.credencial ? "Trocar o arquivo" : "Escolher o arquivo baixado"}</button>`)}
        ${passo(2, s.ligado && !s.problema, "Entrar com a conta do canal", s.problema ? esc(s.problema) : s.ligado ? `Ligado desde ${esc(s.desde || "")}.` : "Abre a página do Google no seu navegador. A senha é digitada lá: o Studio não vê.", `<button class="botao ${s.credencial && (!s.ligado || s.problema) ? "principal" : ""}" data-b="entrar" ${s.credencial ? "" : "disabled"}>${s.ligado ? "Entrar de novo" : "Entrar no Google"}</button>`)}
        ${passo(3, r.contas != null, "Escolher como usar os números", r.contas == null ? "Só os números do YouTube, ou também as comparações do Studio." : r.contas ? "O Studio compara os vídeos e aponta as quedas." : "Só os números do YouTube, sem contas do Studio.", `<button class="botao ${s.ligado && r.contas == null ? "principal" : ""}" data-b="contas">${r.contas == null ? "Escolher" : "Mudar"}</button>`)}
        ${passo(4, r.envio.modo === "direto", "Enviar vídeos direto pelo Studio (opcional)", this._textoDoEnvio(r.envio), this._botoesDoEnvio(s, r.envio))}
        ${passo(5, r.chat, "Acompanhar o chat das lives (opcional)", "Com o Studio aberto durante a live, ele anota a hora das mensagens e das risadas. Ajuda a achar os melhores momentos. Nome e texto não são guardados.", `<button class="botao" data-b="chat" data-sim="${r.chat ? "" : "1"}" ${s.ligado && r.contas ? "" : "disabled"}>${r.chat ? "Desligar" : "Ligar"}</button>`)}
      </ol><p class="sub canal-termos">O Studio usa os Serviços de API do YouTube: valem os Termos de Serviço do YouTube (youtube.com/t/terms) e a Política de Privacidade do Google (policies.google.com/privacy). A autorização fica só neste PC, cifrada pelo Windows. Para tirar o acesso: ${s.ligado || s.problema ? "o botão abaixo ou " : ""}myaccount.google.com/permissions.</p></div>
      ${s.ligado || s.problema ? '<footer class="janela-pe"><button class="botao perigo-leve" data-b="desligar">Desligar o canal</button><span class="espaco"></span><button class="botao" data-b="fechar">Fechar</button></footer>' : ""}`;
    };
    el.onclick = async (e) => {
      const b = e.target.closest("[data-b]");
      if (!b) return;
      const qual = b.dataset.b;
      if (qual === "guia") return api("config_guia", { qual: "canal" });
      if (qual === "fechar") return this.fechar();
      if (qual === "contas") return this.contasDoCanal(null, true);
      if (qual === "chat") { if (await api("canal_chat", { sim: !!b.dataset.sim })) desenhar(); return; }
      if (qual === "credencial") { const r = await api("canal_credencial"); if (r && r.texto) this.app.avisar(r.texto, "ok"); return desenhar(); }
      if (qual === "desligar") {
        if (!(await this.app.dialogo.confirmar({ titulo: "Desligar o canal", sim: "Desligar", perigo: true, texto: "O Studio perde o acesso, e os números que vieram do YouTube saem deste PC. Os vídeos e projetos não mudam.\n\nDesligar?" }))) return;
        const r = await api("canal_desligar");
        if (r) this.app.avisar(r.texto, "ok");
        return desenhar();
      }
      if (qual === "envio_direto" || qual === "envio_claude") {
        const r = await api("envio_escolher", { modo: qual.slice(6) });
        if (r) this.app.avisar(r.modo === "direto" ? "Pronto: os próximos vídeos vão direto pelo Studio." : "Os próximos vídeos vão pelo Claude.", "ok");
        return desenhar();
      }
      if (qual === "envio_testar") {
        if (!(await this.app.dialogo.confirmar({ titulo: "Envio de teste", sim: "Enviar o teste", texto: "O Studio vai enviar um vídeo de 5 segundos para o seu canal, como privado: só você vê, e ninguém é avisado.\n\nDepois, abra o link, confira se está privado e apague no YouTube Studio.\n\nEnviar?" }))) return;
        const t = await api("envio_testar");
        if (!t) return;
        this.app.tarefas.seguir(t.tarefa, (f) => {
          if (f.situacao === "ok") this.app.avisar("O teste chegou privado no canal.", "ok");
          if (el.isConnected) desenhar();
          return f.situacao === "ok";
        });
        return desenhar();
      }
      if (qual === "envio_ver") { const v = await api("canal", {}, { calado: true }); if (v && v.envio.teste) window.open(v.envio.teste.link, "_blank"); return; }
      const antes = await api("canal", {}, { calado: true });
      const r = await api("canal_ligar", { publicar: qual === "permitir" || !!(antes && antes.situacao.pode_publicar) });
      if (!r) return;
      b.disabled = true;
      b.textContent = "Termine no navegador...";
      this.app.tarefas.seguir(r.tarefa, (t) => {
        if (t.situacao === "ok") { this.app.avisar("Canal ligado.", "ok"); api("canal_atualizar", {}, { calado: true }); }
        if (el.isConnected) desenhar();
        return t.situacao === "ok";
      });
    };
    desenhar();
  },

  _textoDoEnvio(e) {
    if (!e.pode) return "Sem isso, os vídeos continuam indo pelo Claude no Chrome. Com a permissão, o Studio sobe o vídeo sempre privado, põe a thumb e a playlist e só então marca a hora.";
    if (e.testando) return "Enviando o vídeo de teste. Acompanhe em Rodando agora.";
    if (!e.teste) return "Permissão dada. Falta o envio de teste: um vídeo de 5 segundos, privado.";
    const falta = e.teste.avisos.length ? ` ${esc(e.teste.avisos.join(" "))}` : "";
    return `Teste enviado ${esc(e.teste.quando)}.${falta} ${e.modo === "direto" ? "Os vídeos vão direto pelo Studio." : "Confira se ele está privado e escolha."}`;
  },

  _botoesDoEnvio(s, e) {
    const b = (qual, texto, principal = false, ativo = true) => `<button class="botao ${principal ? "principal" : ""}" data-b="${qual}" ${ativo ? "" : "disabled"}>${texto}</button>`;
    if (!e.pode) return b("permitir", "Dar a permissão", false, s.ligado && !s.problema);
    if (!e.teste) return b("envio_testar", "Fazer o envio de teste", true, !e.testando);
    return b("envio_ver", "Ver o teste") + (e.modo === "direto" ? b("envio_claude", "Voltar para o Claude") : b("envio_direto", "Usar o envio direto", true)) + b("envio_testar", "Testar de novo", false, !e.testando);
  },

  /** A escolha do dono: so os numeros do YouTube, ou tambem as contas do Studio em cima deles. */
  async contasDoCanal(codigo = null, voltar = false) {
    const el = this.abrir({ titulo: "Como usar os números", tamanho: "m" });
    const r = await api("canal", {}, { calado: true });
    el.innerHTML = `<div class="canal-passos"><p>O YouTube tem uma regra para programas que usam os números dele: não criar <strong>números novos</strong> a partir dos dele sem permissão. Comparar um vídeo com a mediana do canal, apontar as quedas e aprender com elas são contas desse tipo.</p>
      <p>Aqui só você vê essas contas, no seu PC, com os números do seu próprio canal. Mesmo assim, a regra existe, e quem não a segue pode perder o acesso pela API (não o canal). Por isso a escolha é sua. O guia explica como pedir a permissão ao YouTube.</p>
      <label class="opcao"><input type="radio" name="contas" value="1" ${r && r.contas === false ? "" : "checked"}><span>Usar também as contas do Studio<small>Compara com a mediana, aponta as quedas e aprende com elas. Tudo marcado como conta do Studio.</small></span></label>
      <label class="opcao"><input type="radio" name="contas" value="0" ${r && r.contas === false ? "checked" : ""}><span>Só os números do YouTube<small>O gráfico aparece em cima dos cortes, sem conclusões: você olha e decide.</small></span></label></div>
      <footer class="janela-pe"><button class="botao fantasma" data-b="guia">Ver o guia</button><span class="espaco"></span><button class="botao principal" data-b="ok">Salvar</button></footer>`;
    el.onclick = async (e) => {
      const b = e.target.closest("[data-b]");
      if (!b) return;
      if (b.dataset.b === "guia") return api("config_guia", { qual: "canal" });
      if (!(await api("canal_contas", { sim: el.querySelector("[name=contas]:checked").value === "1" }))) return;
      if (codigo) return this.videoDoCanal(codigo);
      if (voltar) return this.ligarCanal();
      this._fecharJa();
    };
  },
});
