// PRONTOS PARA POSTAR (1.31.0): a tela do modo automatico. Cada video pronto com player, titulo, thumb e um botao Postar (que
// abre a revisao de sempre: nada vai para o YouTube sem o dono confirmar); embaixo, o que o Studio esta fazendo, o que precisa
// do dono e o que so ele pode fazer. O motor e interface_web/prontos.py. Aqui tambem ficam o botao "Editar sozinho" do Inicio
// e a pergunta ao fechar a janela com a fila rodando.
"use strict";

class TelaProntos {
  constructor(app) {
    this.app = app;
    this.el = $("tela-prontos");
    this.menu = document.querySelector('.menu-item[data-tela="prontos"]');
    this.estado = null;
    this.desenhado = "";
    this.el.onclick = (e) => this._clicou(e);
    $("inicio-automatico").onclick = () => (this.ligado() ? this.app.mostrarTela("prontos") : this.ligar());
    this.carregar();
    setInterval(() => { if (!document.hidden) this.carregar(); }, 5000);
  }

  ligado() { return !!(this.estado && this.estado.ligado); }

  async carregar() {
    const r = await api("automatico_estado", {}, { calado: true });
    if (!r) return;
    this.estado = r.estado;
    this._menuEInicio();
    if (this.app.tela === "prontos") this.desenhar();
  }

  _menuEInicio() {
    const s = this.estado, n = s.prontos.length + s.precisa.length;
    this.menu.classList.toggle("escondida", !s.ligado && !n && !s.fila.length);
    const conta = this.menu.querySelector(".menu-conta");
    conta.textContent = n;
    conta.classList.toggle("escondida", !n);
    $("inicio-automatico").querySelector("span").textContent = s.ligado ? (n ? `Prontos para postar (${s.prontos.length})` : "Edição automática ligada") : "Editar sozinho";
  }

  async ligar(escolher = false) {
    const r = await api("automatico_ligar", { escolher });
    if (!r || r.cancelou) return;
    this.estado = r.estado;
    this._menuEInicio();
    this.app.mostrarTela("prontos");
    this.app.avisar("Ligado. Clique em Escolher vídeo, ou grave: o que chegar na pasta é editado sozinho.", "ok");
  }

  // ---------------------------------------------------------- desenho
  /** So troca o que mudou: um video tocando nao para porque o andamento andou. */
  desenhar() {
    const s = this.estado;
    if (!s) return;
    if (!this.el.querySelector("[data-pr-lista]")) {
      this.el.innerHTML = `<div data-pr-topo></div><div data-pr-precisa></div><div class="pr-lista" data-pr-lista></div><div data-pr-agora></div><div data-pr-aprender></div><div data-pr-voce></div>`;
      this.partes = {};
    }
    this._parte("topo", this._topo(s));
    this._parte("precisa", this._precisa(s));
    this._parte("lista", this._lista(s));
    this._parte("agora", this._agora(s));
    this._parte("aprender", this._aprender(s.ligado && s.aprender && s.aprender.ligado ? s.aprender : null));
    this._parte("voce", this._voce(s));
  }

  _parte(nome, html) {
    if (this.partes[nome] === html) return;
    this.partes[nome] = html;
    const el = this.el.querySelector(`[data-pr-${nome}]`), aberta = el.contains(document.activeElement);
    if (nome === "lista" && el.querySelector("video") && !el.querySelector("video").paused) { this.partes[nome] = null; return; }
    el.innerHTML = html;
    if (aberta) el.querySelector("button")?.focus();
  }

  _topo(s) {
    const n = s.prontos.length, parado = s.pausado || s.segurando;
    const sub = !s.ligado ? "A edição automática está desligada" : n ? `${n} ${n > 1 ? "vídeos prontos" : "vídeo pronto"}. Nada é postado sem você.` : "Os vídeos que o Studio edita sozinho aparecem aqui. Nada é postado sem você.";
    return topoDaTela("Prontos para postar", sub, s.ligado
      ? `<button class="botao ${parado ? "" : "principal"}" data-pr="escolher">Escolher vídeo</button><button class="botao" data-pr="opcoes">Opções</button><button class="botao ${parado ? "principal" : ""}" data-pr="${parado ? "continuar" : "pausar"}">${parado ? `${icone("tocar")} Continuar` : "Pausar"}</button>`
      : `<button class="botao principal" data-pr="ligar">Editar sozinho</button>`);
  }

