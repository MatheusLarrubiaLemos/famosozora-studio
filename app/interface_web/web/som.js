// REVISAR OS SHORTS, as abas "Quem fala" e "Som" (1.30.0): ligar cada voz a uma pessoa, a musica e os efeitos sonoros do
// Short, ouvindo antes de decidir. Nada e gravado antes do Salvar (as contas ficam em interface_web/som_do_short.py).
// Usada pela janela de revisar os Shorts (janelas.js), que manda aqui o estado "est" dela.

/** ctx: {est, el, nome, mexeu(antes), foto(), aplicar(op, valor, k)}. Devolve {abrir, desenhar, clique, mudou, parar}. */
Janelas.prototype.abasDeSom = function (ctx) {
  const { est, el, nome } = ctx, app = this.app;
  const som = new Audio();
  const parar = () => { som.pause(); el.querySelectorAll(".tocando-som").forEach((b) => b.classList.remove("tocando-som")); };
  som.onended = parar;
  /** Toca um arquivo (o mesmo botao para). "pedir" prepara o arquivo quando ele ainda nao existe. */
  const ouvir = async (botao, pedir) => {
    const tocava = botao.classList.contains("tocando-som");
    parar();
    if (tocava) return;
    botao.classList.add("tocando-som");
    const caminho = await pedir();
    if (!caminho || !botao.classList.contains("tocando-som")) return parar();
    const v = el.querySelector("[data-video]");
    if (v) v.pause();
    som.src = `${arq(caminho)}&v=${Date.now()}`;
    som.play().catch(parar);
  };
  const base = () => ({ p: nome, n: est.n, edicao: est.edicao, palavras: est.palavras, ligacoes: est.ligacoes });
  const trecho = (ini, fim) => async () => ((await api("som_ouvir", { p: nome, n: est.n, ini, fim })) || {}).som;
  const receber = (r) => {
    Object.assign(est, { edicao: r.edicao, som: r.som }, r.vozes ? { vozes: r.vozes } : {});
    desenhar();
  };
  const abrir = async () => {
    const n = est.n;
    const r = await api("som_abrir", base());
    if (r && est.n === n) receber(r);
  };
  const mudar = async (op, dados = {}) => {
    const antes = ctx.foto(), n = est.n;
    const r = await api("som_mudar", { ...base(), op, ...dados });
    if (est.n !== n) return;
    if (!r) return desenhar(); // recusado: volta ao que estava
    ctx.mexeu(antes);
    receber(r);
  };
  const chave = (ligado, dado, rotulo) => `<label class="interruptor" title="${rotulo}"><input type="checkbox" ${ligado ? "checked" : ""} data-som="${dado}" aria-label="${rotulo}"><span class="trilho"><span class="bolinha"></span></span></label>`;
  const nomeDoSom = (rel) => rel.split("/").pop().replace(/\.[^.]+$/, "");

  const desenharQuem = () => {
    const caixa = el.querySelector("[data-quem]");
    if (!est.vozes) { caixa.innerHTML = '<span class="girando"></span>'; return; }
    caixa.innerHTML = `${est.vozes.length ? "" : '<div class="aviso-amarelo">Este Short foi gerado sem separar as vozes. Dá para dizer quem fala em cada linha, na aba Legenda.</div>'}
      ${est.vozes.map((v, k) => `<div class="mont-parte linha-chave"><button class="botao icone" data-ouvir-voz="${k}" title="Ouvir um pedacinho desta voz" ${v.amostra ? "" : "disabled"}>${icone("tocar")}</button>
        <div><strong>${esc(v.nome)}</strong><small>${v.quantas} palavra${v.quantas > 1 ? "s" : ""}${v.dificil ? " · cor escura, difícil de ler" : ""}</small></div>
        <select class="campo medio" data-voz="${k}" style="color:${esc(v.cor)}" aria-label="Quem é a ${esc(v.nome)}">${est.pessoas.map((p) => `<option ${p === v.pessoa ? "selected" : ""}>${esc(p)}</option>`).join("")}</select></div>`).join("")}
      <div class="mont-parte linha-chave"><div><strong>Mostrar o nome de quem fala</strong><small>O nome aparece em cima da legenda, na cor da pessoa.</small></div>${chave(est.som && est.som.mostrar_nome, "mostrar_nome", "Mostrar o nome de quem fala")}</div>
      <div><button class="botao" data-b="pessoas">${icone("pessoa")} Pessoas e cores</button></div>
      <small>Uma fala só saiu com a pessoa errada? Clique nela na aba Legenda e troque em “Quem fala”.</small>`;
  };
  const desenharSom = () => {
    const caixa = el.querySelector("[data-aba-som]"), s = est.som;
    if (!s) { caixa.innerHTML = '<span class="girando"></span>'; return; }
    const m = s.musica;
    caixa.innerHTML = `${s.avisos.map((a) => `<div class="aviso-amarelo">${esc(a)}</div>`).join("")}
      <div class="mont-parte"><div class="linha-chave"><div><h3>Música</h3><small>${m.arquivo ? esc(nomeDoSom(m.arquivo)) : "sem música"}${m.arquivo && !m.som ? " · o arquivo não está mais na pasta" : ""} · clima do Short: ${esc(s.clima)}</small></div>${chave(m.ligada, "ligar_musica", "Usar música")}</div>
        <div class="som-linha">${m.som ? `<button class="botao icone" data-ouvir="${esc(m.som)}" title="Ouvir">${icone("tocar")}</button>` : ""}<button class="botao" data-escolher="musica">Trocar</button><button class="botao" data-som="sortear">Sortear outra</button>${m.arquivo ? '<button class="botao" data-som="sem_musica">Tirar</button>' : ""}
          <span class="espaco"></span><small>Volume</small><input type="range" min="0" max="100" value="${m.volume}" data-som="volume_musica" aria-label="Volume da música"><span class="mono som-num">${m.volume}%</span></div>
        ${s.trocas.length ? `<div class="som-linha"><small>A música muda em ${s.trocas.map((t) => `${tempoTxt(t.tempo, true)} (${esc(nomeDoSom(t.arquivo))})`).join(", ")}</small><span class="espaco"></span><button class="botao" data-som="sem_troca">Uma música só</button></div>` : ""}</div>
      <div class="mont-parte"><div class="linha-chave"><div><h3>Efeitos sonoros</h3><small>${s.efeitos.length ? `${s.efeitos.length} neste Short` : "Nenhum neste Short."}</small></div>${chave(s.efeitos_ligados, "ligar_efeitos", "Usar efeitos sonoros")}</div>
        ${s.efeitos.map((e, k) => `<div class="som-efeito"><div class="som-linha"><button class="mont-tempo mono" data-ir="${e.tempo}" title="Ver no vídeo">${tempoTxt(e.tempo, true)}</button><div class="som-nome"><strong>${esc(nomeDoSom(e.arquivo) || "sem arquivo")}</strong>${e.na_fala ? '<small class="aviso">em cima de uma fala</small>' : e.som ? "" : '<small class="aviso">o arquivo sumiu: troque</small>'}</div>
          <button class="botao" data-ouvir-efeito="${k}" title="A fala, a música e o efeito juntos" ${e.som ? "" : "disabled"}>Ouvir no vídeo</button><button class="botao" data-escolher="efeito_trocar" data-k="${k}">Trocar</button><button class="botao fantasma icone" data-som="efeito_tirar" data-k="${k}" title="Tirar este efeito">${icone("lixo")}</button></div>
          <div class="som-linha"><small>Segundo</small><input class="campo som-tempo" value="${String(e.tempo).replace(".", ",")}" data-som="efeito_tempo" data-k="${k}" aria-label="Segundo do efeito"><small>Volume</small><input type="range" min="0" max="150" value="${e.volume}" data-som="efeito_volume" data-k="${k}" aria-label="Volume do efeito"><span class="mono som-num">${e.volume}%</span></div>
          ${e.motivo ? `<small>${esc(e.motivo)}</small>` : ""}</div>`).join("")}
        <div><button class="botao" data-escolher="efeito_novo">${icone("mais")} Pôr um efeito onde o vídeo está</button></div></div>
      <div><button class="botao" data-som="restaurar">${icone("de_novo")} Voltar à sugestão do Claude</button></div>`;
  };
  const desenhar = () => { desenharQuem(); desenharSom(); };

  /** Uma caixa com as musicas (ou os efeitos) por pasta: ouvir e escolher. Devolve o arquivo ou null. */
  const escolher = async (tipo) => {
    const r = await api("som_biblioteca", { p: nome, n: est.n, tipo });
    if (!r) return null;
    if (!r.categorias.length) { app.avisar(tipo === "musica" ? "A pasta de músicas está vazia." : "A pasta de efeitos está vazia.", "aviso"); return null; }
    parar();
    const html = `<h2>${tipo === "musica" ? "Escolher a música" : "Escolher o efeito"}</h2><input class="campo" placeholder="Buscar" aria-label="Buscar">
      <div class="som-lista">${r.categorias.map((c) => `<div data-grupo><h3>${esc(c.categoria)}</h3>${c.sons.map((s) => `<div class="som-linha" data-texto="${esc(`${c.categoria} ${s.arquivo}`.toLowerCase())}">
        <button class="botao icone" data-ouvir="${esc(s.som)}" title="Ouvir">${icone("tocar")}</button><span class="som-nome">${esc(nomeDoSom(s.arquivo))}</span><button class="botao" data-usar="${esc(s.arquivo)}">Usar</button></div>`).join("")}</div>`).join("")}</div>
      <div class="dialogo-botoes"><button class="botao" data-nao>Cancelar</button></div>`;
    const escolhido = await app.dialogo._abrir(html, (caixa, fechar) => {
      caixa.onclick = (e) => {
        const o = e.target.closest("[data-ouvir]"), u = e.target.closest("[data-usar]");
        if (o) { caixa.querySelectorAll(".tocando-som").forEach((b) => b !== o && b.classList.remove("tocando-som")); ouvir(o, async () => o.dataset.ouvir); }
        else if (u) fechar(u.dataset.usar);
        else if (e.target.closest("[data-nao]")) fechar(null);
      };
      caixa.querySelector(".campo").oninput = (e) => {
        const t = e.target.value.toLowerCase();
        caixa.querySelectorAll("[data-texto]").forEach((x) => x.classList.toggle("escondida", !x.dataset.texto.includes(t)));
        caixa.querySelectorAll("[data-grupo]").forEach((g) => g.classList.toggle("escondida", !g.querySelector("[data-texto]:not(.escondida)")));
      };
    });
    parar();
    return escolhido;
  };

  const clique = async (e) => { // devolve true se o clique era destas abas
    const achar = (q) => e.target.closest(q);
    let b;
    if ((b = achar("[data-ouvir-voz]"))) { ouvir(b, trecho(...est.vozes[Number(b.dataset.ouvirVoz)].amostra)); return true; }
    if ((b = achar("[data-ouvir-fala]"))) { const l = est.linhas[est.k]; if (l) ouvir(b, trecho(l.i, l.f + 0.1)); return true; }
    if ((b = achar("[data-ouvir-efeito]"))) { const k = Number(b.dataset.ouvirEfeito); ouvir(b, async () => ((await api("som_ouvir_efeito", { ...base(), k })) || {}).som); return true; }
    if ((b = achar("[data-ouvir]"))) { ouvir(b, async () => b.dataset.ouvir); return true; }
    if ((b = achar("[data-escolher]"))) {
      const op = b.dataset.escolher, k = b.dataset.k != null ? Number(b.dataset.k) : null, v = el.querySelector("[data-video]");
      const no_video = est.inicio != null ? est.inicio + (v.currentTime || 0) : null;
      const arquivo = await escolher(op === "musica" ? "musica" : "efeito");
      if (arquivo) mudar(op, op === "efeito_novo" ? { arquivo, no_video } : { arquivo, k });
      return true;
    }
    if ((b = achar("button[data-som]"))) { mudar(b.dataset.som, { k: b.dataset.k != null ? Number(b.dataset.k) : null }); return true; }
    return false;
  };
  const mudou = async (e) => {
    const x = e.target.dataset;
    if (x.voz != null) {
      if (await ctx.aplicar("voz", { voz: est.vozes[Number(x.voz)].voz, pessoa: e.target.value }, est.k)) abrir();
      return true;
    }
    if (!x.som) return false;
    mudar(x.som, { valor: e.target.type === "checkbox" ? e.target.checked : e.target.value, k: x.k != null ? Number(x.k) : null });
    return true;
  };
  // o numero do volume acompanha o arrasto (so grava ao soltar)
  const arrastou = (e) => { if (e.target.type === "range") { const n = e.target.parentElement.querySelector(".som-num"); if (n) n.textContent = `${e.target.value}%`; } };
  return { abrir, desenhar, clique, mudou, arrastou, parar };
};
