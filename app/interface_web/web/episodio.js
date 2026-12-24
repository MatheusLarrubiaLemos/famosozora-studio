// REVISAR O EPISODIO (1.23.0): o que o dono confere antes de gerar o video longo de uma live. Na esquerda, os avisos, as
// conversas que vao sair (com o total de minutos), o papo que pode sair, os cartoes, a recapitulacao do episodio anterior e
// os efeitos; na direita, o video da live toca o pedaco escolhido. Cada mudanca ja fica gravada (e da para desfazer). O
// motor e interface_web/episodio.py. Entra na classe Janelas.
"use strict";

Object.assign(Janelas.prototype, {
  /** Devolve false se deu um erro inesperado (quem chamou pergunta e gera do jeito antigo). */
  async revisarEpisodio(nome, episodio = null) {
    const app = this.app, ed = app.editor;
    if (ed.dados && ed.projeto.nome === nome && ed.temMudancas()) { // senao o que esta no editor e o que esta aqui se apagam
      if (!(await app.dialogo.confirmar({ titulo: "O editor tem mudanças sem salvar", sim: "Salvar e revisar",
        texto: "Você mexeu nos cortes desta live no editor e ainda não salvou. Salvo agora e abro a revisão?" }))) return true;
      await ed.salvar(true);
      if (ed.temMudancas()) return true; // nao salvou (o editor ja disse o motivo)
    }
    const abriu = await api("episodio_revisar", { p: nome, episodio }, { comAviso: true });
    if (!abriu) return false;
    if (abriu.aviso) return true; // o motivo ja apareceu na tela
    let d = abriu, atual = null, tocando = null, ocupado = false, mudou = false;
    const abertos = new Set(); // os grupos recolhidos que o dono abriu
    const el = this.abrir({ titulo: "Revisar o episódio", tamanho: "g", aoFechar: () => { if (mudou) ed.recarregarSeForDe(nome); }, sub: `${nome} · confira antes de gerar. O vídeo original da live nunca muda.` });
    el.innerHTML = `<div class="epi"><div class="epi-lista" data-lista></div>
      <div class="epi-lado"><div class="kit-video">${d.video ? "<video data-video controls preload=\"metadata\"></video>" : '<div class="nada">O vídeo desta live não está mais no computador.</div>'}</div>
        <div class="epi-detalhe" data-detalhe></div></div></div>
      <footer class="janela-pe" data-pe></footer>`;
    const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;
    const minutos = (s) => (s < 60 ? plural(Math.round(s), "segundo", "segundos") : plural(Math.round(s / 60), "minuto", "minutos"));

    // ------------------------------------------------------------ o que cada parte mostra
    const ativo = (x) => (atual && atual.x === x ? "ativo" : "");
    const conversa = (grupo, botao) => (c, k) => `<div class="epi-item ${ativo(c)}" data-tocar="${grupo}:${k}">
        <span class="epi-hora mono">${esc(c.tempo)}</span>
        <span class="epi-textos"><strong>${esc(c.resumo || c.tipo)}</strong><small>“${esc(c.texto)}”</small></span>
        <span class="epi-dura mono">${esc(c.dura)}</span>
        <button class="botao" data-b="${botao[0]}" data-de="${grupo}:${k}">${botao[1]}</button></div>`;
    const recolhido = (nome_, texto, resto, corpo) => `<details class="epi-espera" data-grupo="${nome_}" ${abertos.has(nome_) ? "open" : ""}><summary>${texto} <span class="sub">${resto}</span></summary>${corpo}</details>`;
    const titulo = (texto, resto = "") => `<h3 class="epi-titulo">${texto}${resto ? ` <span class="sub">${resto}</span>` : ""}</h3>`;
    const chave = (ligado, dados, rotulo) => `<label class="interruptor" title="${esc(rotulo)}"><input type="checkbox" ${ligado ? "checked" : ""} ${dados} aria-label="${esc(rotulo)}"><span class="trilho"><span class="bolinha"></span></span></label>`;
    const partes = {
      episodios: () => d.episodios.length < 2 ? "" : `<div class="epi-abas" role="tablist">${d.episodios.map((e) => `<button class="botao ${e.n === d.episodio ? "ligado" : ""}" role="tab" aria-selected="${e.n === d.episodio}" data-episodio="${e.n}" title="${esc(e.titulo)}">Episódio ${e.n}</button>`).join("")}</div>`,
      avisos: () => d.avisos.map((a, k) => `<div class="aviso-amarelo epi-aviso ${ativo(a)}" ${a.botao ? `data-tocar="avisos:${k}"` : ""}>
          <span>${esc(a.texto)}${a.botao ? `<small class="mono">${esc(a.botao.tempo)} da live · dura ${esc(a.botao.dura)}</small>` : ""}</span>
          ${a.botao ? `${d.video ? '<button class="botao" data-ver title="Tocar este pedaço da live aqui do lado">Assistir</button>' : ""}<button class="botao" data-aviso="${k}">${esc(a.botao.texto)}</button>` : ""}</div>`).join(""),
      saem: () => d.so_momentos
        ? `${titulo("Conversas que vão sair")}<p class="sub">Esta live está na versão que só guarda os melhores momentos: quase toda conversa sai (${minutos(d.saem_s)}). Para mudar o que fica, use o editor.</p>`
        : `${titulo("Conversas que vão sair", d.saem.length ? `${d.saem.length} · ${minutos(d.saem_s)}` : "")}
          ${d.saem.length ? d.saem.map(conversa("saem", ["manter", "Manter"])).join("") : `<p class="epi-ok">${icone("feito")} Nenhuma conversa sai deste episódio.</p>`}
          ${d.lida ? "" : '<p class="sub">Esta live foi analisada antes de o Studio ler o papel de cada trecho. Analise de novo no editor para ele separar conversa boa de espera.</p>'}`,
      podem: () => !d.podem.length ? "" : `${titulo("Papo que fica, mas pode sair", `${d.podem.length} · ${minutos(d.podem_s)}`)}${d.podem.map(conversa("podem", ["tirar", "Tirar"])).join("")}`,
      resto: () => {
        const ligados = d.cortes.filter((c) => c.ligado), p = d.pausas;
        return (!d.espera.length ? "" : recolhido("espera", "Fala de espera que vai sair (menu, som, esperar alguém)", `${d.espera.length} · ${minutos(d.espera_s)}`, d.espera.map(conversa("espera", ["manter", "Manter"])).join("")))
          + (!d.cortes.length ? "" : recolhido("cortes", "Todos os cortes do Claude", `${ligados.length} · ${minutos(ligados.reduce((s, c) => s + c.segundos, 0))}`, d.cortes.map((c, k) => `<div class="epi-item ${c.ligado ? "" : "apagado"} ${ativo(c)}" data-tocar="cortes:${k}">
              <span class="epi-hora mono">${esc(c.tempo)}</span><span class="epi-textos"><strong>${esc(c.motivo || "Sem motivo escrito")}</strong></span><span class="epi-dura mono">${esc(c.dura)}</span>
              ${chave(c.ligado, `data-corte="${k}"`, "Tirar este trecho")}</div>`).join("")))
          + (!p.valem || d.so_momentos ? "" : `<div class="epi-pausas"><span>Tirar as pausas sem fala e sem ação <span class="sub">${p.ligadas ? (p.n ? `${p.n} · ${minutos(p.segundos)}` : "nenhuma pausa longa") : "desligado neste vídeo"}</span></span>${chave(p.ligadas, "data-pausas", "Tirar as pausas sem fala e sem ação")}</div>`);
      },
      cartoes: () => !d.cartoes.length ? "" : `${titulo("Cartões na tela", "aparecem quando a história pula tempo ou lugar")}${d.cartoes.map((c, k) => `<div class="epi-item ${c.ativo ? "" : "apagado"} ${ativo(c)}" data-tocar="cartoes:${k}">
          <span class="epi-hora mono" title="Tempo no episódio pronto">${esc(c.quando)}</span>
          <span class="epi-textos"><input class="campo" data-cartao="${k}" maxlength="70" value="${esc(c.texto)}" aria-label="Texto do cartão"><small>${esc(`pula ${c.tirou} da live`)}${!c.ativo && c.motivo ? ` · ficou de fora: ${esc(c.motivo)}` : ""}</small></span>
          ${chave(c.ativo, `data-ligar-cartao="${k}"`, "Mostrar este cartão")}</div>`).join("")}`,
      recapitulacao: () => {
        const r = d.recapitulacao;
        if (!r || (d.episodio || 1) > 1 && !r.anterior && !r.por_que) return "";
        const auto = r.anterior && !r.escolhido ? `Automático: ${r.anterior.nome}` : "Automático";
        const escolher = r.da_mesma_live ? "" : `<label class="epi-anterior"><span class="sub">Episódio anterior</span><select class="campo" data-anterior><option value="">${esc(auto)}</option>${r.opcoes.map((o) => `<option ${o === r.escolhido ? "selected" : ""}>${esc(o)}</option>`).join("")}</select></label>`;
        const estado = d.montando ? "O Claude está escolhendo as falas. Isso leva um ou dois minutos."
          : !r.entra ? (r.fora || "Pela leitura do Claude, dá para entender este episódio sem ver o anterior.")
            : !r.anterior ? "Não sei qual é o episódio anterior. Escolha ele aqui embaixo, ou o vídeo sai sem a recapitulação."
              : r.no_video ? `${plural(r.clipes.length, "fala", "falas")}, ${r.segundos} segundos, ${r.na_abertura ? "na abertura" : "logo depois da introdução"}.`
                : r.aviso || "Ainda não foi montada: o Claude escolhe as falas na hora de gerar.";
        return `${titulo("Recapitulação do episódio anterior")}<div class="epi-recap"><div class="epi-recap-topo"><div>
              ${r.por_que ? `<p>Quem não viu o anterior precisa saber: ${esc(r.por_que)}</p>` : ""}${estado ? `<p class="sub">${esc(estado)}</p>` : ""}</div>${chave(r.entra, "data-recapitulacao", "Pôr a recapitulação")}</div>
            ${r.clipes.map((c, k) => `<div class="epi-item ${ativo(c)}" data-tocar="clipes:${k}"><span class="epi-hora mono">${esc(c.tempo)}</span><span class="epi-textos"><strong>“${esc(c.frase)}”</strong>${c.por_que ? `<small>${esc(c.por_que)}</small>` : ""}</span></div>`).join("")}
            ${escolher}
            <div class="linha">${r.entra && r.anterior ? `<button class="botao" data-b="recapitular" ${d.montando ? "disabled" : ""}>${icone(r.montada ? "de_novo" : "tocar")} ${r.montada ? "Escolher outras falas" : "Montar agora para ouvir"}</button>` : ""}
              ${r.escolha == null ? "" : '<button class="botao fantasma" data-b="recap-auto">Deixar o Studio decidir</button>'}</div></div>`;
      },
      efeitos: () => !d.efeitos.length ? "" : `${titulo("Efeitos", d.so_momentos ? `${d.efeitos.filter((e) => e.ligado).length} ligados · nas reações desta live` : "só onde o Claude e o som concordam")}${d.efeitos.map((e, k) => `<div class="epi-item ${e.ligado ? "" : "apagado"} ${ativo(e)}" data-tocar="efeitos:${k}">
          <span class="epi-hora mono">${esc(e.quando)}</span><span class="epi-textos"><strong>${esc(e.nome)}</strong><small>${e.prova ? `“${esc(e.prova)}”` : e.ouvido ? `o Studio ouviu: ${esc(e.ouvido)}` : "marcado por você"}</small></span>
          ${chave(e.ligado, `data-efeito="${k}"`, "Usar este efeito")}</div>`).join("")}`,
    };

    // ------------------------------------------------------------ o pedaco escolhido, na direita
    const CONVERSAS = ["saem", "podem", "espera"];
    const itens = (grupo) => (grupo === "clipes" ? (d.recapitulacao || {}).clipes : d[grupo]) || [];
    const quando = (x) => x.inicio ?? x.tempo ?? (x.botao ? x.botao.inicio : Infinity);
    /** O mesmo pedaco na lista nova: manter ou tirar uma conversa muda ela de grupo (e a borda anda ate a pausa). */
    const achar_de_novo = () => {
      if (!atual) return;
      const t = quando(atual.x), perto = (CONVERSAS.includes(atual.grupo) ? CONVERSAS : [atual.grupo])
        .flatMap((grupo) => itens(grupo).map((x) => ({ grupo, x, longe: Math.abs(quando(x) - t) }))).sort((a, b) => a.longe - b.longe)[0];
      atual = perto && perto.longe < 3 ? perto : null;
    };
    const pedaco = () => { // [arquivo, inicio, fim] do que tocar
      const e = atual;
      if (!e) return null;
      if (e.grupo === "clipes") return [e.x.video, e.x.inicio, e.x.fim];
      if (e.grupo === "cartoes") return [d.video, Math.max(0, e.x.de - 4), e.x.de];
      if (e.grupo === "efeitos") return [d.video, Math.max(0, e.x.tempo - 3), e.x.tempo + 4];
      if (e.grupo === "avisos") return [d.video, e.x.botao.inicio, e.x.botao.fim];
      return [d.video, e.x.inicio, e.x.fim];
    };
    const detalhe = () => {
      const e = atual;
      if (!e) return `<p class="sub">Aqui toca a live inteira, por isso aparece com ${tempoTxt(d.original, true)}. O episódio vai ter ${tempoTxt(d.duracao, true)}. Clique num item da lista (ou em “Assistir”) para ver e ouvir o pedaço.</p>`;
      if (e.grupo === "cartoes") return `<h3>${esc(e.x.texto || "Sem texto")}</h3><p class="sub">Toca o fim do trecho antes do pulo. Depois do cartão, a live continua em ${esc(e.x.onde)}.</p>`;
      if (e.grupo === "clipes") return `<h3>“${esc(e.x.frase)}”</h3><p class="sub">Do episódio anterior: ${esc(d.recapitulacao.anterior.titulo)}</p>`;
      if (e.grupo === "efeitos") return `<h3>${esc(e.x.nome)}</h3><p class="sub">Aqui toca a live sem o efeito. Para ver ele pronto, gere a prévia.</p>`;
      if (e.grupo === "avisos") return `<h3>${esc(e.x.texto)}</h3><p class="sub">${esc(e.x.botao.tempo)} da live · dura ${esc(e.x.botao.dura)} · sai do episódio, a não ser que você clique em “${esc(e.x.botao.texto)}”</p>`;
      if (e.grupo === "cortes") return `<h3>${esc(e.x.motivo || "Corte do Claude")}</h3><p class="sub">${esc(e.x.tempo)} da live · ${esc(e.x.dura)} · ${e.x.ligado ? "sai do episódio" : "fica no episódio"}</p>`;
      const fica = e.grupo === "podem";
      return `<h3>${esc(e.x.resumo || e.x.tipo)}</h3><p class="sub">${esc(e.x.tipo)} · ${esc(e.x.tempo)} da live · ${esc(e.x.dura)}${e.x.interesse ? ` · interesse ${e.x.interesse} de 10` : ""} · ${fica ? "fica no episódio" : "sai do episódio"}</p><p>“${esc(e.x.texto)}”</p>`;
    };
    const video = () => el.querySelector("[data-video]");
    const tocar = () => {
      const v = video(), p = pedaco();
      if (!v || !p || !p[0]) return;
      const [arquivo, inicio, fim] = p;
      const ir = () => {
        v.currentTime = inicio;
        tocando = fim;
        v.play().catch((erro) => { if (erro.name !== "AbortError") app.avisar("O player não conseguiu abrir este vídeo aqui.", "aviso"); });
      };
      v.pause();
      if (v.dataset.arquivo === arquivo && v.readyState) return ir();
      v.dataset.arquivo = arquivo;
      v.onloadedmetadata = ir;
      v.src = arq(arquivo);
    };
    if (video()) {
      video().ontimeupdate = (e) => { if (tocando != null && e.target.currentTime >= tocando) { e.target.pause(); tocando = null; } };
      video().dataset.arquivo = d.video;
      video().src = arq(d.video);
    }

    // ------------------------------------------------------------ desenhar
    const desenhar = () => {
      const lista = el.querySelector("[data-lista]"), topo = lista.scrollTop, foco = document.activeElement;
      const guardar = foco && lista.contains(foco) && foco.dataset.cartao ? { k: foco.dataset.cartao, valor: foco.value, pos: foco.selectionStart } : null;
      achar_de_novo();
      lista.innerHTML = ["episodios", "avisos", "saem", "podem", "resto", "cartoes", "recapitulacao", "efeitos"].map((p) => { const h = partes[p](); return h ? `<section>${h}</section>` : ""; }).join("");
      lista.scrollTop = topo;
      if (guardar) { // quem estava escrevendo num cartao continua no mesmo lugar
        const campo = lista.querySelector(`[data-cartao="${guardar.k}"]`);
        if (campo) { campo.value = guardar.valor; campo.focus(); campo.setSelectionRange(guardar.pos, guardar.pos); }
      }
      el.querySelector("[data-detalhe]").innerHTML = detalhe();
      const varios = d.episodios.length > 1;
      const live = tempoTxt(d.original, true);
      el.querySelector("[data-pe]").innerHTML = `<div class="epi-conta"><div><strong>${tempoTxt(d.duracao, true)}</strong> ${varios ? `no episódio ${d.episodio} (de ${live} da live)` : `de episódio (a live tem ${live})`}</div>
          <div class="sub" title="${esc(d.costura)}">${d.costura ? `${esc(d.costura)} · ` : ""}sem contar o outro</div></div>
        <button class="botao fantasma" data-b="desfazer" ${d.desfazer ? "" : "disabled"}>${icone("de_novo")} Desfazer</button>
        <button class="botao" data-b="editor">Abrir no editor</button>
        <button class="botao" data-b="previa" ${d.gerando ? "disabled" : ""}>Prévia de 10 minutos</button>
        ${varios ? `<button class="botao" data-b="gerar-todos" ${d.gerando ? "disabled" : ""}>Gerar os ${d.episodios.length}</button>` : ""}
        <button class="botao principal" data-b="gerar" ${d.gerando ? "disabled" : ""}>${d.gerando ? "Gerando agora" : varios ? `Gerar o episódio ${d.episodio}` : "Gerar o episódio"}</button>`;
    };
    const receber = (novo) => { if (novo && el.isConnected) { d = novo; desenhar(); } return !!novo; };
    const mudar = async (o_que, dados) => {
      if (ocupado) return false;
      ocupado = true;
      const novo = await api("episodio_mudar", { p: nome, episodio: d.episodio, o_que, ...dados });
      ocupado = false;
      if (novo) mudou = true;
      if (!receber(novo)) desenhar(); // nao deu: a chave volta para onde estava
      return !!novo;
    };
    const reler = async (episodioNovo = d.episodio) => receber(await api("episodio_revisar", { p: nome, episodio: episodioNovo }, { calado: true }));
    const gerar = async (acao, dados, texto) => {
      if (!(await api(acao, { p: nome, ...dados }))) return;
      app.avisar(texto);
      this.fechar();
    };
    const botoes = {
      manter: (x) => mudar("manter", { inicio: x.inicio, fim: x.fim }),
      tirar: (x) => mudar("tirar", { inicio: x.inicio, fim: x.fim, motivo: x.resumo }),
      desfazer: async () => { const novo = await api("episodio_desfazer", { p: nome, episodio: d.episodio }); if (novo) mudou = true; receber(novo); },
      "recap-auto": () => mudar("recapitulacao", { quer: null }),
      recapitular: async () => {
        const r = await api("episodio_recapitular", { p: nome, episodio: d.episodio });
        if (!r) return;
        await reler();
        app.tarefas.seguir(r.tarefa, () => { if (el.isConnected) reler(); return false; });
      },
      editor: () => { this.fechar(); app.abrirEditor(nome); },
      previa: () => gerar("previa_episodio", { episodio: d.episodio }, "Gerando a prévia. Ela abre sozinha quando terminar."),
      gerar: () => gerar("gerar_episodio", { episodio: d.episodio }, "Gerando o episódio. Acompanhe em Rodando agora."),
      "gerar-todos": () => gerar("gerar_episodio", {}, `Gerando os ${d.episodios.length} episódios, um de cada vez. Acompanhe em Rodando agora.`),
    };
    el.onclick = (e) => {
      const b = e.target.closest("[data-b]"), aba = e.target.closest("[data-episodio]"), aviso = e.target.closest("[data-aviso]");
      if (b) {
        const [grupo, k] = String(b.dataset.de || "").split(":");
        return botoes[b.dataset.b](grupo ? d[grupo][Number(k)] : null);
      }
      if (aba) { atual = null; return reler(Number(aba.dataset.episodio)); }
      if (aviso) return botoes.manter(d.avisos[Number(aviso.dataset.aviso)].botao);
      if (e.target.closest("input, select, label, summary")) return;
      const it = e.target.closest("[data-tocar]");
      if (it) { const [grupo, k] = it.dataset.tocar.split(":"); atual = { grupo, x: itens(grupo)[Number(k)] }; desenhar(); tocar(); }
    };
    el.onchange = (e) => {
      const dado = e.target.dataset;
      if (dado.cartao) { const c = d.cartoes[Number(dado.cartao)], texto = e.target.value.trim(); return mudar("cartao", { tempo: c.tempo, de: c.de, texto: texto || c.texto, ativo: texto ? true : false }); }
      if (dado.ligarCartao) { const c = d.cartoes[Number(dado.ligarCartao)]; return mudar("cartao", { tempo: c.tempo, de: c.de, texto: c.texto, ativo: e.target.checked }); }
      if (dado.efeito) return mudar("efeito", { tempo: d.efeitos[Number(dado.efeito)].tempo, ligado: e.target.checked });
      if (dado.corte) { const c = d.cortes[Number(dado.corte)]; return mudar("corte", { inicio: c.inicio, fim: c.fim, ligado: e.target.checked }); }
      if (dado.pausas != null) return mudar("pausas", { ligado: e.target.checked });
      if (dado.recapitulacao != null) return mudar("recapitulacao", { quer: e.target.checked });
      if (dado.anterior != null) return mudar("anterior", { nome: e.target.value });
      return null;
    };
    el.addEventListener("toggle", (e) => { const g = e.target.dataset.grupo; if (g) abertos[e.target.open ? "add" : "delete"](g); }, true);
    desenhar();
    return true;
  },
});