  _precisa(s) {
    const itens = s.precisa.map((i) => `<div class="pr-linha"><div><strong>${esc(i.nome)}</strong>${i.problemas.map((p) => `<span>${esc(p.texto)}</span>`).join("")}</div>
      <button class="botao principal" data-pr="tentar" data-id="${i.id}">Tentar de novo</button><button class="botao fantasma" data-pr="tirar" data-id="${i.id}">Tirar da fila</button></div>`);
    if (s.claude.tipo) itens.unshift(`<div class="pr-linha"><div><strong>Claude</strong><span>${esc(s.claude.frase)}</span></div>${s.claude.tipo === "login" ? '<button class="botao principal" data-pr="login">Entrar na conta</button>' : '<button class="botao" data-pr="continuar">Tentar agora</button>'}</div>`);
    return itens.length ? `<section class="bloco"><div class="bloco-topo"><h2>Precisa de você</h2></div>${itens.join("")}</section>` : "";
  }

  _lista(s) {
    if (!s.prontos.length && s.ligado && !s.agora.length && !s.fila.length && !s.precisa.length) return this._comoFunciona(s);
    if (!s.prontos.length) return `<div class="nada">${s.ligado ? "Nenhum vídeo pronto ainda. Quando a edição terminar, ele aparece aqui." : "Quando você liga, o Studio olha a pasta das gravações, edita o que chegar e põe os vídeos prontos aqui."}</div>`;
    return s.prontos.map((v) => { const quem = `data-item="${v.item}" data-video="${esc(v.video)}"`; return `<article class="pr-cartao ${v.tipo}">
      <button class="pr-capa" data-pr="tocar" ${quem} aria-label="Assistir ${esc(v.titulo)}" style="background-image:url('${esc((v.thumb ? arq(v.thumb) : v.tipo === "short" ? mini(v.arquivo, 270, 480) : mini(v.arquivo, 640, 360)).replaceAll("'", "%27"))}')"><span>${icone("tocar")}</span></button>
      <div class="pr-texto"><small>${v.serie ? "Melhores momentos" : v.tipo === "short" ? "Short" : "Vídeo longo"} · ${esc(v.live)}</small><h3>${esc(v.titulo)}</h3>
        <div class="linha"><button class="botao principal" data-pr="postar" ${quem}>Postar</button><button class="botao fantasma" data-pr="mais" ${quem}>Mais opções</button></div></div></article>`; }).join("");
  }

  /** Nada pronto e nada na fila: a tela explica o que fazer. */
  _comoFunciona(s) {
    const passos = [["Escolha um vídeo", "Clique em Escolher vídeo, lá em cima. Serve qualquer gravação sua, de qualquer pasta."],
      ["O Studio edita", "Ele faz os Shorts. Se o vídeo tem 20 minutos ou mais, faz o episódio também. Demora: pode minimizar."],
      ["Você assiste e posta", "O Windows avisa quando terminar, e os vídeos aparecem nesta tela."]];
    return `<section class="bloco pr-como"><div class="bloco-topo"><h2>Como funciona</h2></div><ol>${passos.map(([nome, texto]) => `<li><strong>${nome}</strong><span>${texto}</span></li>`).join("")}</ol>
      <div class="nada">Gravação nova nesta pasta entra sozinha, sem escolher: ${esc(s.pasta)}</div></section>`;
  }

