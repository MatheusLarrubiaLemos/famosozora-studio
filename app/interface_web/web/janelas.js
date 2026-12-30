// AS JANELAS do Studio (1.19.0, desenho "Grafite + Foco"), abertas por cima da tela: revisar os Shorts (legenda),
// publicar no YouTube (a revisao antes de publicar), ligar o "Video relacionado" dos Shorts, juntar partes, excluir,
// liberar espaco, revisar uma retrospectiva antiga e as contas do robo (Reels e TikTok). O
// motor fica em Python (interface_web/legendas.py, paginas.py e extras.py). As janelas da serie ficam em serie.js e a de
// criar a retrospectiva do ano, em retrospectiva.js. Uma janela aberta de cada vez.
"use strict";

class Janelas {
  constructor(app) {
    this.app = app;
    this.fundo = $("janela");
    this.aberta = null; // {el, fechar, antesDeFechar}
    window.addEventListener("keydown", (e) => {
      if (!this.aberta || app.dialogo.fundo.classList.contains("escondida") === false) return;
      if (e.key === "Escape") { e.preventDefault(); this.fechar(); }
      else if (this.aberta.tecla) this.aberta.tecla(e);
    });
  }

  /** Abre uma janela. Devolve o elemento do corpo. tamanho: "g" (quase a tela toda), "m" ou "p". */
  abrir({ titulo, sub = "", tamanho = "m", antesDeFechar = null, tecla = null, aoFechar = null }) {
    if (this.aberta) this._fecharJa();
    this.fundo.innerHTML = `<div class="janela janela-${tamanho}" role="dialog" aria-label="${esc(titulo)}">
      <header class="janela-topo"><div><h2>${esc(titulo)}</h2>${sub ? `<div class="sub">${esc(sub)}</div>` : ""}</div>
      <span class="espaco"></span><button class="botao fantasma icone" data-fechar title="Fechar (Esc)">${icone("fechar")}</button></header>
      <div class="janela-corpo"></div></div>`;
    this.fundo.classList.remove("escondida");
    const el = this.fundo.querySelector(".janela-corpo");
    this.aberta = { el, antesDeFechar, tecla, aoFechar };
    this.fundo.querySelector("[data-fechar]").onclick = () => this.fechar();
    return el;
  }

  async fechar() {
    if (!this.aberta) return;
    if (this.aberta.antesDeFechar && !(await this.aberta.antesDeFechar())) return;
    this._fecharJa();
  }

  _fecharJa() {
    const a = this.aberta;
    this.aberta = null;
    this.fundo.querySelectorAll("video").forEach((v) => { v.pause(); v.removeAttribute("src"); v.load(); });
    this.fundo.classList.add("escondida");
    this.fundo.innerHTML = "";
    if (a && a.aoFechar) a.aoFechar();
    this.app.recarregar();
  }

  // ==================================================================== PUBLICAR (revisar antes de publicar)
  async publicarDe(promessa) {
    const r = await promessa;
    if (r && r.revisao) this.publicar(r.revisao);
  }

