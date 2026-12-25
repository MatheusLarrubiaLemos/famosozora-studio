// AJUSTAR O CORTE de um Short (1.30.0): mudar o comeco e o fim, tirar ou acelerar pedacos de dentro. Mostra o Short com
// 10 segundos a mais de cada lado, na mesma linha do tempo do editor (timeline.js). As contas ficam no Python
// (interface_web/cortes.py). Aqui o tempo da linha comeca no zero; para o Python vai o tempo da live inteira.
Object.assign(Janelas.prototype, {
  async ajustarCorte(nome, n, aoFechar = null) {
    const app = this.app;
    app.avisos.mostrar("Abrindo o corte (medindo o som deste pedaço)...", "info", [], 3);
    const d = await api("corte_abrir", { p: nome, n });
    if (!d) { if (aoFechar) aoFechar(); return; }
    const est = { ...d, sel: -1, historico: [], mudou: false, rodada: 1, original: false };
    let gerarDepois = false;
    const el = this.abrir({ titulo: `Ajustar o corte · Short ${n}`, tamanho: "g", sub: "Arraste as pontas laranja para mudar o começo e o fim. O que fica escuro não entra no Short.",
      antesDeFechar: async () => !est.mudou || app.dialogo.confirmar({ titulo: "Fechar sem salvar?", texto: "Você mudou o corte e não salvou.", sim: "Fechar sem salvar", perigo: true }),
      aoFechar: () => { if (aoFechar) aoFechar(gerarDepois); },
      tecla: (e) => tecla(e) });
    el.innerHTML = `<div class="ajuste">
      ${d.aviso ? `<div class="aviso-amarelo">${esc(d.aviso)}</div>` : ""}
      <div class="ajuste-meio"><div class="rev-tela"><video data-video preload="auto"></video></div>
        <div class="ajuste-lado"><h3>Cortes de dentro</h3><div class="ajuste-lista" data-lista></div><div class="sub" data-resumo></div></div></div>
      <div class="linha ajuste-barra"><button class="botao" data-a="tocar">${icone("tocar")} Tocar</button><span class="mono" data-tempo></span>
        <label class="opcao"><input type="checkbox" data-original><span>Tocar sem os cortes</span></label><span class="espaco"></span>
        <button class="botao" data-a="inicio">Começar aqui</button><button class="botao" data-a="fim">Terminar aqui</button>
        <button class="botao" data-a="marcar_i"><kbd>I</kbd> Começo</button><button class="botao" data-a="marcar_o"><kbd>O</kbd> Fim</button><button class="botao" data-a="cortar"><kbd>X</kbd> Cortar o pedaço</button></div>
      <div class="ajuste-linha"><canvas></canvas></div></div>
      <footer class="janela-pe"><button class="botao" data-a="desfazer">${icone("de_novo")} Desfazer</button><button class="botao" data-a="sugerir">Sugerir cortes</button><button class="botao" data-a="mais">Cortar mais</button>
        <span class="espaco"></span><strong data-dura></strong><button class="botao" data-a="salvar">Salvar</button><button class="botao principal" data-a="gerar">Salvar e renderizar</button></footer>`;
    const video = el.querySelector("[data-video]"), base = d.inicio;
    const aqui = () => video.currentTime;
    const pular = (t) => { video.currentTime = Math.max(base, Math.min(d.fim, t)); };
    const deslocar = (lista) => lista.map((x) => ({ ...x, inicio: x.inicio - base, fim: x.fim - base }));
    const linha = new LinhaDoTempo(el.querySelector("canvas"), {
      aoPular: (t) => pular(t + base),
      aoSelecionar: (k) => { est.sel = k; desenhar(); },
      aoAjustar: (k, lado, livre) => {
        const trechos = est.trechos.map((t, i) => (i === k ? { ...t, inicio: linha.trechos[k].inicio + base, fim: linha.trechos[k].fim + base } : t));
        mudar("borda", { k, lado, livre }, trechos);
      },
      aoLimite: (lado, t, livre) => mudar("limite", { lado, t: t + base, livre }),
      aoMenu: ({ t, k, x, y }) => {
        const itens = [{ texto: "Começar o Short aqui", fazer: () => mudar("limite", { lado: "inicio", t: t + base }) }, { texto: "Terminar o Short aqui", fazer: () => mudar("limite", { lado: "fim", t: t + base }) }];
        if (k >= 0) itens.push(null, ...acoesDo(k).map(([texto, op, dados]) => ({ texto, fazer: () => mudar(op, dados) })));
        abrirMenu(x, y, itens);
      },
    }, { faixas: FAIXAS_SHORT, pixelsMax: 200 });
    const acoesDo = (k) => [["Tirar (sai do Short)", "acao", { k, como: "cortar" }], ["Manter (fica)", "acao", { k, como: "manter" }], ["Acelerar", "acao", { k, como: "acelerar" }],
      ...(est.trechos[k].origem === "manual" ? [["Apagar este corte meu", "apagar", { k }]] : [])];
    const desenhar = () => {
      linha.definirTrechos(deslocar(est.trechos), deslocar(est.resultado));
      linha.definirResto({ limites: est.limites.map((t) => t - base) });
      linha.selecionar(est.sel);
      el.querySelector("[data-dura]").textContent = `O Short fica com ${est.duracao_final.toFixed(1).replace(".", ",")} s${est.mudou ? " · não salvo" : ""}`;
      el.querySelector("[data-resumo]").textContent = est.resumo || "";
      el.querySelector("[data-lista]").innerHTML = est.trechos.map((t, k) => `<div class="ajuste-item ${k === est.sel ? "escolhido" : ""}" data-k="${k}"><div><strong>${esc(NOMES_MOTIVO[t.motivo] || t.motivo || "Corte")}</strong><small>${tempoTxt(t.inicio - base, true)} · ${(t.fim - t.inicio).toFixed(1).replace(".", ",")} s</small></div>
        <select class="campo" data-acao="${k}" aria-label="O que fazer com este pedaço">${[["cortar", "Tirar"], ["manter", "Manter"], ["acelerar", "Acelerar"]].map(([v, x]) => `<option value="${v}" ${t.acao === v ? "selected" : ""}>${x}</option>`).join("")}</select></div>`).join("")
        || '<div class="sub">Nenhum. Clique em “Sugerir cortes” para o Studio achar as pausas, ou marque com I, O e X.</div>';
    };
    const estado = () => ({ trechos: est.trechos, limites: est.limites, marcadores: est.marcadores });
    let vez = Promise.resolve();
    const mudar = (op, dados = {}, trechos = null) => (vez = vez.then(async () => {
      const foto = estado();
      const r = await api("corte_mudar", { p: nome, n, estado: { ...foto, ...(trechos ? { trechos } : {}) }, op, ...dados });
      if (!r) { desenhar(); return null; }
      est.historico.push(foto);
      Object.assign(est, r, { mudou: true, sel: r.selecionado != null ? r.selecionado : est.sel });
      if (r.recado) app.avisar(r.recado, "ok");
      desenhar();
      return r;
    }).catch(() => desenhar()));
    const desfazer = () => (vez = vez.then(async () => {
      const foto = est.historico.pop();
      if (!foto) return app.avisar("Nada para desfazer.");
      const r = await api("corte_mudar", { p: nome, n, estado: foto, op: "trechos" });
      if (r) { Object.assign(est, r, { mudou: est.historico.length > 0, sel: -1 }); desenhar(); }
    }));
    const cortar = async () => {
      const { a, b } = linha.marcas;
      if (a == null || b == null) return app.avisar("Marque o começo (I) e o fim (O) do pedaço antes de cortar.");
      if (await mudar("cortar", { a: a + base, b: b + base })) { linha.marcas = {}; linha.sujo = true; }
    };
    const marcar = (qual) => { linha.marcas[qual] = aqui() - base; linha.sujo = true; };
    const tocar = () => {
      if (!video.paused) return video.pause();
      if (aqui() < est.limites[0] - 0.05 || aqui() >= est.limites[1] - 0.05) pular(est.limites[0]);
      video.play();
    };
    const salvar = async (gerar) => {
      await vez;
      if (!(await api("corte_salvar", { p: nome, n, estado: estado() }))) return;
      est.mudou = false;
      if (gerar) {
        if (await api("renderizar", { p: nome, n })) app.avisar("Renderizando este Short com o corte novo. Acompanhe em Rodando agora.");
        gerarDepois = true;
        this.fechar();
      } else { desenhar(); app.avisar("Corte salvo. Renderize de novo para o Short sair com ele.", "ok"); }
    };
    const fazer = { tocar, cortar, desfazer, inicio: () => mudar("limite", { lado: "inicio", t: aqui() }), fim: () => mudar("limite", { lado: "fim", t: aqui() }), marcar_i: () => marcar("a"), marcar_o: () => marcar("b"),
      sugerir: () => mudar("refazer"), mais: async () => { const r = await mudar("cortar_mais", { rodada: est.rodada + 1 }); if (r && r.rodada) est.rodada = r.rodada; }, salvar: () => salvar(false), gerar: () => salvar(true) };
    const tecla = (e) => {
      if (["INPUT", "SELECT"].includes(e.target.tagName) && e.target.type !== "checkbox") return;
      const k = e.key.toLowerCase();
      const f = e.ctrlKey ? { s: fazer.salvar, z: desfazer }[k] : { " ": tocar, i: fazer.marcar_i, o: fazer.marcar_o, x: cortar, arrowleft: () => pular(aqui() - 1), arrowright: () => pular(aqui() + 1), ",": () => pular(aqui() - 1 / 30), ".": () => pular(aqui() + 1 / 30) }[k];
      if (f) { e.preventDefault(); f(); }
    };
    el.onclick = (e) => {
      const b = e.target.closest("[data-a]"), item = e.target.closest(".ajuste-item");
      if (b) return fazer[b.dataset.a]();
      if (item && e.target.tagName !== "SELECT") { est.sel = Number(item.dataset.k); pular(est.trechos[est.sel].inicio - 1); desenhar(); }
    };
    el.onchange = (e) => {
      if ("original" in e.target.dataset) est.original = e.target.checked;
      else if (e.target.dataset.acao) mudar("acao", { k: Number(e.target.dataset.acao), como: e.target.value });
    };
    video.src = arq(d.video);
    video.onloadedmetadata = () => pular(est.limites[0]);
    video.onplay = video.onpause = () => { el.querySelector('[data-a="tocar"]').innerHTML = video.paused ? `${icone("tocar")} Tocar` : `${icone("parar")} Parar`; };
    const quadro = () => { // enquanto toca: pula o que sai, acelera o que acelera e para no fim do corte
      if (!el.isConnected) return;
      const t = aqui();
      if (!video.paused) {
        const r = est.original ? null : est.resultado.find((x) => t >= x.inicio && t < x.fim - 0.02);
        if (t >= est.limites[1]) video.pause();
        else if (r && r.acao === "cortar") video.currentTime = r.fim + 0.01;
        video.playbackRate = r && r.acao === "acelerar" ? r.velocidade || 2 : 1;
      }
      linha.definirTempo(t - base, !video.paused);
      el.querySelector("[data-tempo]").textContent = `${tempoTxt(t - est.limites[0], true)} de ${tempoTxt(est.limites[1] - est.limites[0], true)}`;
      requestAnimationFrame(quadro);
    };
    linha.carregar({ duracao: d.fim - d.inicio, trechos: [], resultado: [], onda: d.onda, onda_ms: d.onda_ms, falas: deslocar(d.falas) }, () => "");
    desenhar();
    quadro();
  },
});