  _agora(s) {
    if (!s.ligado && !s.agora.length) return "";
    const linhas = s.agora.map((a) => `<div class="tarefa">${a.pct == null ? "" : `<div class="tarefa-numero"><strong>${Math.round(a.pct)}%</strong><span>${esc(a.falta || "")}</span></div>`}
      <div class="tarefa-nome">${esc(a.passo)}: ${esc(a.nome)}</div><div class="barra"><div class="barra-cheia" style="width:${a.pct == null ? 100 : Math.round(a.pct)}%"></div></div><div class="tarefa-frase">${esc(a.frase || "")}</div></div>`);
    const espera = s.fila.map((f) => `<div class="pr-linha"><div><strong>${esc(f.nome)}</strong><span>${esc(f.situacao === "parado" ? "Você parou esta gravação." : f.espera || "Na fila")}</span></div>
      ${f.situacao === "parado" ? `<button class="botao" data-pr="tentar" data-id="${f.id}">Continuar</button>` : /espaço/i.test(f.espera) ? '<button class="botao" data-pr="espaco">Liberar espaço</button>' : ""}<button class="botao fantasma" data-pr="tirar" data-id="${f.id}">Tirar da fila</button></div>`);
    const frase = s.outro_studio ? "Tem outra janela do Studio aberta cuidando da fila." : s.segurando ? "Esperando para atualizar o Studio: nada novo começa. Clique em Continuar para desistir." : s.pausado ? "Pausado. O passo que já começou termina, e nada novo começa." : linhas.length || espera.length ? "" : "Nada na fila.";
    return `<section class="bloco"><div class="bloco-topo"><h2>Agora</h2><button class="botao fantasma" data-pr="diario">Ver o diário</button></div>${frase ? `<div class="nada">${esc(frase)}</div>` : ""}${linhas.join("")}${espera.join("")}</section>`;
  }

  _aprender(a) {
    if (!a) return "";
    const n = a.estudados.short + a.estudados.longo, sub = a.esperando ? `${a.esperando} na pasta para estudar` : n ? `${n} ${n > 1 ? "vídeos estudados" : "vídeo estudado"}` : "Ponha na pasta vídeos editados do jeito que você gosta.";
    const linha = (nome, lista) => lista.length ? `<div class="pr-linha"><div><strong>${nome}</strong><span>Aprendi: ${esc(lista.join("; "))}.</span></div></div>` : "";
    const agora = a.agora ? `<div class="tarefa"><div class="tarefa-nome">Estudando um vídeo de referência</div><div class="tarefa-frase">${esc(a.agora.frase || "")}</div></div>` : "";
    return `<section class="bloco"><div class="bloco-topo"><h2>Aprender com outros vídeos</h2><span class="sub">${esc(sub)}</span><button class="botao fantasma" data-pr="aprendeu">O que ele aprendeu</button><button class="botao fantasma" data-pr="aprender">Abrir a pasta</button></div>${agora}${linha("Shorts", a.aprendi.short)}${linha("Vídeos longos", a.aprendi.longo)}</section>`;
  }

  _voce(s) {
    const faltam = s.ligado ? s.so_voce.filter((x) => !x.feito) : [];
    if (!faltam.length) return "";
    const botao = { sons: "Ouvir os sons", musicas: "Abrir a pasta", canal: "Abrir o Canal", papo: "Responder" };
    return `<section class="bloco"><div class="bloco-topo"><h2>Para os vídeos ficarem melhores</h2><span class="sub">Opcional, e uma vez só.</span></div>${faltam.map((x) => `<div class="pr-linha"><div><strong>${esc(x.texto)}</strong><span>${esc(x.sem)}</span></div><button class="botao" data-pr="voce" data-id="${x.id}">${botao[x.id]}</button></div>`).join("")}</section>`;
  }

  // ---------------------------------------------------------- botoes
  async _fazer(acao, dados = {}) {
    const r = await api(acao, dados);
    if (r && r.texto) this.app.avisar(r.texto, "ok");
    await this.carregar();
    return r;
  }