  publicar(rev) {
    const app = this.app;
    const estado = { rev, atual: 0, campos: {}, enviando: false };
    const nomeDaJanela = () => `Revisar antes de publicar${estado.rev.itens.length > 1 ? `  (${estado.rev.itens.length} vídeos)` : ""}`;
    const el = this.abrir({ titulo: nomeDaJanela(), tamanho: "g",
      sub: `Nada vai para o YouTube antes de você clicar em Confirmar. Vai por: ${rev.modo} (mude em Configurações).`,
      antesDeFechar: async () => !estado.enviando,
      aoFechar: () => { if (!estado.enviado) api("revisao_fechar", { id: estado.rev.id }); } });
    el.innerHTML = `<div class="pub">
      <aside class="pub-lista" data-lista></aside>
      <section class="pub-form" data-form></section></div>
      <footer class="janela-pe"><span class="sub" data-pe></span><span class="espaco"></span>
        <button class="botao" data-cancelar>Cancelar</button><button class="botao principal grande-m" data-ok>Confirmar e publicar</button></footer>`;
    const guardar = () => {
      const f = el.querySelector("[data-form]");
      const it = estado.rev.itens[estado.atual];
      if (!it || !f.querySelector("[name=titulo]")) return;
      const v = (nome) => (f.querySelector(`[name=${nome}]`) || {}).value;
      estado.campos[it.id] = { titulo: v("titulo"), horario: v("horario"), descricao: v("descricao"), tags: v("tags"), playlist: v("playlist"),
        thumb: it.thumb, motivo: it.motivo, serie: it.tipo === "longo" ? { nome: v("serie_nome"), episodio: v("serie_numero"), dia: v("serie_dia") } : null };
      Object.assign(it, estado.campos[it.id]);
    };
    const mandar = async (extra = {}) => {
      guardar();
      const r = await api("revisao_mudar", { id: estado.rev.id, campos: estado.campos, ...extra });
      if (r) { estado.rev = r.revisao; estado.campos = {}; }
      return !!r;
    };
    const lista = () => {
      const aviso = estado.rev.aviso ? `<div class="aviso-amarelo pub-aviso">${esc(estado.rev.aviso)}</div>` : "";
      el.querySelector("[data-lista]").innerHTML = aviso + estado.rev.itens.map((it, k) => `<div class="pub-linha"><button class="pub-item ${k === estado.atual ? "escolhido" : ""} ${it.titulo.length > it.limite ? "grande-demais" : ""}" data-k="${k}">
        <small>${esc(it.quando)} · ${it.tipo === "short" ? "Short" : "Vídeo longo"}</small><span>${esc(it.titulo_lista)}</span></button>
        <button class="pub-tirar" data-tirar="${k}" title="Tirar ou excluir…" aria-label="Tirar ou excluir ${esc(it.titulo_lista)}">${icone("lixo")}</button></div>`).join("");
    };
    const form = () => {
      const it = estado.rev.itens[estado.atual];
      const short = it.tipo === "short";
      const [l, a] = short ? [90, 160] : [192, 108];
      el.querySelector("[data-form]").innerHTML = `
        <div class="pub-cabeca">
          <div class="pub-mini ${short ? "em-pe" : ""}">${it.tem_video ? `<video controls preload="none" poster="${mini(it.video, l, a)}" src="${arq(it.video)}"></video>` : '<div class="sub">sem imagem</div>'}</div>
          <div class="pub-cabeca-campos">
            <div class="linha"><div class="pub-tipo">${short ? "SHORT" : "VÍDEO LONGO"} · ${esc(it.projeto)}</div><span class="espaco"></span>
              <button class="botao" data-tirar="${estado.atual}">${icone("fechar")} Não publicar este</button></div>
            <label class="rotulo-campo">Título <span class="conta" data-conta></span></label>
            <input class="campo grande" name="titulo" value="${esc(it.titulo)}">
            <div class="erro-linha escondida" data-grande></div>
            ${short ? "" : `<div class="linha"><button class="botao" data-sugestoes>${icone("ideia")} Sugestões de título e thumb</button></div>`}
            <label class="rotulo-campo">Data e hora (horário de Brasília)</label>
            <div class="linha"><input class="campo medio" name="horario" data-calendario autocomplete="off" value="${esc(it.horario)}"><span class="sub" data-dia>${esc(it.quando)}</span></div>
          </div></div>
        ${achadosDoRevisor(it)}
        <section class="conf" data-conferencia aria-label="Pronto para publicar?"></section>
        <label class="rotulo-campo">Descrição</label>
        <textarea class="campo" name="descricao" rows="${short ? 9 : 7}">${esc(it.descricao)}</textarea>
        <div class="duas-colunas"><div><label class="rotulo-campo">Tags (separadas por vírgula)</label><input class="campo" name="tags" value="${esc(it.tags)}"></div>
          <div><label class="rotulo-campo">Playlist (opcional)</label><input class="campo" name="playlist" value="${esc(it.playlist)}"></div></div>
        ${short ? "" : `<label class="rotulo-campo">Série (opcional: o próximo episódio já vem com o número e o dia certos)</label>
          <div class="linha pub-serie"><input class="campo" name="serie_nome" list="series-conhecidas" placeholder="Nome" value="${esc(it.serie.nome)}">
            <datalist id="series-conhecidas">${estado.rev.series.map((s) => `<option value="${esc(s)}">`).join("")}</datalist>
            <span class="sub">Episódio nº</span><input class="campo curto" name="serie_numero" value="${esc(String(it.serie.episodio))}">
            <span class="sub">Dia fixo</span><select class="campo" name="serie_dia">${estado.rev.dias.map((d) => `<option ${d === it.serie.dia ? "selected" : ""}>${esc(d)}</option>`).join("")}</select>
            <button class="botao" data-serie>Aplicar no título e na data</button></div>`}
        <div class="linha pub-thumb"><span class="sub">${short && !it.pode_thumb ? "Thumb: pelo Claude não dá para trocar a thumb de Short (fica um quadro do vídeo)." : `Thumb: ${esc(it.thumb || (short ? "o YouTube escolhe um quadro" : "um quadro do vídeo (thumb.png)"))}`}</span>
          ${short && !it.pode_thumb ? "" : '<button class="botao" data-thumb>Escolher thumb…</button>'}</div>${thumbNaRevisao(it)}
        ${it.relacionado ? `<div class="sub">${esc(it.relacionado)}</div>` : ""}
        ${it.avisos.length ? `<div class="aviso-amarelo">${it.avisos.map(esc).join("<br>")}</div>` : ""}`;
      contar();
      estado.painel = new ProntoParaPublicar(app, el.querySelector("[data-conferencia]"), { id: estado.rev.id, item: it.id }, (texto) => { it.motivo = texto; });
    };
    const contar = () => {
      const it = estado.rev.itens[estado.atual];
      const campo = el.querySelector("[name=titulo]");
      const nl = campo.value.length;
      const passou = nl > it.limite;
      const conta = el.querySelector("[data-conta]");
      conta.textContent = `${nl}/${it.limite}`;
      conta.classList.toggle("passou", passou);
      const g = el.querySelector("[data-grande]");
      g.classList.toggle("escondida", !passou);
      g.textContent = passou ? `O título passou ${nl - it.limite} letra(s) do limite do YouTube (${it.limite}). Encurte antes de confirmar.` : "";
    };
    const desenhar = () => { lista(); form(); el.querySelector("[data-pe]").textContent = estado.rev.itens.length > 1 ? "Clique num vídeo da lista para revisar cada um." : ""; };
    /** Tira um video desta revisao; o que e so um arquivo de serie (Completo, Top 10) tambem da para mandar para a Lixeira. */
    const tirar = async (k) => {
      const it = estado.rev.itens[k];
      if (!it || estado.enviando) return;
      const qual = await app.dialogo.escolher({ titulo: "Não publicar este vídeo?", texto: `“${it.titulo_lista}”\n\nTirar da lista: ele continua no PC e aparece de novo quando você clicar em Publicar.`
        + (it.pode_excluir ? "\nExcluir o vídeo: o arquivo vai para a Lixeira. Os outros vídeos do projeto ficam." : ""),
        opcoes: [{ valor: null, texto: "Cancelar" }, ...(it.pode_excluir ? [{ valor: "excluir", texto: "Excluir o vídeo", tipo: "perigo" }] : []),
          { valor: "tirar", texto: "Tirar da lista", tipo: "principal" }] });
      if (!qual || estado.enviando) return;
      guardar();
      if (qual === "excluir") el.querySelectorAll("video").forEach((v) => { v.pause(); v.removeAttribute("src"); v.load(); }); // (o Windows nao exclui arquivo aberto)
      const aberto = (estado.rev.itens[estado.atual] || {}).id;
      const r = await api("revisao_tirar", { id: estado.rev.id, item: it.id, campos: estado.campos, excluir: qual === "excluir" });
      if (!r) return form();
      app.avisar(r.texto, "ok");
      estado.rev = r.revisao;
      estado.campos = {};
      if (!estado.rev.itens.length) return this.fechar();
      const onde = estado.rev.itens.findIndex((x) => x.id === aberto);
      estado.atual = onde >= 0 ? onde : Math.min(k, estado.rev.itens.length - 1);
      this.fundo.querySelector(".janela-topo h2").textContent = nomeDaJanela();
      desenhar();
    };
    el.querySelector("[data-lista]").oncontextmenu = (e) => {
      const linha = e.target.closest(".pub-linha");
      if (!linha) return;
      e.preventDefault();
      const k = Number(linha.querySelector("[data-k]").dataset.k);
      abrirMenu(e.clientX, e.clientY, [{ texto: "Tirar ou excluir…", fazer: () => tirar(k) }]);
    };
    el.onclick = async (e) => {
      const fora = e.target.closest("[data-tirar]");
      if (fora) return tirar(Number(fora.dataset.tirar));
      const item = e.target.closest(".pub-item");
      if (item) { if (await mandar()) { estado.atual = Number(item.dataset.k); desenhar(); } return; }
      if (e.target.closest("[data-serie]")) { if (await mandar({ aplicar_serie: estado.rev.itens[estado.atual].id })) desenhar(); return; }
      if (e.target.closest("[data-thumb]")) {
        const r = await api("escolher_imagem");
        if (r && r.arquivos && r.arquivos[0]) { guardar(); estado.rev.itens[estado.atual].thumb = r.arquivos[0]; await mandar(); form(); conferir(); }
        return;
      }
      if (e.target.closest("[data-sugestoes]")) {
        if (await mandar()) this.sugestoesDaRevisao(estado.rev.id, estado.rev.itens[estado.atual].id, (rev2) => { guardar(); estado.rev = rev2; estado.campos = {}; desenhar(); conferir(); });
        return;
      }
      if (e.target.closest("[data-corrigir]")) {
        if (!(await mandar())) return;
        const r = await api("embalagem_corrigir", { id: estado.rev.id, item: estado.rev.itens[estado.atual].id });
        if (r) { estado.rev = r.revisao; desenhar(); }
        return;
      }
      if (e.target.closest("[data-cancelar]")) return this.fechar();
      if (e.target.closest("[data-ok]")) return confirmar();
    };
    el.oninput = (e) => { if (e.target.name === "titulo") contar(); };
    el.onchange = async (e) => {
      if (e.target.name === "horario") { if (await mandar()) { lista(); el.querySelector("[data-dia]").textContent = estado.rev.itens[estado.atual].quando; } }
      if (e.target.name === "serie_nome") {
        const r = await api("revisao_serie", { nome: e.target.value });
        if (r && r.serie && r.serie.episodio) { el.querySelector("[name=serie_numero]").value = r.serie.episodio; el.querySelector("[name=serie_dia]").value = r.serie.dia; }
      }
    };
    const confirmar = async (assim_mesmo = false) => {
      if (estado.enviando) return;
      guardar();
      estado.enviando = true;
      const b = el.querySelector("[data-ok]");
      b.disabled = true;
      b.innerHTML = '<span class="girando"></span> Preparando...';
      const r = await api("revisao_confirmar", { id: estado.rev.id, campos: estado.campos, assim_mesmo });
      estado.enviando = false;
      b.disabled = false;
      b.textContent = "Confirmar e publicar";
      if (!r) return;
      if (r.erros) return app.dialogo.mostrar({ titulo: "Antes de publicar, arrume:", lista: r.erros });
      if (r.perguntar) {
        const sim = await app.dialogo.confirmar({ titulo: "Publicar assim mesmo?", texto: r.perguntar.join("\n\n"), sim: "Publicar assim mesmo", nao: "Voltar e mudar", perigo: true });
        if (sim) return confirmar(true);
        if (await mandar()) desenhar();
        return;
      }
      estado.enviado = true;
      this._fecharJa();
      app.mostrarTela("publicacao");
      app.avisar(rev.direto ? "Enviando para o YouTube... Deixe o Studio aberto e acompanhe em Rodando agora." : "Montando os pacotes de publicação... (acompanhe em Rodando agora)", "info");
    };
    const conferir = () => api("conferir_medir", { id: rev.id }, { calado: true }).then(() => { if (estado.painel) estado.painel.carregar(); });
    conferir();
    desenhar();
  }

