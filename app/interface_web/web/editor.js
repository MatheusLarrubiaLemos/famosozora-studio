// EDITOR DE VIDEO da interface nova: player (o do navegador, tocando a copia leve analise\proxy.mp4), lista de
// cortes, episodios (uma live separada em varios) e linha do tempo. As contas (o que sai, o que acelera, quanto o video fica) e a gravacao sao feitas pelo
// motor em Python (interface_web/cortes.py): cada botao manda a edicao inteira e recebe ela recalculada (this.op).
// Grava so no "Salvar edicao" (servidor.py).
"use strict";

const ICONE = {
  tocar: '<path d="M7 4.5v15l12-7.5z"/>',
  pausar: '<rect x="6" y="4.5" width="4" height="15" rx="1"/><rect x="14" y="4.5" width="4" height="15" rx="1"/>',
  manter: '<path d="M20 6 9 17l-5-5"/>',
  cortar: '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M20 4 8.1 15.9M14.5 14.5 20 20M8.1 8.1 12 12"/>',
  som: '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11"/>',
  mudo: '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5z"/><path d="m16 9.5 5 5M21 9.5l-5 5"/>',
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
    this.motivo = "";
    this.qual = "cortes"; // o painel da direita: cortes ou episodios
    this.ver = "editado"; // o que toca: editado (pula os cortes), tudo ou so os cortes
    this.velBase = 1;
    this.selecionado = -1;
    this.linha = new LinhaDoTempo($("linha"), {
      aoPular: (t) => this.pular(t),
      aoSelecionar: (k) => this.selecionar(k, false),
      aoPedaco: (t, certo) => this.escolherPedaco(t, certo),
      aoAjustar: (k, lado, livre) => this.op("borda", { k, lado, livre }, { ...this._estado(), trechos: this.copiaAntesDoArrasto }),
      aoEpisodio: (k) => this.escolherEpisodio(k),
      aoDivisa: (k, t, livre) => this.op("ep_mover", { k, t, livre }),
      aoMenu: (ponto) => this.menu(ponto),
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
    this._comecar(d);
    $("video-aviso").classList.toggle("escondida", d.tem_video);
    this.video.src = d.tem_video ? `/midia/video?${q}` : "";
    this.linha.carregar(d, (nome) => `/midia/folha?${q}&f=${encodeURIComponent(nome)}`);
    this._receber(d);
    this._marcarSalvo();
    this._qual("cortes");
    if (d.falta_copia) this._refazerCopia();
    $("pl-total").textContent = tempoTxt(d.duracao);
    $("ed-dur-original").textContent = tempoTxt(d.duracao);
    this._carregarVersoes();
    this._cortesDoClaude(d.cortes_do_claude);
  }

  _comecar(d) {
    this.dados = d;
    this.historico = [];
    this.futuro = [];
    this.selecionado = -1;
    this.linha.divisoes = [];
    this.linha.pedaco = null;
    this.episodio = 0;
    this.rodada = 1;
    this.pararEm = null;
    this.versao = d.versao_edicao;
    this.serie = d.serie;
  }

  /** A copia leve sumiu (Liberar espaco) ou ficou pela metade: refaz sozinha; enquanto isso o player usa o original. */
  async _refazerCopia() {
    const nome = this.projeto.nome;
    if (this.app.tarefas.rodando().some((t) => t.modulo === "autoedit.proxy" && t.projeto === nome)) return;
    const r = await api("copia_leve", { p: nome });
    if (!r) return;
    const porque = this.dados && this.dados.copia_estragada ? "A cópia leve desta live ficou pela metade e não abre" : "Esta live está sem a cópia leve";
    this.app.avisar(`${porque}: estou fazendo outra. O seu vídeo original está inteiro, e o editor usa ele enquanto isso.`, "info");
    this.app.tarefas.seguir(r.tarefa, (t) => {
      if (t.situacao !== "ok" || !this.dados || this.projeto.nome !== nome) return false;
      this._novaMidia();
      return true;
    });
  }

  /** O video, a onda e as imagens de novo (a analise ou a copia leve terminou), sem perder o que voce mexeu. */
  async _novaMidia() {
    const d = await (await fetch(`/api/editor?${this.q}`)).json().catch(() => null);
    if (!d || d.erro || !this.dados) return;
    const agora = this.video.currentTime;
    Object.assign(this.dados, { onda: d.onda, onda_ms: d.onda_ms, miniaturas: d.miniaturas, falta_copia: d.falta_copia, copia_estragada: d.copia_estragada });
    this.video.src = `/midia/video?${this.q}&v=${Date.now()}`;
    this.video.currentTime = agora;
    const { divisoes, marcas } = this.linha;
    this.linha.carregar({ ...d, trechos: this.trechos, resultado: this.resultado, marcadores: this.marcadores, lista_episodios: this.listaEps },
      (nome) => `/midia/folha?${this.q}&f=${encodeURIComponent(nome)}`);
    Object.assign(this.linha, { divisoes, marcas });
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
    this._comecar(d);
    this.linha.capitulos = d.capitulos || [];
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
      b.className = "versao" + (v.chave === "padrao" ? "" : " extra") + (v.chave === this.versao ? " ativa" : "");
      b.title = v.sugestoes ? `Trocar para a versão ${v.nome}` : "O Claude ainda não escolheu os melhores momentos: clique para pedir";
      b.innerHTML = `${v.nome.replace(" (~15 min)", "")}<small>${v.duracao_final ? tempoTxt(v.duracao_final, true) : "—"}</small>`;
      b.onclick = () => (v.sugestoes ? this.trocarVersao(v) : this.pedirMelhores(v));
      caixa.appendChild(b);
    }
    const mais = document.createElement("button"); // as versoes que cortam mais ficam guardadas aqui
    mais.className = "versao";
    mais.textContent = "Avançado";
    mais.setAttribute("aria-expanded", caixa.classList.contains("abertas"));
    mais.onclick = () => mais.setAttribute("aria-expanded", caixa.classList.toggle("abertas"));
    if (this.versoes.length > 1) caixa.appendChild(mais);
  }

  async trocarVersao(v) {
    const revisadas = this.trechos.filter((t) => t.origem !== "manual" && t.revisado).length;
    if (v.chave === this.versao) return;
    if (revisadas && !(await this.app.dialogo.confirmar({ titulo: `Trocar para “${v.nome}”?`, sim: "Trocar",
      texto: `As sugestões de agora (${revisadas} que você já revisou) dão lugar às desta versão. Os cortes que você marcou à mão ficam. Dá para desfazer.` }))) return;
    // ficam so os seus cortes manuais + as sugestoes da versao nova
    const trechos = this.trechos.filter((t) => t.origem === "manual").concat(v.sugestoes.map((s) => ({ ...s })));
    this.rodada = 1;
    if (await this.op("trechos", {}, null, { trechos, versao: v.chave })) this.app.avisar(`Versão "${v.nome}"`);
  }

  async pedirMelhores(v) {
    const nome = this.projeto.nome;
    if (!(await this.app.dialogo.confirmar({ titulo: v.nome, sim: "Pedir ao Claude", texto: "O Claude ainda não escolheu os melhores momentos desta live. Ele lê a transcrição inteira (leva alguns minutos). Dá para continuar mexendo." }))) return;
    const r = await api("melhores_pedir", { p: nome });
    if (!r) return;
    this.app.avisar("O Claude está escolhendo os melhores momentos. Quando terminar, a versão aparece aqui.", "info");
    this.app.tarefas.seguir(r.tarefa, (t) => {
      if (t.situacao !== "ok" || !this.dados || this.projeto.nome !== nome) return false;
      this._carregarVersoes().then(() => { const nova = this.versoes.find((x) => x.chave === v.chave); if (nova && nova.sugestoes) this.trocarVersao(nova); });
      return true;
    });
  }

  // ------------------------------------------------ mudar a edicao (sempre passando pelo motor)
  _estado() {
    return { trechos: this.trechos, marcadores: this.marcadores, introducao: this.introducao, episodios: this.episodios, versao: this.versao, serie: this.serie };
  }

  /** Um botao: manda a edicao inteira e recebe ela recalculada. dados pode ser uma funcao (calculada na vez dela).
   *  antes = a foto para o Desfazer (no arrasto a edicao ja mudou na tela); por_cima = o que trocar antes de mandar. */
  op(op, dados = {}, antes = null, porCima = null) {
    const vez = async () => {
      const d = typeof dados === "function" ? dados() : dados;
      if (!this.dados || !d) return false;
      const foto = this._comDivisoes(antes || this._estado());
      const pedir = (mais = {}) => api("editor_mudar", { p: this.projeto.nome, estado: { ...this._estado(), ...porCima }, op, ...d, ...mais });
      let r = await pedir();
      if (r && r.pergunta) r = (await this.app.dialogo.confirmar({ titulo: "Pedaço protegido", texto: r.pergunta, sim: "Cortar mesmo assim", perigo: true })) ? await pedir({ forcar: true }) : null;
      if (!this.dados) return false;
      if (!r) { // recusado: a tela volta ao que era
        this.trechos = foto.trechos;
        this.copiaAntesDoArrasto = foto.trechos.map((t) => ({ ...t }));
        this.linha.definirTrechos(this.trechos, this.resultado);
        this.linha.definirResto(this._paraLinha());
        return false;
      }
      this.historico.push(foto);
      if (this.historico.length > 200) this.historico.shift();
      this.futuro = [];
      if (porCima && porCima.versao) this.versao = porCima.versao;
      const alvo = this.trechos[this.selecionado];
      if (r.selecionado != null) this.selecionado = r.selecionado;
      this._receber(r, r.selecionado == null ? alvo : null);
      return r;
    };
    this.fila = (this.fila || Promise.resolve()).then(vez, vez); // um botao de cada vez, na ordem em que voce apertou
    return this.fila;
  }

  /** A foto do Desfazer: a edicao e onde voce dividiu (as divisoes sao so da tela: sozinhas nao mudam o video). */
  _comDivisoes(estado) { return JSON.parse(JSON.stringify({ ...estado, divisoes: this.linha.divisoes })); }

  _paraLinha() {
    return { marcadores: this.marcadores, protegidos: this.protegidos, lista_episodios: this.listaEps };
  }

  _receber(r, alvo) {
    this.trechos = r.trechos;
    this.resultado = r.resultado;
    this.duracaoFinal = r.duracao_final;
    this.marcadores = r.marcadores || [];
    this.introducao = r.introducao || null;
    this.episodios = r.episodios || [];
    this.listaEps = r.lista_episodios || [];
    this.protegidos = r.protegidos || [];
    this.episodio = Math.max(0, Math.min(this.episodio, this.listaEps.length - 1));
    this.copiaAntesDoArrasto = this.trechos.map((t) => ({ ...t }));
    if (alvo) this.selecionado = this.trechos.findIndex((t) => Math.abs(t.inicio - alvo.inicio) < 0.5 || Math.abs(t.fim - alvo.fim) < 0.5);
    this.linha.definirTrechos(this.trechos, this.resultado);
    this.linha.selecionar(this.selecionado);
    this.linha.pedaco = null;
    this.linha.episodio = this.episodio;
    this.linha.definirResto(this._paraLinha());
    [...$("ed-versoes").children].forEach((b, k) => b.classList.toggle("ativa", !!(this.versoes || [])[k] && this.versoes[k].chave === this.versao));
    $("ed-gerar").textContent = this.listaEps.length > 1 ? "Gerar os episódios" : "Revisar e gerar";
    $("painel-resumo").textContent = r.resumo || "";
    if (r.dica) $("painel-resumo").textContent += ` ${r.dica}`;
    if (r.recado) this.app.avisar(r.recado, "ok");
    $("ed-dur-final").textContent = tempoTxt(this.duracaoFinal);
    const menos = this.dados.duracao ? Math.round((1 - this.duracaoFinal / this.dados.duracao) * 100) : 0;
    $("ed-economia").textContent = menos > 0 ? `−${menos}%` : "sem cortes";
    if (this.salvo !== undefined) this._botaoSalvar();
    $("ed-desfazer").disabled = !this.historico.length;
    $("ed-refazer").disabled = !this.futuro.length;
    this._lista();
    this._listaEpisodios();
    this._botoesDeCorte();
  }

  // ------------------------------------------------ salvar
  _foto() { return JSON.stringify(this._estado()); }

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
    if (!this.temMudancas()) return true;
    if (this.salvando) return false;
    this.salvando = true;
    this._botaoSalvar();
    try {
      const r = await (await fetch("/api/salvar", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ p: this.projeto.nome, ...this._estado() }),
      })).json();
      if (r.erro) throw new Error(r.erro);
      this.salvando = false;
      this._marcarSalvo();
      const nome = this.projeto.nome;
      if (!calado) this.app.avisos.mostrar(`Edição salva. O episódio vai ter ${tempoTxt(this.duracaoFinal, true)}.`, "ok",
        this.listaEps.length > 1 ? [] : [{ texto: "Revisar e gerar", fazer: () => this.app.janelas.revisarEpisodio(nome) }], 12);
      return true;
    } catch (e) {
      this.salvando = false;
      this._botaoSalvar();
      this.app.avisar(`Não consegui salvar: ${e.message}`);
      return false;
    }
  }

  /** Desfazer e refazer: volta a foto inteira (cortes, marcadores, episodios e versao). */
  _voltar(de, para) {
    const vez = async () => {
      if (!de.length || !this.dados) return;
      const foto = de.pop();
      const { divisoes, ...estado } = foto;
      const r = await api("editor_mudar", { p: this.projeto.nome, estado, op: "trechos" });
      if (!r) { de.push(foto); return; }
      para.push(this._comDivisoes(this._estado()));
      this.linha.divisoes = divisoes || [];
      this.versao = foto.versao;
      this.serie = foto.serie;
      this._receber(r, this.trechos[this.selecionado]);
    };
    this.fila = (this.fila || Promise.resolve()).then(vez, vez);
    return this.fila;
  }

  desfazer() { return this._voltar(this.historico, this.futuro); }

  refazer() { return this._voltar(this.futuro, this.historico); }

  definirAcao(k, acao) {
    if (!this.trechos[k]) return;
    this.selecionado = k;
    this.op("acao", { k, como: acao });
  }

  // ------------------------------------------------ marcar, cortar e dividir
  marcar(lado) {
    this.linha.marcas[lado] = Math.round(this.video.currentTime * 1000) / 1000;
    this.linha.sujo = true;
    this._botoesDeCorte();
  }

  /** Marcou o comeco e o fim: o "Cortar o pedaco" fica laranja, porque e o que falta apertar. Idem o Excluir com algo escolhido. */
  _botoesDeCorte() {
    const { a, b } = this.linha.marcas, tr = this.trechos && this.trechos[this.selecionado];
    $("tl-cortar").classList.toggle("principal", a != null && b != null);
    $("tl-excluir").disabled = !this.linha.pedaco && !tr;
  }

  /** O pedaco que fica no ponto t: vai de uma divisao (ou de um corte) ate a proxima. */
  _pedacoEm(t) {
    const r = this._noResultado(t);
    if (r && r.acao === "cortar") return null;
    let inicio = 0, fim = this.dados.duracao;
    const borda = (x) => { if (x <= t) inicio = Math.max(inicio, x); else fim = Math.min(fim, x); };
    for (const x of this.resultado) if (x.acao === "cortar") { borda(x.fim > t ? x.inicio : x.fim); }
    this.linha.divisoes.forEach(borda);
    return { inicio, fim };
  }

  /** Clicou na trilha: escolhe o pedaco. Nas imagens e no som so vale se voce ja dividiu ali (senao e so para andar pelo video). */
  escolherPedaco(t, certo) {
    if (!this.dados || t < 0 || t > this.dados.duracao) return;
    const p = this._pedacoEm(t), dividido = p && this.linha.divisoes.some((d) => d === p.inicio || d === p.fim);
    this.linha.pedaco = p && (certo || dividido) ? p : null;
    if (this.linha.pedaco) this.selecionar(-1, false);
    this.linha.sujo = true;
    this._botoesDeCorte();
  }

  /** D: em cima de uma sugestao ou de um corte, divide ele; no que fica no video, passa a tesoura ali (dois pedacos). */
  dividir() {
    if (!this.dados) return;
    const t = Math.round(this.video.currentTime * 1000) / 1000;
    if (this.trechos.some((x) => x.acao !== "manter" && t > x.inicio && t < x.fim)) return this.op("dividir", { t });
    const p = this._pedacoEm(t);
    if (!p || t - p.inicio < 0.05 || p.fim - t < 0.05) return this.app.avisar("Aqui já está dividido. Leve o vídeo até outro ponto.");
    this.historico.push(this._comDivisoes(this._estado()));
    this.futuro = [];
    this.linha.divisoes = [...this.linha.divisoes, t].sort((x, y) => x - y);
    this.linha.pedaco = null;
    this.linha.sujo = true;
    $("ed-desfazer").disabled = false;
    $("ed-refazer").disabled = true;
    this._botoesDeCorte();
    if (!this.jaExplicou) this.app.avisar("Dividido. Clique no pedaço que você quer tirar e aperte Delete.", "ok");
    this.jaExplicou = true;
  }

  /** Delete: tira do video o pedaco escolhido. Num corte seu, desfaz o corte (como sempre foi); numa sugestao, corta. */
  async excluir() {
    const p = this.linha.pedaco, t = this.trechos[this.selecionado];
    if (p) {
      const r = await this.op("cortar", { a: p.inicio, b: p.fim });
      if (r) this.app.avisar(`Tirei ${tempoTxt(p.fim - p.inicio, true)} do vídeo (Ctrl+Z desfaz).`, "ok");
    } else if (t) this.op(t.origem === "manual" && t.acao !== "manter" ? "apagar" : "acao", { k: this.selecionado, como: "cortar" });
    else this.app.avisar("Clique na faixa Resultado no pedaço que você quer tirar. Para separar um pedaço, use Dividir (D).");
  }

  async cortarMarcado() {
    const { a, b } = this.linha.marcas;
    if (a == null || b == null) return this.app.avisar("Marque o começo (I) e o fim (O) do pedaço antes de cortar.");
    if (await this.op("cortar", { a, b })) { this.linha.marcas = {}; this.linha.sujo = true; this._botoesDeCorte(); }
  }

  /** Enter e Backspace: decide a sugestao escolhida e ja vai para a proxima. */
  async decidir(op) {
    if (this.selecionado < 0) return this.irSugestao(false);
    if (await this.op(op, () => (this.trechos[this.selecionado] ? { k: this.selecionado } : null))) this.irSugestao(false);
  }

  _doTipo(t) {
    return !this.motivo || t.motivo === this.motivo || (this.motivo === "papo_fora" && t.motivo === "duvida");
  }

  irSugestao(paraTras) {
    const t = this.selecionado >= 0 && this.trechos[this.selecionado] ? this.trechos[this.selecionado].inicio : this.video.currentTime;
    const lista = this.trechos.map((x, k) => ({ x, k })).filter(({ x }) => x.origem !== "manual" && this._doTipo(x));
    const alvo = paraTras ? lista.filter(({ x }) => x.inicio < t - 0.05).pop() : lista.find(({ x }) => x.inicio > t + 0.05);
    if (alvo) this.selecionar(alvo.k); else this.app.avisar(paraTras ? "Não tem sugestão antes desta." : "Não tem mais sugestão daqui para a frente.");
  }

  async aceitarTodas() {
    if (!this.motivo && !(await this.app.dialogo.confirmar({ titulo: "Aceitar todas", texto: "Aceitar TODAS as sugestões que você ainda não revisou?", sim: "Aceitar todas" }))) return;
    this.op("aceitar_tipo", { motivo: this.motivo });
  }

  async marcador(tipo, t = this.video.currentTime) {
    if (!tipo) tipo = await this.app.dialogo.escolher({ titulo: "Marcador aqui", texto: tempoTxt(t), opcoes: [{ valor: "nota", texto: "Nota" }, { valor: "capitulo", texto: "Capítulo" }, { valor: "short", texto: "Short", tipo: "principal" }] });
    if (!tipo) return;
    let texto = "";
    if (tipo !== "short") texto = await this.app.dialogo.perguntar({ titulo: tipo === "capitulo" ? "Título do capítulo" : "Nota", sim: "Marcar" });
    if (texto !== null) this.op("marcador", { t, tipo, texto });
  }

  async tocarPedaco(inicio, fim, ver) {
    if (ver) this._ver(ver);
    this.pular(inicio);
    this.pararEm = fim;
    this.video.play();
  }

  // ------------------------------------------------ menus
  menu({ t, k, marcador, x, y }) {
    const itens = [], { a, b } = this.linha.marcas, tr = this.trechos[k], ep = this.listaEps.findIndex((e) => t < e.fim);
    if (marcador) itens.push({ texto: `Tirar o marcador${marcador.texto ? ` “${marcador.texto}”` : ""}`, fazer: () => this.op("marcador_tirar", { t: marcador.tempo }) }, null);
    if (tr) {
      this.selecionar(k, false);
      itens.push({ texto: "Manter (fica)", fazer: () => this.definirAcao(k, "manter") }, { texto: "Cortar (sai)", fazer: () => this.definirAcao(k, "cortar") },
        { texto: "Acelerar", fazer: () => this.definirAcao(k, "acelerar") }, { texto: "Velocidade do acelerado…", fazer: () => this.velocidadeDe(k) },
        { texto: "Assistir só este trecho", fazer: () => this.tocarPedaco(tr.inicio, tr.fim, "tudo") });
      if (tr.origem === "manual") itens.push({ texto: "Apagar este corte meu", fazer: () => this.op("apagar", { k }) });
      itens.push(null);
    }
    if (!tr) {
      const p = this._pedacoEm(t);
      if (p) itens.push({ texto: `Excluir este pedaço (${tempoTxt(p.fim - p.inicio, true)})`, fazer: () => { this.linha.pedaco = p; this.excluir(); } });
      itens.push({ texto: "Dividir aqui (D)", fazer: () => { this.pular(t); this.video.currentTime = t; this.dividir(); } }, null);
    }
    itens.push({ texto: "Criar um Short daqui", fazer: () => this.op("short", { t }) }, { texto: "Marcar um Short aqui", fazer: () => this.marcador("short", t) },
      { texto: "Capítulo aqui…", fazer: () => this.marcador("capitulo", t) }, { texto: "Nota aqui…", fazer: () => this.marcador("nota", t) });
    if (a != null && b != null) itens.push({ texto: "Cortar o pedaço marcado (X)", fazer: () => this.cortarMarcado() }, { texto: "O pedaço marcado é a introdução", fazer: async () => { if (await this.op("introducao", { a, b })) { this.linha.marcas = {}; this.linha.sujo = true; } } });
    if (this.introducao) itens.push({ texto: "Tirar a marca de introdução", fazer: () => this.op("introducao") });
    itens.push(null, { texto: "Dividir em episódios aqui", fazer: () => this.dividirAqui(t) });
    if (this.listaEps.length > 1 && ep >= 0) itens.push({ texto: `Assistir o episódio ${ep + 1}`, fazer: () => this.assistirEpisodio(ep) });
    abrirMenu(x, y, itens);
  }

  async velocidadeDe(k) {
    const v = await this.app.dialogo.escolher({ titulo: "Acelerar quanto?", opcoes: [1.5, 2, 3, 4, 8].map((n) => ({ valor: n, texto: `${String(n).replace(".", ",")}x`, tipo: n === 2 ? "principal" : "" })) });
    if (v) this.op("acao", { k, como: "acelerar", velocidade: v });
  }

  maisOpcoes() {
    const r = $("ed-mais").getBoundingClientRect();
    abrirMenu(r.left, r.bottom + 6, [
      { texto: this.listaEps.length > 1 ? "Gerar os episódios aprovados" : "Revisar e gerar", fazer: () => this.gerar() }, null,
      { texto: "Cortar mais (só no que ficou)", fazer: () => this.cortarMais() },
      { texto: "Refazer as sugestões com as regras de agora", fazer: () => this.op("refazer") },
      { texto: "Regras dos cortes automáticos…", fazer: () => this.app.janelas.regrasDeCorte() },
      { texto: "Analisar a live de novo", fazer: () => this.analisarDeNovo() }, null,
      { texto: "Separar em episódios (pedir ao Claude)", fazer: () => this.separar() },
      { texto: this.serie ? "✓ É episódio de série" : "É episódio de série", fazer: () => { this.serie = !this.serie; this._botaoSalvar(); this.app.avisar(this.serie ? "Marcado como episódio de série: o Studio avisa se faltar a introdução." : "Não é mais episódio de série."); } }, null,
      { texto: "Atalhos do teclado", fazer: () => this.atalhos() }]);
  }

  async cortarMais() {
    const faltam = this.trechos.filter((t) => t.origem !== "manual" && !t.revisado).length;
    if (faltam && !(await this.app.dialogo.confirmar({ titulo: "Cortar mais", sim: "Procurar mais", texto: `Ainda tem ${faltam} sugestão(ões) que você não revisou. Elas continuam na lista. Procurar mais cortes assim mesmo?` }))) return;
    const r = await this.op("cortar_mais", { rodada: this.rodada + 1 });
    if (r && r.rodada) this.rodada = r.rodada;
  }

  async analisarDeNovo() {
    const nome = this.projeto.nome;
    if (!(await this.app.dialogo.confirmar({ titulo: "Analisar a live de novo", sim: "Analisar", texto: "O Studio mede de novo o som e a imagem e refaz as sugestões. Leva alguns minutos e dá para continuar mexendo. Os cortes que você fez à mão ficam." }))) return;
    if (!(await this.salvar(true))) return; // a analise escreve no mesmo arquivo da edicao
    const r = await api("analisar", { p: nome });
    if (r) this.app.tarefas.seguir(r.tarefa, (t) => {
      if (t.situacao !== "ok" || !this.dados || this.projeto.nome !== nome) return false;
      if (this.temMudancas()) { this._novaMidia().then(() => this.op("refazer")); return true; }
      this.abrir(this.projeto);
      return true;
    });
  }

  atalhos() {
    const lista = ["Espaço ou K: tocar e pausar", "J e L: mais devagar e mais rápido", "← e →: 5 segundos (vírgula e ponto: quadro a quadro)", "Ctrl + ← e →: corte anterior e próximo",
      "I e O: começo e fim do pedaço", "X: cortar o pedaço marcado", "D: dividir no ponto do vídeo", "Delete: tirar o pedaço escolhido (ou apagar um corte seu)", "T: marcador", "N e B: próxima sugestão e a anterior", "Enter e Backspace: aceitar e recusar a sugestão",
      "C, A e M: cortar, acelerar e manter o trecho escolhido", "Roda do mouse: aproximar e afastar (+ e −)", "Shift + roda: andar para os lados", "↑ e ↓: volume", "S: tirar e pôr o som", "Ctrl+Z e Ctrl+Y: desfazer e refazer", "Ctrl+S: salvar", "Alt ao arrastar: não gruda na palavra"];
    this.app.dialogo.mostrar({ titulo: "Atalhos do editor", lista });
  }

  // ------------------------------------------------ episodios (uma live, varios episodios)
  _qual(qual) {
    this.qual = qual;
    document.querySelectorAll("#painel-qual .aba").forEach((b) => b.classList.toggle("ativa", b.dataset.qual === qual));
    $("painel-cortes").classList.toggle("escondida", qual !== "cortes");
    $("lista-cortes").classList.toggle("escondida", qual !== "cortes");
    $("lista-episodios").classList.toggle("escondida", qual !== "episodios");
  }

  _listaEpisodios() {
    const l = this.listaEps, varios = l.length > 1;
    const curtos = l.map((e, k) => (e.curto ? `Ep ${k + 1}` : "")).filter(Boolean);
    $("lista-episodios").innerHTML = `
      <div class="sub">${varios ? `${l.length} episódios · ${l.filter((e) => e.aprovado).length} aprovado(s) · ${l.filter((e) => e.gerado === "gerado").length} gerado(s)` : "A live inteira é um episódio. Para separar em vários, peça ao Claude ou leve o vídeo até o ponto e clique em “Dividir aqui”."}</div>
      ${curtos.length ? `<div class="aviso-amarelo">Curto demais: ${curtos.join(", ")}. Que tal juntar com o vizinho?</div>` : ""}
      ${varios ? l.map((e, k) => `<div class="ep ${k === this.episodio ? "escolhido" : ""}" data-ep="${k}">
        <div class="ep-topo"><strong>Ep ${k + 1}</strong><span class="mono">${tempoTxt(e.duracao, true)}</span><span class="espaco"></span><small class="${e.aprovado ? "ok" : ""}">${e.aprovado ? "aprovado" : "falta aprovar"}${e.gerado ? ` · ${esc(e.gerado)}` : ""}</small></div>
        ${k === this.episodio ? `<input class="campo" data-titulo placeholder="Título no YouTube (vazio = o da live com “parte ${k + 1}”)" value="${esc(e.titulo || "")}" aria-label="Título do episódio ${k + 1}">
        ${e.motivo ? `<small>${esc(e.motivo)}</small>` : ""}
        <div class="ep-botoes"><button class="botao" data-e="assistir">Assistir</button><button class="botao ${e.aprovado ? "" : "principal"}" data-e="aprovar">${e.aprovado ? "Tirar a aprovação" : "Aprovar"}</button>
        ${k + 1 < l.length ? '<button class="botao" data-e="juntar">Juntar com o próximo</button>' : ""}<button class="botao" data-e="gerar">Gerar só este</button></div>` : e.titulo ? `<small>${esc(e.titulo)}</small>` : ""}</div>`).join("") : ""}
      <div class="ep-botoes"><button class="botao" data-e="dividir">Dividir aqui</button><button class="botao" data-e="separar">${varios ? "Pedir de novo ao Claude" : "Separar com o Claude"}</button><button class="botao" data-e="lugares" title="Sem o Claude: marca em amarelo na linha do tempo as pausas grandes">Mostrar lugares bons</button></div>`;
  }

  escolherEpisodio(k) {
    if (k < 0) return;
    this.episodio = this.linha.episodio = k;
    this._qual("episodios");
    this._listaEpisodios();
    const e = this.listaEps[k];
    this.pular(e.inicio);
    this.linha.mostrar(e.inicio, e.fim);
  }

  assistirEpisodio(k) {
    const e = this.listaEps[k];
    this.tocarPedaco(e.inicio, e.fim, "editado");
  }

  async dividirAqui(t = this.video.currentTime) {
    if (await this.op("ep_dividir", { t })) { this._qual("episodios"); this.app.avisar(`Dividido: agora são ${this.listaEps.length} episódios (Ctrl+Z desfaz).`); }
  }

  async separar() {
    const nome = this.projeto.nome;
    if (this.listaEps.length > 1 && !(await this.app.dialogo.confirmar({ titulo: "Separar em episódios", sim: "Pedir de novo", texto: `Essa live já está separada em ${this.listaEps.length} episódios. Pedir a divisão de novo ao Claude? (a de agora volta com Ctrl+Z)` }))) return;
    if (!(await this.salvar(true))) return; // o Claude le os cortes gravados
    const r = await api("episodios_separar", { p: nome });
    if (!r) return;
    this.app.avisar("O Claude está lendo a live (já sem o que sai) para achar onde dividir. Você confere antes de gerar.", "info");
    this.app.tarefas.seguir(r.tarefa, (t) => {
      if (t.situacao !== "ok") return false;
      const aqui = this.dados && this.projeto.nome === nome;
      api("episodios_separados", { p: nome, gravar: !aqui }).then(async (d) => {
        if (!d) return;
        if (aqui) { this.episodio = 0; await this.op("episodios", { lista: d.lista }); this._qual("episodios"); }
        this.app.avisos.mostrar([`O Claude sugeriu ${d.lista.length || 1} episódio(s) em “${nome}”. Confira cada um e aprove.`, ...d.avisos].join("\n"), "ok", [], 12);
      });
      return true;
    });
  }

  async mostrarLugares() {
    if (!(await this.salvar(true))) return;
    const r = await api("episodios_lugares", { p: this.projeto.nome });
    if (!r) return;
    this.linha.lugares = r.lugares;
    this.linha.sujo = true;
    this.app.avisar(r.lugares.length ? `${r.lugares.length} lugar(es) bom(ns), em amarelo na faixa Episódios. Leve o vídeo até um e clique em “Dividir aqui”.` : "Não achei pausa grande para dividir. Leve o vídeo até o ponto e clique em “Dividir aqui”.");
  }

  /** Revisar e gerar: um episodio so abre a revisao; varios geram os aprovados (ou so o pedido). */
  async gerar(numeros = []) {
    const nome = this.projeto.nome;
    if (!(await this.salvar(true))) return;
    if (this.listaEps.length < 2) return this.app.janelas.revisarEpisodio(nome);
    const antes = await api("episodios_antes", { p: nome, estado: this._estado() });
    if (!antes) return;
    if (antes.avisos.length && !(await this.app.dialogo.confirmar({ titulo: "Gerar assim mesmo?", lista: antes.avisos, sim: "Gerar assim mesmo" }))) return;
    let r = await api("episodios_gerar", { p: nome, numeros });
    if (r && r.todos_prontos) {
      if (!(await this.app.dialogo.confirmar({ titulo: "Gerar de novo?", texto: "Todos os aprovados já foram gerados.", sim: "Gerar de novo" }))) return;
      r = await api("episodios_gerar", { p: nome, de_novo: true });
    }
    if (r) this.app.avisar(`Gerando ${r.quantos} episódio(s), um de cada vez. Acompanhe em Rodando agora.`);
  }

  // ------------------------------------------------ lista de cortes
  _lista() {
    const caixa = $("lista-cortes");
    const itens = this.trechos
      .map((t, k) => ({ t, k }))
      .filter(({ t }) => this.filtro === "todos" || (this.filtro === "manual" ? t.origem === "manual" : t.origem !== "manual"))
      .filter(({ t }) => this._doTipo(t));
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
        <div class="item-info">${t.rodada ? `${t.rodada}ª rodada · ` : ""}${tempoTxt(t.inicio)} → ${tempoTxt(t.fim)} · ${tempoTxt(t.fim - t.inicio, true)}</div></div>
        <div class="item-acoes">${botao("manter", "Manter (M)")}${botao("cortar", "Cortar (C)")}${botao("acelerar", "Acelerar (A)")}</div>
      </div>`;
    }).join("");
  }

  selecionar(k, pular = true) {
    this.selecionado = k;
    if (k >= 0) this.linha.pedaco = null;
    this.linha.selecionar(k);
    const t = this.trechos[k];
    if (t && pular) { this.pular(t.inicio); this.linha.mostrar(t.inicio, t.fim); }
    document.querySelectorAll("#lista-cortes .item").forEach((el) => el.classList.toggle("selecionado", Number(el.dataset.k) === k));
    document.querySelector(`#lista-cortes .item[data-k="${k}"]`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    this._botoesDeCorte();
  }

  // ------------------------------------------------ player
  pular(t) {
    if (!this.dados) return;
    t = Math.max(0, Math.min(this.dados.duracao, t));
    this.pararEm = null;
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
    if (tocando && this.pararEm != null && t >= this.pararEm) { this.pararEm = null; v.pause(); }
    else if (tocando && this.ver === "cortes") { // so o que sai: do fim de um corte pula para o comeco do proximo
      const r = this._noResultado(t);
      if (!r || r.acao !== "cortar") {
        const prox = this.resultado.find((x) => x.acao === "cortar" && x.inicio >= t - 0.01);
        if (prox) v.currentTime = prox.inicio + 0.01; else v.pause();
      }
      estado = "Isto sai";
    } else if (tocando && this.ver === "editado") {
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
    $("ed-voltar").onclick = async () => {
      if (this.temMudancas() && !(await this.app.dialogo.confirmar({ titulo: "Voltar sem salvar?", texto: "Você não salvou a edição. Voltar e perder o que mudou?", sim: "Voltar sem salvar", perigo: true }))) return;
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
    this.video.addEventListener("error", () => {
      if (!this.dados || !this.dados.tem_video || this.dados.falta_copia) return; // sem video, ou ja estou fazendo a copia que abre
      this.app.avisar("O player não conseguiu abrir este vídeo.");
    });
    this._volume();

    const vel = $("pl-velocidades");
    vel.innerHTML = VELOCIDADES.map((v) => `<button data-v="${v}" class="${v === 1 ? "ativa" : ""}">${v}x</button>`).join("");
    vel.onclick = (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      this.velBase = Number(b.dataset.v);
      vel.querySelectorAll("button").forEach((x) => x.classList.toggle("ativa", x === b));
    };

    $("ed-mais").onclick = () => this.maisOpcoes();
    $("ed-gerar").onclick = () => this.gerar();
    $("tl-entrada").onclick = () => this.marcar("a");
    $("tl-saida").onclick = () => this.marcar("b");
    $("tl-cortar").onclick = () => this.cortarMarcado();
    $("tl-dividir").onclick = () => this.dividir();
    $("tl-excluir").onclick = () => this.excluir();
    $("tl-marcador").onclick = () => this.marcador();
    $("sug-antes").onclick = () => this.irSugestao(true);
    $("sug-depois").onclick = () => this.irSugestao(false);
    $("sug-todas").onclick = () => this.aceitarTodas();
    $("pl-ver").onclick = (e) => { const b = e.target.closest("[data-ver]"); if (b) this._ver(b.dataset.ver); };
    $("painel-qual").onclick = (e) => { const b = e.target.closest("[data-qual]"); if (b) this._qual(b.dataset.qual); };
    $("painel-motivo").innerHTML = ['<option value="">Todos os tipos</option>', ...Object.entries(NOMES_MOTIVO).filter(([m]) => !["manual", "duvida"].includes(m)).map(([m, n]) => `<option value="${m}">${n}</option>`)].join("");
    $("painel-motivo").onchange = (e) => { this.motivo = e.target.value; this._lista(); };
    $("lista-episodios").onclick = (e) => {
      const b = e.target.closest("[data-e]"), linha = e.target.closest("[data-ep]"), k = this.episodio;
      if (!b) { if (linha && Number(linha.dataset.ep) !== k) this.escolherEpisodio(Number(linha.dataset.ep)); return; }
      const fazer = { assistir: () => this.assistirEpisodio(k), aprovar: () => this.op("ep_aprovar", { k, sim: !this.listaEps[k].aprovado }), juntar: () => this.op("ep_juntar", { k }),
        gerar: () => this.gerar([k + 1]), dividir: () => this.dividirAqui(), separar: () => this.separar(), lugares: () => this.mostrarLugares() };
      fazer[b.dataset.e]();
    };
    $("lista-episodios").onchange = (e) => { if ("titulo" in e.target.dataset) this.op("ep_titulo", { k: Number(e.target.closest("[data-ep]").dataset.ep), titulo: e.target.value }); };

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
      if (e.key === "Enter" && e.target.closest("button, a")) return; // Enter num botao aperta o botao
      if (e.ctrlKey) {
        const bordas = k === "arrowleft" || k === "arrowright" ? this.trechos.map((t) => t.inicio) : null;
        const alvo = bordas && (k === "arrowright" ? bordas.find((t) => t > this.video.currentTime + 0.05) : bordas.filter((t) => t < this.video.currentTime - 0.05).pop());
        if (alvo != null) this.pular(alvo);
        return;
      }
      const letras = { i: () => this.marcar("a"), o: () => this.marcar("b"), x: () => this.cortarMarcado(), d: () => this.dividir(), t: () => this.marcador(),
        n: () => this.irSugestao(false), b: () => this.irSugestao(true), enter: () => this.decidir("aceitar"), backspace: () => this.decidir("recusar"),
        j: () => this._velocidade(-1), l: () => this._velocidade(1), ",": () => this.pular(this.video.currentTime - 1 / 30), ".": () => this.pular(this.video.currentTime + 1 / 30), "?": () => this.atalhos(),
        delete: () => this.excluir(), s: () => $("pl-mudo").click(), arrowup: () => this._mudarVolume(0.05), arrowdown: () => this._mudarVolume(-0.05) };
      if (letras[k]) { e.preventDefault(); letras[k](); return; }
      if (k === " " || k === "k") { e.preventDefault(); this.tocarPausar(); }
      else if (k === "arrowleft") this.pular(this.video.currentTime - 5);
      else if (k === "arrowright") this.pular(this.video.currentTime + 5);
      else if (k === "+" || k === "=") this.linha.definirZoom(this.linha.zoomAtual() + 0.1);
      else if (k === "-") this.linha.definirZoom(this.linha.zoomAtual() - 0.1);
      else if (this.selecionado >= 0 && { c: 1, a: 1, m: 1 }[k]) this.definirAcao(this.selecionado, { c: "cortar", a: "acelerar", m: "manter" }[k]);
    });
  }

  /** O volume do player: so para voce ouvir (nao muda o som do video pronto). Fica lembrado neste PC. */
  _volume() {
    const barra = $("pl-volume"), v = this.video;
    let guardado = {};
    try { guardado = JSON.parse(localStorage.getItem("volume_do_editor")) || {}; } catch (e) { /* sem memoria: 100% */ }
    v.volume = guardado.volume >= 0 && guardado.volume <= 1 ? guardado.volume : 1;
    v.muted = !!guardado.mudo;
    const mostrar = () => {
      const sem = v.muted || !v.volume;
      barra.value = v.muted ? 0 : Math.round(v.volume * 100);
      barra.title = `Volume: ${barra.value}%`;
      $("ic-volume").innerHTML = sem ? ICONE.mudo : ICONE.som;
      $("pl-mudo").title = sem ? "Voltar o som (S)" : "Tirar o som (S)";
      $("pl-mudo").setAttribute("aria-label", $("pl-mudo").title);
      try { localStorage.setItem("volume_do_editor", JSON.stringify({ volume: v.volume, mudo: v.muted })); } catch (e) { /* tudo bem */ }
    };
    barra.oninput = () => { v.muted = false; v.volume = barra.value / 100; };
    barra.onchange = () => barra.blur(); // o teclado volta a ser o do editor
    $("pl-mudo").onclick = () => { if (!v.volume) { v.volume = 0.5; v.muted = false; } else v.muted = !v.muted; };
    v.addEventListener("volumechange", mostrar);
    mostrar();
  }

  _mudarVolume(passo) {
    this.video.volume = Math.max(0, Math.min(1, Math.round((this.video.volume + passo) * 100) / 100));
    this.video.muted = false;
  }

  _velocidade(passo) {
    const k = Math.max(0, Math.min(VELOCIDADES.length - 1, VELOCIDADES.indexOf(this.velBase) + passo));
    this.velBase = VELOCIDADES[k];
    document.querySelectorAll("#pl-velocidades button").forEach((b) => b.classList.toggle("ativa", Number(b.dataset.v) === this.velBase));
  }

  _ver(ver) {
    this.ver = ver;
    document.querySelectorAll("#pl-ver .aba").forEach((b) => b.classList.toggle("ativa", b.dataset.ver === ver));
  }

  _legenda() {
    const itens = [["Fica", COR_TL.mantido], ["Sai", COR_TL.corteLinha], ["Acelera", COR_TL.acelera], ["Silêncio", COR_TL.sugestao.silencio],
      ["Sem jogo", COR_TL.sugestao.sem_jogo], ["Sem ação", COR_TL.sugestao.sem_acao], ["Dúvida / papo fora", COR_TL.sugestao.duvida],
      ["Tentativas", COR_TL.sugestao.tentativas], ["Saída", COR_TL.sugestao.saida], ["Espera", COR_TL.sugestao.espera_amigo], ["Farm", COR_TL.sugestao.farm],
      ["Introdução", COR_TL.intro], ["Marcador", COR_TL.marcador]];
    $("legenda").innerHTML = itens.map(([n, c]) => `<span><i style="background:${c}"></i>${n}</span>`).join("");
  }
}

window.Editor = Editor;