  async _clicou(e) {
    const b = e.target.closest("button[data-pr]");
    if (!b) return;
    const o = b.dataset.pr, v = this.estado.prontos.find((x) => x.item === b.dataset.item && x.video === b.dataset.video), id = b.dataset.id;
    if (b.dataset.video && !v) this.carregar();  // esse video saiu da lista: nunca age em outro no lugar dele
    else if (o === "ligar") this.ligar();
    else if (o === "escolher") this._fazer("automatico_escolher");
    else if (o === "pausar" || o === "continuar") this._fazer(`automatico_${o}`);
    else if (o === "tentar") this._fazer("automatico_tentar", { item: id });
    else if (o === "tirar") {
      if (await this.app.dialogo.confirmar({ titulo: "Tirar da fila?", texto: "O Studio para de editar esta gravação sozinho. O que já foi feito continua no projeto.", sim: "Tirar da fila" })) this._fazer("automatico_tirar", { item: id });
    } else if (o === "login") entrarNoClaude(this.app);
    else if (o === "espaco") this.app.janelas.espaco();
    else if (o === "diario") this.diario();
    else if (o === "opcoes") this.opcoes();
    else if (o === "aprender") api("aprender_pasta");
    else if (o === "aprendeu") this.app.janelas.tecnicas();
    else if (o === "voce") this.soVoce(id);
    else if (o === "tocar") this._tocar(b, v);
    else if (o === "postar") this.app.janelas.publicarDe(api("prontos_postar", { item: v.item, video: v.video }));
    else if (o === "mais") this.mais(v);
  }

  _tocar(b, v) {
    this.el.querySelectorAll("video").forEach((x) => x.pause());
    const video = document.createElement("video");
    Object.assign(video, { className: "pr-capa", src: arq(v.arquivo), controls: true, autoplay: true });
    b.replaceWith(video);
  }

  async mais(v) {
    const longo = v.tipo === "longo", quem = { item: v.item, video: v.video };
    const o = await this.app.dialogo.escolher({ titulo: v.titulo, texto: "O que você quer fazer com este vídeo?", opcoes: [
      { valor: null, texto: "Cancelar" }, { valor: "titulo", texto: "Trocar o título" }, ...(longo && v.thumbs.length > 1 ? [{ valor: "thumb", texto: "Trocar a thumb" }] : []),
      { valor: "editar", texto: "Mexer na edição" }, ...(longo && !v.serie ? [{ valor: "desfazer", texto: "Desfazer as decisões" }] : []), { valor: "descartar", texto: "Descartar" }] });
    if (o === "titulo") return this._titulo(v, quem);
    if (o === "thumb") return this._thumb(v, quem);
    if (o === "editar") return v.tipo === "short" ? this.app.janelas.revisarShorts(v.projeto) : v.serie ? this.app.janelas.revisarSerie(v.projeto) : this.app.abrirEditor(v.projeto);
    if (o === "desfazer") {
      const r = await this._fazer("automatico_desfazer", quem);
      if (r && r.pergunta && await this.app.dialogo.confirmar({ titulo: "Desfazer as decisões?", texto: r.pergunta, sim: "Desfazer", perigo: true })) this._fazer("automatico_desfazer", { ...quem, mesmo_assim: true });
      return;
    }
    if (o === "descartar" && await api("prontos_descartar", quem)) {
      this.app.avisos.mostrar("Tirei da lista. O vídeo continua no projeto.", "ok", [{ texto: "Desfazer", fazer: () => this._fazer("prontos_voltar", quem) }], 12);
      this.carregar();
    }
  }

  async _titulo(v, quem) {
    const outros = v.titulos.map((t, n) => ({ t, n })).filter((x) => x.t !== v.titulo);
    let n = "escrever";
    if (outros.length) n = await this.app.dialogo.escolher({ titulo: "Trocar o título", texto: "Escolha uma das opções ou escreva o seu.", opcoes: [{ valor: null, texto: "Cancelar" }, ...outros.map((x) => ({ valor: x.n, texto: x.t })), { valor: "escrever", texto: "Escrever outro" }] });
    if (n == null) return;
    if (n !== "escrever") return this._fazer("prontos_trocar", { ...quem, qual: "titulo", n });
    const texto = await this.app.dialogo.perguntar({ titulo: "Trocar o título", valor: v.titulo, sim: "Trocar" });
    if (texto) this._fazer("prontos_trocar", { ...quem, texto });
  }