  // ==================================================================== REVISAR OS SHORTS (legenda, quem fala, som e montagem)
  async revisarShorts(nome, abrirN = null, abaInicial = "legenda") {
    const app = this.app;
    const lista = await api("shorts_do_projeto", { p: nome });
    if (!lista) return;
    if (!lista.shorts.length) return app.avisar("Este projeto ainda não tem Shorts gerados.", "aviso");
    const est = { shorts: lista.shorts, n: null, palavras: [], censurar: false, linhas: [], k: 0, desfazer: [], mudou: false, aba: "legenda", ligacoes: {}, pessoas: [], edicao: null, som: null, vozes: null, fazendo: {} };
    const el = this.abrir({ titulo: `Revisar os Shorts · ${nome}`, tamanho: "g",
      antesDeFechar: async () => !est.mudou || app.dialogo.confirmar({ titulo: "Fechar sem salvar?", texto: "Você mudou este Short e não salvou. Fechar e perder as mudanças?", sim: "Fechar sem salvar", perigo: true }),
      aoFechar: () => abas.parar(),
      tecla: (e) => {
        if (e.ctrlKey && e.key.toLowerCase() === "s") { e.preventDefault(); salvar(); }
        else if (e.ctrlKey && e.key.toLowerCase() === "z" && e.target.tagName !== "TEXTAREA") { e.preventDefault(); desfazer(); }
        else if (e.key === "Delete" && est.aba === "legenda" && !["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName)) { e.preventDefault(); excluirLinha(); }
        else if (e.key === " " && !["INPUT", "TEXTAREA"].includes(e.target.tagName)) { e.preventDefault(); const v = el.querySelector("video"); if (v) v.paused ? v.play() : v.pause(); }
      } });
    el.innerHTML = `<div class="rev">
      <aside class="rev-shorts" data-shorts></aside>
      <section class="rev-video"><div class="rev-tela"><video data-video controls preload="auto"></video><div class="rev-fazendo escondida" data-fazendo><span class="girando"></span><span>Renderizando este Short.<br>O vídeo novo aparece aqui sozinho.</span></div></div>
        <div class="rev-novo escondida" data-novo><div><small>Este vídeo ainda é o de antes. No novo, a legenda nesta hora:</small><strong data-fala></strong></div><button class="botao principal" data-b="renderizar">Salvar e renderizar</button></div>
        <div class="rev-video-info sub" data-info></div></section>
      <section class="rev-legenda">
        <div class="bloco-topo"><div class="abas" role="tablist"><button class="aba ativa" role="tab" data-aba="legenda">Legenda</button><button class="aba" role="tab" data-aba="quem">Quem fala</button><button class="aba" role="tab" data-aba="som">Som</button><button class="aba" role="tab" data-aba="montagem">Montagem</button></div><span class="sub" data-estado></span></div>
        <div class="rev-montagem escondida" data-montagem></div>
        <div class="rev-montagem escondida" data-quem></div>
        <div class="rev-montagem escondida" data-aba-som></div>
        <div class="rev-linhas" data-linhas></div>
        <div class="rev-editar" data-editar>
          <textarea class="campo" rows="2" data-caixa placeholder="Clique numa fala para editar. Enter salva a linha."></textarea>
          <div class="rev-palavras" data-palavras></div>
          <div class="linha"><span class="sub">Quem fala</span><select class="campo medio" data-quem-linha aria-label="Quem fala nesta linha"></select><button class="botao" data-ouvir-fala title="Ouvir só esta fala, da live">${icone("tocar")} Ouvir a fala</button></div>
          <div class="linha rev-tempos"><span class="sub">Início</span><input class="campo curto" data-ini><span class="sub">Fim</span><input class="campo curto" data-fim>
            <span class="espaco"></span><button class="botao" data-op="inserir">${icone("mais")} Linha depois</button><button class="botao perigo-leve" data-op="excluir" title="Tira esta fala da legenda (Delete). Ctrl+Z desfaz">${icone("lixo")} Excluir linha</button></div>
          <label class="opcao"><input type="checkbox" data-censura><span>Censurar as palavras da lista (censura.txt)</span></label>
        </div>
      </section></div>
      <footer class="janela-pe"><button class="botao" data-b="desfazer">${icone("de_novo")} Desfazer</button><button class="botao" data-b="mais">Mais opções</button>
        <span class="espaco"></span>${lista.tem_escolha ? `<button class="botao" data-b="trocar">${icone("comparar")} Trocar por outro trecho</button>` : ""}<button class="botao" data-b="ajustar">${icone("cortes")} Ajustar o corte</button><button class="botao" data-b="renderizar">${icone("de_novo")} Renderizar de novo</button>
        <button class="botao" data-b="publicar">${icone("enviar")} Publicar este Short</button><button class="botao principal" data-b="salvar">${icone("feito")} Salvar (Ctrl+S)</button></footer>`;
    const video = el.querySelector("[data-video]");
    const short = () => est.shorts.find((s) => s.n === est.n);
    const desenharShorts = () => {
      el.querySelector("[data-shorts]").innerHTML = est.shorts.map((s) => `<button class="rev-short ${s.n === est.n ? "escolhido" : ""}" data-n="${s.n}">
        <div class="rev-short-mini">${s.existe ? `<img loading="lazy" src="${mini(s.video, 90, 160)}" alt="">` : ""}</div>
        <div class="rev-short-textos"><strong>${s.nota != null ? `<span class="nota">${s.nota}</span>` : ""}${esc(s.arquivo)}</strong>
          <small>${s.duracao ? `${s.duracao} s` : ""}${s.agendado ? ` · agendado ${esc(s.agendado)}` : ""}${s.editado ? " · editado" : ""}${s.mudou ? " · <b>renderizar de novo</b>" : ""}</small></div></button>`).join("");
    };
    const desenharLinhas = (rolar = true) => {
      const caixa = el.querySelector("[data-linhas]");
      if (!est.palavras.length) {
        caixa.innerHTML = '<div class="aviso-amarelo">Esse Short foi gerado numa versão antiga e não tem a legenda guardada. Clique em “Renderizar de novo” uma vez; depois dá para revisar.</div>';
      } else {
        caixa.innerHTML = est.linhas.map((l, k) => `<div class="rev-linha ${k === est.k ? "escolhida" : ""} ${l.incerta ? "incerta" : l.erro ? "erro" : ""}" data-k="${k}">
          <span class="mono">${esc(l.inicio)}</span><span class="mono">${esc(l.fim)}</span>
          <span class="quem" style="--cor:${esc(l.cor || "#ededed")}">${esc(l.quem)}</span><span class="texto">${esc(l.mostra)}</span></div>`).join("");
      }
      const inc = est.linhas.filter((l) => l.incerta).length;
      const err = est.linhas.filter((l) => l.erro).length;
      el.querySelector("[data-estado]").textContent = [`${est.linhas.length} falas`, inc ? `${inc} incerta${inc > 1 ? "s" : ""}` : "", err ? `${err} com possível erro` : "", est.mudou ? "não salvo" : ""].filter(Boolean).join(" · ");
      el.querySelector("[data-estado]").classList.toggle("aviso", est.mudou);
      el.querySelector("[data-censura]").checked = est.censurar;
      const l = est.linhas[est.k];
      el.querySelector("[data-caixa]").value = l ? l.texto : "";
      el.querySelector("[data-ini]").value = l ? l.inicio : "";
      el.querySelector("[data-fim]").value = l ? l.fim : "";
      el.querySelector("[data-palavras]").innerHTML = l ? l.palavras.map((w, j) => `<button class="palavra ${w.cx ? "censurada" : ""}" data-j="${j}" title="Clique para censurar ou tirar a censura. Botão direito: censurar em todos os Shorts">${esc(w.p)}</button>`).join("") : "";
      const quem = el.querySelector("[data-quem-linha]");
      quem.disabled = !l;
      quem.innerHTML = l ? `${l.tem_voz ? `<option value="">${l.pela_voz ? `${esc(l.quem)} (pela voz)` : "Quem a voz diz"}</option>` : ""}${est.pessoas.map((p) => `<option value="${esc(p)}" ${!l.pela_voz && p === l.quem ? "selected" : ""}>${esc(p)}</option>`).join("")}` : "";
      if (rolar) { const sel = el.querySelector(".rev-linha.escolhida"); if (sel) sel.scrollIntoView({ block: "nearest" }); }
      desenharNovo();
    };
    // a legenda fica gravada dentro do video: ate renderizar de novo, esta faixa diz o que o video novo vai mostrar nesta hora
    const desenharNovo = () => {
      const s = short(), rodando = !!est.fazendo[est.n], t = video.currentTime || 0;
      el.querySelector("[data-fazendo]").classList.toggle("escondida", !rodando);
      el.querySelector("[data-novo]").classList.toggle("escondida", rodando || !s || !s.existe || !(est.mudou || s.mudou));
      const l = est.linhas.find((x) => t >= x.t && t < x.t + (x.f - x.i) + 0.05);
      el.querySelector("[data-fala]").textContent = l ? l.mostra : "(sem legenda)";
    };
    const mostrarVideo = () => {
      const s = short();
      if (s && s.existe && !est.fazendo[s.n]) video.src = arq(s.video);
      else { video.removeAttribute("src"); video.load(); } // renderizando: solta o arquivo (o Windows nao troca um video aberto)
      desenharNovo();
    };
    const renderizar = async (qual = "renderizar") => {
      const n = est.n;
      if (est.fazendo[n]) return app.avisar("Este Short já está sendo renderizado.");
      if (est.mudou && !(await salvar(false))) return;
      est.fazendo[n] = true;
      mostrarVideo();
      const r = await api(qual, { p: nome, n });
      if (!r) { delete est.fazendo[n]; return mostrarVideo(); }
      app.avisar("Renderizando este Short (só ele).", "info");
      app.tarefas.seguir(r.tarefa, (tar) => {
        delete est.fazendo[n];
        if (!el.isConnected) return false; // a janela ja fechou: fica o aviso de sempre
        api("shorts_do_projeto", { p: nome }, { calado: true }).then((l) => {
          if (l && l.shorts.length) est.shorts = l.shorts;
          desenharShorts();
          if (est.n === n) { mostrarVideo(); if (est.aba === "montagem") abrirMontagem(); }
        });
        if (tar.situacao !== "ok") return false;
        app.avisar(`Short ${n} renderizado de novo: é este que está na tela.`, "ok");
        return true;
      });
    };
    const excluirLinha = () => { if (est.linhas[est.k]) mudar("excluir", null); };
    const receber = (r, k) => {
      est.palavras = r.palavras; est.censurar = r.censurar; est.linhas = r.linhas; est.ligacoes = r.ligacoes || {};
      est.k = Math.max(0, Math.min(k != null ? k : r.k != null ? r.k : est.k, est.linhas.length - 1));
      desenharLinhas();
    };
    const abrirShort = async (n) => {
      if (est.mudou && !(await app.dialogo.confirmar({ titulo: "Revisar legendas", texto: "Você mudou este Short e não salvou.\nTrocar de Short e perder as mudanças?", sim: "Trocar", perigo: true }))) return;
      const r = await api("legenda_abrir", { p: nome, n });
      if (!r) return;
      abas.parar();
      Object.assign(est, { n, desfazer: [], mudou: false, inicio: r.trecho[0], pessoas: r.pessoas, edicao: null, som: null, vozes: null });
      receber(r, 0);
      desenharShorts();
      if (est.aba === "montagem") abrirMontagem();
      else if (est.aba !== "legenda") { abas.desenhar(); abas.abrir(); }
      const s = short();
      mostrarVideo();
      el.querySelector("[data-info]").textContent = s ? [s.nota != null ? `nota ${s.nota} de ${s.nota_de}` : "", s.clima ? `clima: ${s.clima}` : "", s.motivo ? `por que prende: ${s.motivo}` : ""].filter(Boolean).join(" · ") : "";
    };
    // a aba Montagem: cada mudanca e gravada na hora; o Short sai com ela ao renderizar de novo
    const desenharMontagem = () => {
      const caixa = el.querySelector("[data-montagem]"), m = est.montagem;
      if (!m) { caixa.innerHTML = '<span class="girando"></span>'; return; }
      const d = m.plano;
      if (!d) { caixa.innerHTML = `<div class="aviso-amarelo">${esc(m.motivo)}</div>${m.refazer ? '<button class="botao" data-refazer>Refazer com a montagem nova</button>' : ""}`; return; }
      const chave = (ligado, dados, rotulo) => `<label class="interruptor" title="${esc(rotulo)}"><input type="checkbox" ${ligado ? "checked" : ""} ${dados} aria-label="${esc(rotulo)}"><span class="trilho"><span class="bolinha"></span></span></label>`;
      const escolha = (campo, valor, opcoes) => `<div class="abas">${opcoes.map(([v, t]) => `<button class="aba ${v === valor ? "ativa" : ""}" data-montar="${campo}" data-valor="${v}" aria-pressed="${v === valor}">${t}</button>`).join("")}</div>`;
      const usado = { inscreva: "este sai com o INSCREVA-SE", seco: "este acaba seco, logo depois da reação" }[d.final.usado];
      caixa.innerHTML = `${d.avisos.map((a) => `<div class="aviso-amarelo">${esc(a)}</div>`).join("")}
        <div class="mont-parte"><h3>Texto do começo</h3><input class="campo" data-montar-texto maxlength="60" value="${esc(d.texto_tela.ligado ? d.texto_tela.texto : "")}" placeholder="3 a 7 palavras. Vazio = sem texto" aria-label="Texto do começo"></div>
        <div class="mont-parte"><h3>O que aparece</h3>${escolha("enquadramento", d.enquadramento.valor, [["", "O Studio decide"], ["reacao", "Câmera e jogo"], ["jogo", "Só o jogo"]])}<small>${esc(d.enquadramento.por_que)}</small></div>
        <div class="mont-parte linha-chave"><div><h3>Gancho</h3><small>${esc(d.abertura.tem ? `${String(d.abertura.segundos).replace(".", ",")} s: ${d.abertura.por_que}` : d.abertura.por_que)}</small></div>${d.abertura.tem ? chave(d.abertura.ligada, "data-montar-gancho", "Usar o gancho") : ""}</div>
        <div class="mont-parte"><h3>Efeitos de vídeo</h3>${d.efeitos.map((x, k) => `<div class="linha-chave"><button class="mont-tempo mono" data-ir="${x.segundo}" title="Ver no vídeo">${tempoTxt(x.segundo, true)}</button><div><strong>${esc(x.nome)}</strong><small>${esc(x.por_que)}</small></div>${chave(x.ligado, `data-montar-efeito="${k}"`, `Usar ${x.nome}`)}</div>`).join("") || "<small>Nenhum neste Short.</small>"}</div>
        <div class="mont-parte"><h3>Final</h3>${escolha("final", d.final.valor, [["alternar", "Alternar"], ["inscreva", "INSCREVA-SE"], ["seco", "Seco"]])}<small>${esc(usado)}</small></div>
        <small>O Short fica com ${String(d.duracao).replace(".", ",")} s. As mudanças entram quando você renderizar de novo.</small>`;
    };
    const abrirMontagem = async () => {
      const n = est.n;
      est.montagem = null; desenharMontagem();
      const r = await api("montagem_abrir", { p: nome, n });
      if (r && est.n === n) { est.montagem = r; desenharMontagem(); }
    };
    const mudarMontagem = async (mudancas) => {
      const n = est.n, r = await api("montagem_mudar", { p: nome, n, mudancas });
      if (est.n !== n) return;
      if (r) { est.montagem = r; const s = short(); if (s) { s.mudou = s.existe; s.editado = s.editado || r.plano.mudou; } desenharShorts(); }
      desenharNovo();
      desenharMontagem(); // recusado: volta ao que estava
    };
    const mostrarAba = (aba) => {
      est.aba = aba;
      el.querySelectorAll("[data-aba]").forEach((b) => { b.classList.toggle("ativa", b.dataset.aba === aba); b.setAttribute("aria-selected", b.dataset.aba === aba); });
      for (const [q, dela] of [["[data-montagem]", "montagem"], ["[data-quem]", "quem"], ["[data-aba-som]", "som"], ["[data-linhas]", "legenda"], ["[data-editar]", "legenda"], ["[data-estado]", "legenda"]])
        el.querySelector(q).classList.toggle("escondida", aba !== dela);
      for (const q of ["desfazer", "salvar"]) el.querySelector(`[data-b="${q}"]`).classList.toggle("escondida", aba === "montagem");
      abas.parar();
      if (aba === "montagem") abrirMontagem();
      else if (aba !== "legenda" && est.n != null) { abas.desenhar(); abas.abrir(); }
    };
    const foto = () => ({ palavras: est.palavras, censurar: est.censurar, k: est.k, ligacoes: est.ligacoes, edicao: est.edicao });
    const mexeu = (antes) => { est.desfazer.push(antes); est.mudou = true; };
    const mudar = async (op, valor, k = est.k) => {
      const antes = foto();
      const r = await api("legenda_mudar", { p: nome, n: est.n, palavras: est.palavras, censurar: est.censurar, ligacoes: est.ligacoes, op, k, valor });
      if (!r) { desenharLinhas(false); return false; }
      mexeu(antes);
      receber(r);
      return true;
    };
    const desfazer = async () => {
      const antes = est.desfazer.pop();
      if (!antes) return app.avisar("Nada para desfazer.");
      const r = await api("legenda_mudar", { p: nome, n: est.n, palavras: antes.palavras, censurar: antes.censurar, ligacoes: antes.ligacoes, op: "censura_lista", k: 0, valor: antes.censurar });
      if (r) { est.mudou = est.desfazer.length > 0; est.edicao = antes.edicao; receber(r, antes.k); if (["quem", "som"].includes(est.aba)) abas.abrir(); }
    };
    const abas = this.abasDeSom({ est, el, nome, mexeu, foto, aplicar: mudar });
    const aplicarCaixa = async () => {
      const l = est.linhas[est.k];
      const novo = el.querySelector("[data-caixa]").value.split(/\s+/).filter(Boolean).join(" ");
      if (l && novo !== l.texto) return mudar("texto", novo);
      return true;
    };
    const salvar = async (oferecer = true) => {
      if (est.n == null) return false;
      await aplicarCaixa();
      const r = await api("legenda_salvar", { p: nome, n: est.n, palavras: est.palavras, censurar: est.censurar, ligacoes: est.ligacoes, edicao: est.edicao });
      if (!r) return false;
      est.mudou = false; est.desfazer = [];
      const s = short(); if (s) { s.editado = true; s.mudou = s.existe; }
      desenharShorts(); desenharLinhas(false);
      if (oferecer) app.avisos.mostrar("Salvo. O vídeo só muda depois de renderizar de novo.", "ok", [{ texto: "Renderizar agora", fazer: () => renderizar() }], 12);
      if (r.correcoes && r.correcoes.length) {
        const ok = await app.dialogo.confirmar({ titulo: "Correções automáticas", sim: "Gravar no correcoes.txt", nao: "Agora não",
          texto: "Você corrigiu estas palavras à mão. Quer gravar no correcoes.txt, para o erro não se repetir nos próximos vídeos?",
          lista: r.correcoes.map(([a, b]) => `${a}  →  ${b}`) });
        if (ok) { const g = await api("legenda_correcoes", { pares: r.correcoes }); if (g) app.avisar(`${g.n} correção(ões) gravada(s).`, "ok"); }
      }
      return true;
    };
    /** Sai para outra janela (ajustar o corte, pessoas) e volta para este Short e esta aba. */
    const irEVoltar = async (abrir) => {
      if (est.mudou && !(await salvar())) return;
      const { n, aba } = est;
      abrir(n, () => this.revisarShorts(nome, n, aba));
    };
    const excluirShort = async () => {
      const n = est.n, r = await api("short_excluir", { p: nome, n });
      if (!r || !(await app.dialogo.confirmar({ titulo: "Excluir este Short?", sim: "Excluir", perigo: true,
        texto: `${r.arquivo} vai para a Lixeira do Windows e o corte não é gerado de novo.${r.aviso_fila ? `\n\n${r.aviso_fila}` : ""}` }))) return;
      const video = el.querySelector("video"); // o Windows nao apaga um video que esta aberto
      video.removeAttribute("src"); video.load();
      const f = await api("short_excluir", { p: nome, n, fazer: true });
      if (!f) { const s = short(); if (s && s.existe) video.src = arq(s.video); return; }
      app.avisar(f.texto, "ok");
      est.mudou = false;
      est.shorts = est.shorts.filter((x) => x.n !== n);
      if (est.shorts.length) abrirShort(est.shorts[0].n); else this.fechar();
    };
    const voltarAoOriginal = async () => {
      if (!(await app.dialogo.confirmar({ titulo: "Voltar ao original", texto: "A legenda volta a ser a que saiu da geração (o que você mudou nela some quando salvar).", sim: "Voltar ao original" }))) return;
      const antes = foto(), r = await api("legenda_original", { p: nome, n: est.n, ligacoes: est.ligacoes });
      if (r) { mexeu(antes); receber(r, 0); }
    };
    el.onclick = async (e) => {
      if (await abas.clique(e)) return;
      const s = e.target.closest(".rev-short");
      if (s) return abrirShort(Number(s.dataset.n));
      const aba = e.target.closest("[data-aba]");
      if (aba) return mostrarAba(aba.dataset.aba);
      const montar = e.target.closest("[data-montar]");
      if (montar) return mudarMontagem({ [montar.dataset.montar]: montar.dataset.valor });
      if (e.target.closest("[data-refazer]")) {
        return renderizar("renderizar_do_zero");
      }
      const ir = e.target.closest("[data-ir]");
      if (ir) { if (video.src) video.currentTime = Math.max(0, Number(ir.dataset.ir) - 0.5); return; }
      const linha = e.target.closest(".rev-linha");
      if (linha) {
        await aplicarCaixa();
        est.k = Number(linha.dataset.k);
        desenharLinhas(false);
        const l = est.linhas[est.k];
        if (l && video.src) video.currentTime = Math.max(0, l.t);
        return;
      }
      const pal = e.target.closest(".palavra");
      if (pal) return mudar("censurar", Number(pal.dataset.j));
      const op = e.target.closest("[data-op]");
      if (op) return op.dataset.op === "excluir" ? excluirLinha() : mudar(op.dataset.op, null);
      const b = e.target.closest("[data-b]");
      if (!b) return;
      if (b.dataset.b === "salvar") salvar();
      else if (b.dataset.b === "desfazer") desfazer();
      else if (b.dataset.b === "pessoas") irEVoltar((n, voltar) => this.pessoas(voltar));
      else if (b.dataset.b === "ajustar") irEVoltar((n, voltar) => this.ajustarCorte(nome, n, voltar));
      else if (b.dataset.b === "mais") {
        const q = b.getBoundingClientRect();
        abrirMenu(q.left, q.top - 8, [{ texto: "Voltar a legenda ao original", fazer: voltarAoOriginal }, null, { texto: "Excluir este Short…", fazer: excluirShort }]);
      } else if (b.dataset.b === "renderizar") renderizar();
      else if (b.dataset.b === "trocar") {
        const s = short();
        if (s && s.agendado) return app.avisar("Este Short já está agendado ou no ar: não dá para trocar.", "aviso");
        if (est.mudou && !(await app.dialogo.confirmar({ titulo: "Trocar por outro trecho", texto: "Você mudou a legenda e não salvou. Sair e perder as mudanças?", sim: "Sair sem salvar", perigo: true }))) return;
        this.escolhaDosShorts(nome, est.n);
      } else if (b.dataset.b === "publicar") {
        if (est.mudou && !(await salvar())) return;
        this.publicarDe(api("publicar", { p: nome, numeros: [est.n] }));
      }
    };
    el.querySelector("[data-caixa]").onkeydown = async (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        await aplicarCaixa();
        if (est.k + 1 < est.linhas.length) { est.k += 1; desenharLinhas(); }
      }
    };
    el.querySelector("[data-caixa]").onblur = () => aplicarCaixa();
    el.querySelector("[data-ini]").onchange = (e) => mudar("inicio", e.target.value);
    el.querySelector("[data-fim]").onchange = (e) => mudar("fim", e.target.value);
    el.querySelector("[data-censura]").onchange = (e) => mudar("censura_lista", e.target.checked);
    el.querySelector("[data-quem-linha]").onchange = (e) => mudar("quem", e.target.value);
    el.querySelector("[data-quem]").onchange = el.querySelector("[data-aba-som]").onchange = (e) => abas.mudou(e);
    el.querySelector("[data-aba-som]").oninput = (e) => abas.arrastou(e);
    el.querySelector("[data-palavras]").oncontextmenu = (e) => {
      const p = e.target.closest(".palavra");
      if (!p) return;
      e.preventDefault();
      e.stopPropagation();
      abrirMenu(e.clientX, e.clientY, [{ texto: "Censurar só aqui", fazer: () => mudar("censurar", Number(p.dataset.j)) }, { texto: `Censurar “${p.textContent}” em todos os Shorts`, fazer: () => mudar("censurar_sempre", Number(p.dataset.j)) }]);
    };
    el.querySelector("[data-montagem]").onchange = (e) => {
      const x = e.target.dataset;
      if ("montarTexto" in x) mudarMontagem({ texto_tela: e.target.value });
      else if ("montarGancho" in x) mudarMontagem({ abertura: e.target.checked });
      else if (x.montarEfeito) mudarMontagem({ efeito: { id: est.montagem.plano.efeitos[Number(x.montarEfeito)].id, ligado: e.target.checked } });
    };
    // tocando, a fala da vez fica destacada (os tempos da legenda sao da live: o Short comeca no inicio do corte)
    video.ontimeupdate = () => {
      desenharNovo();
      if (!est.linhas.length) return;
      const t = video.currentTime;
      const k = est.linhas.findIndex((l, i) => t >= l.t && (i + 1 >= est.linhas.length || t < est.linhas[i + 1].t));
      el.querySelectorAll(".rev-linha.tocando").forEach((x) => x.classList.remove("tocando"));
      const x = el.querySelector(`.rev-linha[data-k="${k}"]`);
      if (x) x.classList.add("tocando");
    };
    desenharShorts();
    await abrirShort(est.shorts.some((s) => s.n === abrirN) ? abrirN : est.shorts[0].n);
    if (abaInicial !== "legenda") mostrarAba(abaInicial);
  }

  // ==================================================================== JUNTAR PARTES
  async juntar(partes) {
    const app = this.app;
    const est = { partes: [...partes], nome: "", transcrever: true };
    const el = this.abrir({ titulo: "Juntar vídeos", sub: "Junta as partes de uma live num vídeo só. Arraste para acertar a ordem (ou use ↑ ↓).", tamanho: "m" });
    el.innerHTML = `<div class="juntar">
      <div class="juntar-lista" data-lista></div>
      <div class="linha"><button class="botao" data-b="adicionar">${icone("mais")} Adicionar vídeos</button><button class="botao" data-b="pasta">${icone("pasta")} Adicionar uma pasta inteira</button><button class="botao fantasma" data-b="limpar">Limpar a lista</button></div>
      <label class="rotulo-campo">Nome do vídeo final</label><input class="campo" data-nome>
      <div class="juntar-resumo" data-resumo></div><div class="sub" data-modo></div>
      <label class="opcao"><input type="checkbox" data-transcrever checked><span>Depois de juntar, transcrever e analisar (para Vídeos longos)</span></label></div>
      <footer class="janela-pe"><span class="espaco"></span><button class="botao" data-b="cancelar">Cancelar</button><button class="botao principal" data-b="juntar">${icone("juntar")} Juntar</button></footer>`;
    let arrastando = null;
    const medir = async (ordenar) => {
      el.querySelector("[data-resumo]").innerHTML = est.partes.length ? '<span class="girando"></span> medindo a duração...' : "";
      const r = await api("juntar_medir", { partes: est.partes }, { calado: true });
      if (!r) return;
      if (ordenar) est.partes = r.ordem_sugerida;
      if (!est.nome && r.nome) { est.nome = r.nome; el.querySelector("[data-nome]").value = r.nome; }
      const por = Object.fromEntries(r.partes.map((x) => [x.caminho, x]));
      el.querySelector("[data-lista]").innerHTML = est.partes.map((c, k) => `<div class="juntar-parte" draggable="true" data-k="${k}">
        <span class="alca">≡</span><span class="num">${k + 1}</span><img loading="lazy" src="${mini(c, 96, 54)}" alt="">
        <div class="juntar-textos"><strong>${esc((por[c] || {}).nome || c.split(/[\\/]/).pop())}</strong><small>${esc((por[c] || {}).detalhe || "")}</small></div>
        <button class="botao fantasma icone" data-mover="-1" data-k="${k}" title="Subir" aria-label="Subir a parte ${k + 1}">${icone("subir")}</button>
        <button class="botao fantasma icone" data-mover="1" data-k="${k}" title="Descer" aria-label="Descer a parte ${k + 1}">${icone("descer")}</button>
        <button class="botao fantasma icone" data-tirar="${k}" title="Tirar da lista" aria-label="Tirar a parte ${k + 1} da lista">${icone("fechar")}</button></div>`).join("")
        || '<div class="nada" style="padding:16px">Adicione as partes da live (2 ou mais vídeos).</div>';
      el.querySelector("[data-resumo]").textContent = r.resumo;
      el.querySelector("[data-modo]").textContent = r.modo;
      el.querySelector("[data-modo]").classList.toggle("aviso", r.lento);
    };
    el.onclick = async (e) => {
      const m = e.target.closest("[data-mover]");
      if (m) { const k = Number(m.dataset.k), para = k + Number(m.dataset.mover); if (para >= 0 && para < est.partes.length) { const [x] = est.partes.splice(k, 1); est.partes.splice(para, 0, x); medir(false); } return; }
      const t = e.target.closest("[data-tirar]");
      if (t) { est.partes.splice(Number(t.dataset.tirar), 1); return medir(false); }
      const b = e.target.closest("[data-b]");
      if (!b) return;
      if (b.dataset.b === "adicionar") {
        const r = await api("escolher_videos");
        if (r && r.videos.length) { est.partes = [...est.partes, ...r.videos.filter((v) => !est.partes.includes(v))]; medir(true); }
      } else if (b.dataset.b === "pasta") {
        const r = await api("escolher_pasta");
        if (r && r.videos.length) { est.partes = [...est.partes, ...r.videos.filter((v) => !est.partes.includes(v))]; medir(true); }
      } else if (b.dataset.b === "limpar") { est.partes = []; medir(false); }
      else if (b.dataset.b === "cancelar") this.fechar();
      else if (b.dataset.b === "juntar") {
        const r = await api("juntar", { partes: est.partes, nome: el.querySelector("[data-nome]").value, transcrever: el.querySelector("[data-transcrever]").checked });
        if (r) { this._fecharJa(); app.avisar(`Juntando ${est.partes.length} partes. Acompanhe em Rodando agora.`); }
      }
    };
    el.ondragstart = (e) => { const x = e.target.closest(".juntar-parte"); if (x) { arrastando = Number(x.dataset.k); x.classList.add("arrastando"); } };
    el.ondragover = (e) => { if (arrastando != null) e.preventDefault(); };
    el.ondrop = (e) => {
      const x = e.target.closest(".juntar-parte");
      if (arrastando == null || !x) return;
      e.preventDefault();
      const para = Number(x.dataset.k);
      const [v] = est.partes.splice(arrastando, 1);
      est.partes.splice(para, 0, v);
      arrastando = null;
      medir(false);
    };
    medir(true);
  }

  // ==================================================================== EXCLUIR
  async excluir(nome, tela) {
    const app = this.app;
    const r = await api("excluir_opcoes", { p: nome, tela });
    if (!r) return;
    const el = this.abrir({ titulo: `Excluir ${nome}?`, sub: "Tudo vai para a Lixeira do Windows: dá para restaurar depois.", tamanho: "p" });
    const primeira = r.opcoes.find((o) => !o.vazio) || r.opcoes[0];
    el.innerHTML = `<div class="excluir">${r.opcoes.map((o) => `<label class="opcao opcao-grande ${o.vazio ? "desligada" : ""}">
        <input type="radio" name="modo" value="${o.modo}" ${o === primeira ? "checked" : ""} ${o.vazio ? "disabled" : ""}>
        <span><strong>${esc(o.nome)}</strong> <span class="sub">(${esc(o.tamanho)})</span><small class="${o.perigo ? "perigo-texto" : ""}">${esc(o.texto)}</small></span></label>`).join("")}
      <div class="aviso-amarelo escondida" data-fila></div><div data-total></div></div>
      <footer class="janela-pe"><span class="espaco"></span><button class="botao" data-b="cancelar">Cancelar</button><button class="botao perigo" data-b="ok">${icone("lixo")} Mandar para a Lixeira</button></footer>`;
    const mostrar = () => {
      const o = r.opcoes.find((x) => x.modo === (el.querySelector("[name=modo]:checked") || {}).value) || primeira;
      el.querySelector("[data-total]").textContent = o.vazio ? "Não tem nada para excluir com essa opção." : `Vai liberar ${o.tamanho} no disco.` + (o.pacotes ? ` Também vão ${o.pacotes} pacote(s) de publicação de vídeos daqui que já estão no ar (pasta publicar).` : "");
      el.querySelector("[data-fila]").textContent = o.fila;
      el.querySelector("[data-fila]").classList.toggle("escondida", !o.fila);
      el.querySelector('[data-b="ok"]').disabled = o.vazio;
      return o;
    };
    el.onchange = mostrar;
    el.onclick = async (e) => {
      const b = e.target.closest("[data-b]");
      if (!b) return;
      if (b.dataset.b === "cancelar") return this.fechar();
      const o = mostrar();
      if (o.modo === "tudo" && !(await app.dialogo.confirmar({ titulo: "Excluir o vídeo original", perigo: true, sim: "Excluir também o original",
        texto: "Tem certeza? O vídeo original da live também vai para a Lixeira.\n\nEle ainda dá para restaurar pela Lixeira, mas só até ela ser esvaziada." }))) return;
      b.disabled = true;
      const x = await api("excluir", { p: nome, modo: o.modo });
      b.disabled = false;
      if (x) { this._fecharJa(); app.avisar(x.texto, "ok"); }
    };
    mostrar();
  }

  // ==================================================================== VIDEO RELACIONADO DOS SHORTS
  /** Os Shorts do YouTube sem o "Video relacionado". Nada muda la sem voce marcar o Short e confirmar. */
  async relacionados(tela) {
    const app = this.app;
    const el = this.abrir({ titulo: "Vídeo relacionado dos Shorts", tamanho: "g",
      sub: "É o link clicável que leva do Short para o vídeo longo (o link escrito na descrição não abre). O YouTube só aceita vídeo que já está no ar.",
      aoFechar: () => { tela.relacionadosEm = 0; } });
    el.innerHTML = `<div class="relacionados"><div class="nada"><span class="girando"></span> Procurando os Shorts...</div></div>
      <footer class="janela-pe"><button class="botao" data-b="marcar"></button><span class="espaco"></span>
        <button class="botao" data-b="relacionado_dispensar" title="Tira da lista os Shorts marcados">Não precisa</button>
        <button class="botao" data-b="relacionado_feito" title="Você já escolheu o vídeo no YouTube Studio">Já está ligado</button>
        <button class="botao principal" data-b="relacionado_pedir"></button></footer>`;
    const corpo = el.querySelector(".relacionados");
    const botao = (nome) => el.querySelector(`[data-b="${nome}"]`);
    let itens = [];
    let marcados = new Set();
    const podem = (lista) => lista.filter((i) => i.pode && !i.pedido);
    const contar = () => {
      const sel = itens.filter((i) => marcados.has(i.chave));
      const n = sel.filter((i) => i.pode).length;
      const livres = podem(itens).length;
      botao("marcar").textContent = `Marcar os que já dá (${livres})`;
      botao("marcar").disabled = !livres;
      botao("relacionado_pedir").textContent = n ? `Pedir ao Claude (${n})` : "Pedir ao Claude";
      botao("relacionado_pedir").disabled = !n;
      botao("relacionado_feito").disabled = botao("relacionado_dispensar").disabled = !sel.length;
      corpo.querySelectorAll("tr[data-k]").forEach((tr) => {
        const sim = marcados.has(itens[tr.dataset.k].chave);
        tr.classList.toggle("sel", sim);
        tr.querySelector("input").checked = sim;
      });
    };
    const ler = async () => {
      const r = await api("relacionados");
      if (!r || !el.isConnected) return;
      itens = r.itens;
      marcados = new Set([...marcados].filter((c) => itens.some((i) => i.chave === c)));
      corpo.innerHTML = itens.length ? `<table class="tabela"><thead><tr><th></th><th>Quando (Brasília)</th><th>Short</th><th>Vai levar para</th><th>Situação</th></tr></thead><tbody>
        ${itens.map((i, k) => `<tr data-k="${k}"><td><input type="checkbox" aria-label="${esc(i.titulo)}"></td><td class="mono">${esc(i.quando)}</td>
          <td class="titulo" title="${esc(i.titulo)}">${esc(i.titulo)}</td>
          <td>${i.alvo ? `<a href="#" data-link="${esc(i.alvo)}">${esc(i.alvo_titulo || i.alvo.replace("https://", ""))}</a>` : ""} <button class="botao pequeno" data-alvo>${i.alvo ? "Trocar" : "Escolher o vídeo"}</button></td>
          <td class="${i.erro ? "erro-linha" : i.pode ? "" : "sub"}">${esc(i.situacao)}</td></tr>`).join("")}</tbody></table>`
        : '<div class="vazio-tabela">Todos os Shorts que o Studio conhece já têm o vídeo relacionado.</div>';
      contar();
    };
    corpo.onclick = async (e) => {
      const link = e.target.closest("a[data-link]");
      if (link) { e.preventDefault(); window.open(link.dataset.link, "_blank"); return; }
      const tr = e.target.closest("tr[data-k]");
      if (!tr) return;
      const i = itens[tr.dataset.k];
      if (e.target.closest("[data-alvo]")) {
        const novo = await app.dialogo.perguntar({ titulo: "Escolher o vídeo", valor: i.alvo, dica: "https://youtu.be/...", texto: `Link do vídeo do canal para onde o Short “${i.titulo}” deve levar:` });
        if (novo && (await api("relacionado_alvo", { chaves: [i.chave], link: novo }))) ler();
        return;
      }
      marcados.has(i.chave) ? marcados.delete(i.chave) : marcados.add(i.chave);
      contar();
    };
    el.querySelector(".janela-pe").onclick = async (e) => {
      const b = e.target.closest("[data-b]");
      if (!b) return;
      const acao = b.dataset.b;
      if (acao === "marcar") { marcados = new Set(podem(itens).map((i) => i.chave)); return contar(); }
      const sel = itens.filter((i) => marcados.has(i.chave) && (acao !== "relacionado_pedir" || i.pode));
      if (acao === "relacionado_pedir") {
        const nomes = sel.slice(0, 8).map((i) => i.titulo).concat(sel.length > 8 ? [`e mais ${sel.length - 8}`] : []);
        if (!(await app.dialogo.confirmar({ titulo: "Ligar ao vídeo longo", sim: "Pedir ao Claude", lista: nomes,
          texto: `O Claude abre o YouTube Studio no seu Chrome e muda só o campo “Vídeo relacionado” ${sel.length === 1 ? "deste Short" : `destes ${sel.length} Shorts`}:` }))) return;
      }
      b.disabled = true;
      const r = await api(acao, { chaves: sel.map((i) => i.chave) });
      if (r) {
        marcados = new Set();
        if (acao === "relacionado_pedir") await app.dialogo.mostrar({ titulo: "Pedido mandado", texto: r.texto });
        else app.avisar(r.texto, "ok");
      }
      ler();
    };
    contar();
    ler();
  }

  // ==================================================================== LIBERAR ESPACO
  async espaco() {
    const app = this.app;
    const el = this.abrir({ titulo: "Liberar espaço", sub: "Do projeto mais antigo para o mais novo. Já vem marcado o que o Studio sugere. Nada é apagado de vez: vai para a Lixeira.", tamanho: "g" });
    el.innerHTML = '<div class="nada" style="padding:24px"><span class="girando"></span> Medindo o espaço dos projetos...</div>';
    const r = await api("espaco");
    if (!r || !this.aberta) return;
    const d = r.espaco;
    el.innerHTML = `<div class="espaco-janela"><div class="espaco-topo">
        <div><div class="espaco-uso ${d.passou ? "aviso" : ""}">Usando ${esc(d.total)}${d.limite ? ` de ${esc(d.limite)}` : " (sem limite)"}</div>
        <div class="sub ${d.pouco_livre ? "aviso" : ""}">Disco: ${esc(d.livre)} livres${d.pouco_livre ? ` (menos que os ${esc(d.minimo)} do aviso: gerar um episódio longo pode não caber)` : ""}</div></div>
        <div class="barra espaco-barra"><div class="barra-cheia" style="width:${d.pct}%"></div></div></div>
      ${d.projetos.length ? `<div class="linha"><button class="botao" data-b="todos">${icone("feito")} Marcar todos</button><button class="botao" data-b="nenhum">Desmarcar todos</button>
        <span class="sub">Clique em qualquer lugar da barra de um projeto para marcar ou desmarcar tudo dele.</span></div>` : ""}
      <div class="espaco-lista">${d.projetos.map((p) => `<section class="espaco-projeto ${p.travado ? "travado" : ""}" ${p.aviso ? "data-com-aviso" : ""}>
        <div class="linha"><strong>${esc(p.nome)}</strong><span class="selo selo-${p.codigo}">${esc(p.situacao)}</span><span class="espaco"></span><span class="sub">último uso: ${esc(p.ultimo_uso)}</span></div>
        ${p.aviso ? `<div class="aviso-amarelo">${esc(p.aviso)}</div>` : ""}
        <div class="espaco-caixas">${p.caixas.map((c) => `<label class="opcao"><input type="checkbox" data-nome="${esc(p.nome)}" data-cat="${c.cat}" ${c.marcado ? "checked" : ""} ${p.travado ? "disabled" : ""}><span>${esc(c.nome)} <span class="sub">(${esc(c.tamanho)})</span></span></label>`).join("")}</div></section>`).join("")
        || '<div class="nada">Nenhum projeto na pasta de trabalho.</div>'}</div></div>
      <footer class="janela-pe"><span data-total></span><span class="espaco"></span><span class="sub">O espaço só volta quando você esvaziar a Lixeira do Windows.</span>
        <button class="botao" data-b="cancelar">Fechar</button><button class="botao perigo" data-b="ok">${icone("lixo")} Mandar para a Lixeira</button></footer>`;
    const marcados = () => [...el.querySelectorAll("input[data-cat]:checked")].map((x) => ({ nome: x.dataset.nome, cat: x.dataset.cat }));
    const conta = async () => {
      const c = await api("espaco_conta", { marcados: marcados() }, { calado: true });
      if (!c) return;
      el.querySelector("[data-total]").textContent = c.texto;
      el.querySelector('[data-b="ok"]').disabled = !c.livre;
    };
    const marcar = (caixas, sim) => { caixas.forEach((c) => { c.checked = sim; }); conta(); };
    el.onchange = conta;
    el.onclick = async (e) => {
      const b = e.target.closest("[data-b]");
      const barra = e.target.closest(".espaco-projeto");
      if (barra && !e.target.closest(".opcao")) { // a barra toda marca (issue #45); a caixinha continua marcando so o dela
        const caixas = [...barra.querySelectorAll("input[data-cat]:not(:disabled)")];
        return marcar(caixas, !caixas.every((c) => c.checked));
      }
      if (!b) return;
      if (b.dataset.b === "cancelar") return this.fechar();
      if (b.dataset.b === "nenhum") return marcar(el.querySelectorAll("input[data-cat]"), false);
      if (b.dataset.b === "todos") { // o que esta na fila de publicacao ou com tarefa rodando fica de fora (issue #44)
        const fora = el.querySelectorAll(".espaco-projeto[data-com-aviso]").length;
        marcar(el.querySelectorAll(".espaco-projeto:not([data-com-aviso]) input[data-cat]"), true);
        if (fora) app.avisar(`${fora} projeto(s) com vídeo na fila de publicação ou tarefa rodando não foram marcados. Se quiser, marque na mão.`);
        return;
      }
      const m = marcados();
      const perigosos = [...new Set(m.filter((x) => ["original", "projeto"].includes(x.cat)).map((x) => x.nome))];
      if (perigosos.length && !(await app.dialogo.confirmar({ titulo: "Liberar espaço", perigo: true, sim: "Continuar", lista: [...perigosos.slice(0, 8), ...(perigosos.length > 8 ? [`e mais ${perigosos.length - 8} projeto(s)`] : [])],
        texto: `Vão para a Lixeira lives originais ou projetos inteiros de ${perigosos.length} projeto(s):\n\nDá para restaurar pela Lixeira, mas só até ela ser esvaziada.` }))) return;
      const x = await api("espaco_mandar", { marcados: m });
      if (x) { this._fecharJa(); app.avisar("Mandando para a Lixeira... (acompanhe em Rodando agora)"); }
    };
    conta();
  }

  // ==================================================================== REVISAR UMA RETROSPECTIVA ANTIGA (compilacao)
  async retrospectiva(nome) {
    const app = this.app;
    const r = await api("retro_abrir", { p: nome });
    if (!r) return;
    let d = r.retro;
    const el = this.abrir({ titulo: `Retrospectiva: ${d.titulo_projeto}`, tamanho: "g" });
    const desenhar = () => {
      el.innerHTML = `<div class="retro">
        <div class="linha"><label class="rotulo-campo">Título</label><input class="campo grande" data-titulo value="${esc(d.titulo)}"></div>
        <div class="retro-resumo"><strong>${esc(d.resumo)}</strong> <span class="sub">· um pouco menos no vídeo: os silêncios de dentro dos clipes saem</span></div>
        ${d.rodando ? '<div class="aviso-amarelo"><span class="girando"></span> Esta retrospectiva está sendo montada ou gerada agora (veja em Rodando agora).</div>' : ""}
        <div class="retro-clipes">${d.clipes.map((c, k) => `<div class="retro-clipe" data-k="${k}">
          <span class="num">${k + 1}</span>
          <div class="retro-mini">${c.existe ? `<img loading="lazy" src="${mini(c.video, 96, 54, Math.round((c.inicio + c.fim) / 2))}" alt="">` : ""}</div>
          <div class="retro-textos"><strong>${esc(c.rotulo)}${c.titulo ? ` · ${esc(c.titulo)}` : ""}</strong>
            <small class="${c.capitulo ? "capitulo" : ""}">${c.capitulo ? `Capítulo: ${esc(c.capitulo)} · ` : ""}${esc(c.de)}</small></div>
          <div class="retro-ajuste"><span class="sub">começo</span><button class="botao pequeno" data-op="ajustar" data-v="-1,0">−2</button><button class="botao pequeno" data-op="ajustar" data-v="1,0">+2</button></div>
          <div class="retro-ajuste"><span class="sub">fim</span><button class="botao pequeno" data-op="ajustar" data-v="0,-1">−2</button><button class="botao pequeno" data-op="ajustar" data-v="0,1">+2</button></div>
          <button class="botao fantasma icone" data-op="assistir" title="Assistir o clipe" ${c.existe ? "" : "disabled"}>${icone("tocar")}</button>
          <button class="botao fantasma icone" data-op="capitulo" title="Nome do capítulo que começa aqui">${icone("editar")}</button>
          ${d.sobras.length ? `<button class="botao fantasma icone" data-op="trocar" title="Trocar por outro momento">${icone("de_novo")}</button>` : ""}
          <button class="botao fantasma icone" data-op="mover" data-v="${k - 1}" title="Subir" ${k ? "" : "disabled"}>${icone("subir")}</button>
          <button class="botao fantasma icone" data-op="mover" data-v="${k + 1}" title="Descer" ${k + 1 < d.clipes.length ? "" : "disabled"}>${icone("descer")}</button>
          <button class="botao fantasma icone" data-op="tirar" title="Tirar (volta para os momentos de reserva)">${icone("fechar")}</button></div>`).join("")
          || '<div class="nada">Nenhum clipe ainda. Clique em “Montar de novo (Claude)” ou espere a montagem terminar (em Rodando agora).</div>'}</div>
        <div class="retro-player escondida" data-player><video controls data-video></video><button class="botao" data-fechar-player>Fechar o vídeo</button></div></div>
        <footer class="janela-pe"><span class="sub">${d.sobras.length ? `${d.sobras.length} momento(s) de reserva para trocar.` : ""}</span><span class="espaco"></span>
          <button class="botao" data-b="montar">${icone("de_novo")} Montar de novo (Claude)</button><button class="botao" data-b="fechar">Fechar</button>
          <button class="botao principal" data-b="gerar">${icone("tocar")} Gerar a retrospectiva</button></footer>`;
    };
    const mudar = async (op, k, valor) => {
      const x = await api("retro_mudar", { p: nome, op, k, valor });
      if (x) { d = x.retro; desenhar(); }
    };
    el.onchange = (e) => { if (e.target.dataset.titulo !== undefined) mudar("titulo", 0, e.target.value); };
    el.onclick = async (e) => {
      if (e.target.closest("[data-fechar-player]")) { const v = el.querySelector("[data-video]"); v.pause(); el.querySelector("[data-player]").classList.add("escondida"); return; }
      const b = e.target.closest("[data-op]");
      if (b) {
        const k = Number(b.closest("[data-k]").dataset.k);
        const c = d.clipes[k];
        const op = b.dataset.op;
        if (op === "ajustar") return mudar("ajustar", k, b.dataset.v.split(",").map(Number));
        if (op === "mover") return mudar("mover", k, Number(b.dataset.v));
        if (op === "tirar") return mudar("tirar", k);
        if (op === "capitulo") {
          const t = await app.dialogo.perguntar({ titulo: "Capítulo", texto: "Nome do capítulo que começa neste clipe (vazio = sem capítulo):", valor: c.capitulo });
          if (t !== null) mudar("capitulo", k, t);
          return;
        }
        if (op === "trocar") {
          const s = await app.dialogo.escolher({ titulo: "Trocar por outro momento", texto: "Escolha o momento de reserva que entra no lugar deste clipe:",
            opcoes: [{ valor: null, texto: "Cancelar" }, ...d.sobras.map((x, j) => ({ valor: String(j), texto: x }))] });
          if (s !== null) mudar("trocar", k, Number(s));
          return;
        }
        if (op === "assistir") {
          const v = el.querySelector("[data-video]");
          el.querySelector("[data-player]").classList.remove("escondida");
          v.src = `${arq(c.video)}#t=${c.inicio},${c.fim}`;
          v.play().catch(() => app.avisar("O player não conseguiu abrir este vídeo aqui. Use “Abrir a pasta”.", "aviso"));
          return;
        }
      }
      const x = e.target.closest("[data-b]");
      if (!x) return;
      if (x.dataset.b === "fechar") return this.fechar();
      if (x.dataset.b === "montar") {
        if (d.clipes.length && !(await app.dialogo.confirmar({ titulo: "Montar de novo", texto: "O Claude escolhe os momentos de novo e a lista de agora (com o que você mexeu) é trocada.\n\nMontar de novo?", sim: "Montar de novo" }))) return;
        if (await api("retro_montar", { p: nome })) { this._fecharJa(); app.avisar("Montando de novo. Acompanhe em Rodando agora; depois abra a revisão de novo."); }
      } else if (x.dataset.b === "gerar") {
        const t = el.querySelector("[data-titulo]");
        if (t && t.value !== d.titulo) await mudar("titulo", 0, t.value);
        if (await api("retro_gerar", { p: nome })) { this._fecharJa(); app.avisar("Gerando a retrospectiva. Acompanhe em Rodando agora."); }
      }
    };
    desenhar();
  }

  // ==================================================================== CONTAS DO ROBO (Reels e TikTok)
  contasDoRobo(tela) {
    const app = this.app;
    const d = tela.dados;
    if (!d) return;
    const aj = d.ajustes;
    const el = this.abrir({ titulo: "Contas do robô", sub: "Login de cada rede, testar sem postar e os ajustes do robô.", tamanho: "m" });
    el.innerHTML = `<div class="contas">
      ${["tiktok", "instagram"].map((r) => `<section class="bloco conta-bloco"><div class="bloco-topo"><h2>${esc(d.nomes[r])}</h2>
        <span class="conta ${d.contas[r] ? "ok" : "falta"}"><i></i>${d.contas[r] ? "conectado" : "não conectado"}</span></div>
        <div class="linha"><button class="botao principal" data-a="redes_conectar" data-rede="${r}">Conectar (entrar na conta)</button>
        <button class="botao" data-a="redes_testar" data-rede="${r}">Testar sem postar</button></div></section>`).join("")}
      <section class="bloco"><div class="bloco-topo"><h2>Ajustes</h2></div>
        <div class="duas-colunas">
          <div><label class="rotulo-campo">Navegador</label><select class="campo" data-aj="navegador">${[["auto", "Automático"], ["chrome", "Chrome"], ["msedge", "Edge"]].map(([v, t]) => `<option value="${v}" ${aj.navegador === v ? "selected" : ""}>${t}</option>`).join("")}</select></div>
          <div><label class="rotulo-campo">Janela do robô</label><select class="campo" data-aj="janela">${[["normal", "Normal"], ["minimizada", "Minimizada"]].map(([v, t]) => `<option value="${v}" ${aj.janela === v ? "selected" : ""}>${t}</option>`).join("")}</select></div>
          <div><label class="rotulo-campo">Modo</label><select class="campo" data-aj="modo">${[["automatico", "Automático"], ["assistido", "Assistido (você confere antes de postar)"]].map(([v, t]) => `<option value="${v}" ${aj.modo === v ? "selected" : ""}>${t}</option>`).join("")}</select></div>
          <div><label class="rotulo-campo">Máximo por dia em cada rede</label><input class="campo" data-aj="maximo" value="${aj.maximo}"></div></div>
        <div class="linha">${["tiktok", "instagram"].map((r) => `<label class="opcao"><input type="checkbox" data-rede-ativa="${r}" ${d.ativas.includes(r) ? "checked" : ""}><span>Postar no ${esc(d.nomes[r])}</span></label>`).join("")}</div>
        <div class="linha"><span class="espaco"></span><button class="botao principal" data-a="salvar">Salvar os ajustes</button></div></section>
      <div class="linha"><button class="botao" data-a="redes_navegador">Abrir o navegador do robô</button><span class="espaco"></span><button class="botao perigo-leve" data-a="apagar">${icone("lixo")} Apagar o login do robô</button></div></div>`;
    el.onclick = async (e) => {
      const b = e.target.closest("[data-a]");
      if (!b) return;
      const a = b.dataset.a;
      if (a === "salvar") {
        const v = (k) => el.querySelector(`[data-aj="${k}"]`).value;
        const redes = [...el.querySelectorAll("[data-rede-ativa]:checked")].map((x) => x.dataset.redeAtiva);
        const r = await api("redes_ajustes", { navegador: v("navegador"), janela: v("janela"), modo: v("modo"), maximo: v("maximo"), redes });
        if (r) app.avisar(r.texto, "ok");
      } else if (a === "apagar") {
        if (!(await app.dialogo.confirmar({ titulo: "Apagar o login do robô", perigo: true, sim: "Apagar o login", texto: "Apagar o login do robô no TikTok e no Instagram?\n\nA pasta do navegador do robô vai para a Lixeira e as duas contas ficam desconectadas (depois é só conectar de novo)." }))) return;
        const r = await api("redes_apagar_login");
        if (r) { app.avisar(r.texto, "ok"); this._fecharJa(); }
      } else {
        const r = await api(a, { rede: b.dataset.rede || "" });
        if (r) app.avisar("O robô abriu. Acompanhe em Rodando agora.");
      }
      tela.carregar();
    };
  }
}

window.Janelas = Janelas;