  _thumb(v, quem) {
    const j = this.app.janelas, el = j.abrir({ titulo: "Trocar a thumb", sub: v.titulo, tamanho: "m" });
    el.innerHTML = `<div class="pr-thumbs">${v.thumbs.map((t, n) => `<button data-n="${n}" class="${t === v.thumb ? "ativa" : ""}" aria-label="Thumb ${n + 1}"><img src="${esc(arq(t))}" alt=""></button>`).join("")}</div>`;
    el.onclick = async (e) => {
      const b = e.target.closest("button[data-n]");
      if (b && await this._fazer("prontos_trocar", { ...quem, qual: "thumb", n: Number(b.dataset.n) })) j.fechar();
    };
  }

  async soVoce(id) {
    if (id === "sons") return this.app.janelas.sons();
    if (id === "musicas") return api("automatico_musicas");
    if (id === "canal") return this.app.mostrarTela("canal");
    const r = await this.app.dialogo.escolher({ titulo: "Papo sem graça pode sair sozinho?",
      texto: "O Studio só tira um papo quando as três coisas acontecem juntas: nota de interesse 3 ou menos, ninguém ri e ninguém reage. Tudo o que ele tirar fica anotado no diário e dá para desfazer.",
      opcoes: [{ valor: null, texto: "Depois" }, { valor: "nao", texto: "Não, deixe o papo" }, { valor: "sim", texto: "Pode tirar", tipo: "principal" }] });
    if (r) this._fazer("automatico_papo", { sim: r === "sim" });
  }

  async opcoes() {
    const s = this.estado, o = await this.app.dialogo.escolher({ titulo: "Edição automática", texto: `Pasta das gravações:\n${s.pasta}`, opcoes: [
      { valor: null, texto: "Fechar" }, { valor: "pasta", texto: "Trocar a pasta" }, ...(s.ja_estavam ? [{ valor: "antigas", texto: "Editar uma gravação antiga" }] : []),
      { valor: "serie", texto: "Melhores momentos de uma série" }, { valor: "papo", texto: "Papo sem graça" }, { valor: "corretor", texto: s.corretor ? "Parar de consertar sozinho" : "Conferir e consertar sozinho" }, { valor: "aprender", texto: s.aprender && s.aprender.ligado ? "Parar de estudar vídeos de referência" : "Aprender com vídeos de referência" }, { valor: "descartados", texto: "Shorts que o Studio descartou" }, { valor: "desligar", texto: "Desligar" }] });
    if (o === "pasta") this.ligar(true);
    else if (o === "papo") this.soVoce("papo");
    else if (o === "corretor") this._corretor(!s.corretor);
    else if (o === "aprender") this._ligarAprender(!(s.aprender && s.aprender.ligado));
    else if (o === "descartados") this._escolherDaLista("Shorts que o Studio descartou", "Ele achou sem graça ou impossível de entender. O vídeo continua no projeto.", (await api("automatico_descartados")).videos.map((v) => ({ nome: `${v.titulo} · ${v.live}`, dados: { item: v.item, video: v.video } })), "prontos_voltar", "Trazer de volta", "Voltou");
    else if (o === "antigas") this._escolherDaLista("Editar uma gravação antiga", "Estas já estavam na pasta quando você ligou, então ficaram de fora.", (await api("automatico_antigas")).gravacoes.map((g) => ({ nome: g.nome, dados: { chave: g.chave } })), "automatico_incluir", "Editar");
    else if (o === "serie") this._escolherDaLista("Melhores momentos de uma série", "Séries sem episódio novo há 14 dias ou mais. O resto é automático.", (await api("automatico_series")).series.map((x) => ({ nome: x, dados: { serie: x } })), "automatico_serie", "Fazer");
    else if (o === "desligar" && await this.app.dialogo.confirmar({ titulo: "Desligar a edição automática?", texto: "O que está rodando para. Os vídeos prontos continuam nos projetos.", sim: "Desligar" })) this._fazer("automatico_desligar");
  }

  async _ligarAprender(liga) {
    if (liga && !await this.app.dialogo.confirmar({ titulo: "Aprender com vídeos de referência?", sim: "Ligar e abrir a pasta",
      texto: "Ponha na pasta aprender vídeos editados do jeito que você gosta. Quando não tiver nada para editar, o Studio estuda como eles foram cortados. Ele guarda só números, nunca a imagem, o som ou a fala. Precisa de 5 vídeos de um tipo para tirar uma conclusão, e gasta um pedido ao Claude por vídeo." })) return;
    this._fazer("aprender_ligar", { sim: liga });
  }

  async _corretor(liga) {
    if (liga && !await this.app.dialogo.confirmar({ titulo: "Conferir e consertar sozinho?", sim: "Ligar",
      texto: "Antes de aparecer aqui, cada vídeo passa por uma conferência, com o Claude olhando como quem nunca viu a live. O que estiver errado é consertado uma vez, e fica a melhor das duas versões. Um Short sem graça é descartado. Gasta um pouco mais do seu plano do Claude e do tempo do PC." })) return;
    this._fazer("automatico_corretor", { sim: liga });
  }

  _escolherDaLista(titulo, sub, lista, acao, botao, feito = "Na fila") {
    const el = this.app.janelas.abrir({ titulo, sub, tamanho: "m" });
    el.innerHTML = `<div class="pr-janela">${lista.map((x, k) => `<div class="pr-linha"><div><strong>${esc(x.nome)}</strong></div><button class="botao" data-k="${k}">${botao}</button></div>`).join("") || '<div class="nada">Nada para mostrar agora.</div>'}</div>`;
    el.onclick = async (e) => {
      const b = e.target.closest("button[data-k]");
      if (!b) return;
      b.disabled = true;
      if (await this._fazer(acao, lista[Number(b.dataset.k)].dados)) b.textContent = feito;
      else b.disabled = false;
    };
  }

  async diario() {
    const r = await api("automatico_diario");
    if (!r) return;
    const el = this.app.janelas.abrir({ titulo: "Diário da edição automática", sub: "Tudo o que o Studio decidiu sozinho, e por quê", tamanho: "m" });
    el.innerHTML = `<div class="pr-janela">${r.diario.map((d) => `<div class="pr-linha"><div><small>${esc(d.quando.replace("T", " ").slice(0, 16))}${d.projeto ? ` · ${esc(d.projeto)}` : ""}</small><span class="pr-${d.tipo}">${esc(d.texto)}</span></div></div>`).join("") || '<div class="nada">Nada ainda.</div>'}</div>`;
  }
}

/** Atualizar com a fila rodando: nao comeca passo novo e so atualiza quando o de agora terminar. */
async function esperarOAutomatico(app) {
  const s = app.telas.prontos.estado;
  if (!s || !s.ligado || s.livre) return true;
  const o = await app.dialogo.escolher({ titulo: "O Studio está editando", texto: "Atualizar agora interrompe o passo que está rodando, e ele recomeça depois.",
    opcoes: [{ valor: null, texto: "Cancelar" }, { valor: "agora", texto: "Atualizar agora" }, { valor: "esperar", texto: "Atualizar quando o passo terminar", tipo: "principal" }] });
  if (o !== "esperar") return o === "agora";
  await api("automatico_segurar", { sim: true });
  app.avisar("Combinado: assim que este passo terminar, o Studio atualiza.");
  const olhar = setInterval(async () => {
    const r = await api("automatico_estado", {}, { calado: true });
    if (r && r.estado.livre) { clearInterval(olhar); app.telas.prontos.estado = r.estado; app.atualizar(); }
  }, 3000);
  return false;
}

/** Fechar com a fila rodando (a janela do Studio chama). Devolve true: a resposta segue por aqui. */
window.perguntarFechar = () => {
  const app = window.app;
  if (!app || !app.telas || !app.telas.prontos) return false;
  if (!window.perguntandoFechar) {
    window.perguntandoFechar = true;
    app.dialogo.escolher({ titulo: "O Studio ainda está editando", texto: "Se você minimizar, ele continua e avisa quando terminar. Se fechar, ele continua de onde parou na próxima vez que você abrir.",
      opcoes: [{ valor: null, texto: "Cancelar" }, { valor: "fechar", texto: "Fechar mesmo assim" }, { valor: "minimizar", texto: "Minimizar e continuar", tipo: "principal" }] })
      .then((como) => { window.perguntandoFechar = false; if (como) api("janela_fechar", { como }); });
  }
  return true;
};
