// EFEITOS E SONS (Configuracoes): a janela que liga, desliga e ajusta cada EFEITO DE VIDEO (com um pedaco de video do
// dono para ver como fica) e a que toca os SONS criados pelo Studio para ele aprovar ou recusar, um por um. O motor e
// interface_web/efeitos.py. Entra na classe Janelas.
"use strict";

Object.assign(Janelas.prototype, {
  // ==================================================================== EFEITOS DE VIDEO
  async efeitos(comeco = "") {
    let d = await api("efeitos");
    if (!d) return;
    let atual = comeco || d.efeitos[0].tipo, montando = "", aviso = "";
    const app = this.app;
    const el = this.abrir({ titulo: "Efeitos de vídeo", tamanho: "g",
      sub: "Um efeito só entra quando dois sinais concordam (som e fala, som e tela, ou a sua marca na live). Na dúvida, nenhum." });
    const nomes = { zoom: "Quanto aproxima", dura: "Quantos segundos dura", a_cada_min: "No vídeo longo, no máximo 1 a cada (min)", som_db: "Volume do som (dB; 0 = igual à voz)" };
    const passo = { zoom: 0.01, dura: 0.1, a_cada_min: 1, som_db: 1 };
    const gerais = { sinais_minimos: "Sinais que precisam concordar", short_efeitos: "Efeitos por Short, no máximo", short_sons: "Sons por Short, no máximo" };
    const lista = () => d.efeitos.map((e) => `<button class="ef-item ${e.tipo === atual ? "ativo" : ""} ${e.ligado ? "" : "desligado"}" data-e="${e.tipo}">
        <strong>${esc(e.nome)}</strong><small>${e.ligado ? (e.mudou ? "ligado · mudado por você" : "ligado") : "desligado"}</small></button>`).join("");
    const numero = (chave, texto, valor, [menor, maior], p) => `<label class="linha-numero"><span>${esc(texto)}</span>
      <input class="campo curto" type="number" inputmode="decimal" min="${menor}" max="${maior}" step="${p}" data-n="${chave}" value="${valor}"></label>`;
    const amostra = (e) => {
      const a = d.amostras[e.tipo];
      if (montando === e.tipo) return '<div class="nada"><span class="girando"></span> Montando com um vídeo seu. Leva alguns segundos…</div>';
      if (!a) return '<div class="nada">Aperte “Ver num vídeo meu” para assistir a este efeito.</div>';
      return `<video src="${arq(a.arquivo)}&v=${a.versao}" controls autoplay loop playsinline></video>`;
    };
    const legenda = (e) => {
      const a = d.amostras[e.tipo];
      if (!a || montando === e.tipo) return "";
      return `${a.em_dia ? "" : "Esta amostra é de antes da sua última mudança: aperte “Ver num vídeo meu” de novo. "}${esc(a.video)}, aos ${tempoTxt(a.segundo, true)}${a.combina ? "" : " (um pedaço qualquer: nenhuma live escutada tem um momento que combine)"}.${a.falta_som ? " Sem som: ainda não tem nenhum aprovado para este efeito." : ""}`;
    };
    const desenhar = () => {
      const e = d.efeitos.find((x) => x.tipo === atual), rolou = el.querySelector(".ef-lista");
      const topo = rolou ? rolou.scrollTop : 0, video = el.querySelector("video"), foco = document.activeElement.dataset.n;
      el.innerHTML = `<div class="ef"><nav class="ef-lista" aria-label="Efeitos">${lista()}</nav>
        <div class="ef-meio"><div class="kit-video">${amostra(e)}</div><div class="sub">${legenda(e)}</div></div>
        <div class="ef-lado"><h3>${esc(e.nome)}</h3>
          <label class="opcao"><input type="checkbox" data-ligado ${e.ligado ? "checked" : ""}><span>Usar este efeito</span></label>
          <p>${esc(e.faz)}</p>
          ${e.som ? `<p class="sub">Som: pasta “${esc(e.som)}”.</p>` : '<p class="sub">Sem som.</p>'}
          ${e.sinais.length ? `<p class="sub">O som que confirma: ${esc(e.sinais.join(", "))}.</p>` : ""}
          ${e.nao_usar ? `<p class="sub">Não entra quando ${esc(e.nao_usar)}.</p>` : ""}
          ${Object.entries(e.numeros).map(([k, v]) => numero(k, nomes[k], v, d.limites[k], passo[k])).join("")}
          <div class="ef-aviso aviso" role="status">${esc(aviso)}</div>
          <div class="linha"><button class="botao principal" data-b="ver" ${montando ? "disabled" : ""}>Ver num vídeo meu</button>
            ${e.mudou && d.da_para_voltar ? '<button class="botao" data-b="voltar">Voltar ao padrão</button>' : ""}</div>
          <div class="ef-geral"><div class="rotulo-campo">Para todos os efeitos</div>
            ${Object.entries(gerais).map(([k, t]) => numero(`geral:${k}`, t, d.geral[k], d.limites_geral[k], 1)).join("")}</div>
        </div></div>`;
      el.querySelector(".ef-lista").scrollTop = topo;
      const novo = el.querySelector("video");  // mudou so um numero: o video continua de onde estava
      if (video && novo && novo.getAttribute("src") === video.getAttribute("src")) { novo.replaceWith(video); video.play().catch(() => {}); }
      if (foco) { const campo = el.querySelector(`[data-n="${foco}"]`); if (campo) campo.focus(); }
    };
    const mudar = async (tipo, campo, valor) => {
      const r = await api("config_efeito_mudar", { tipo, campo, valor }, { calado: true, comAviso: true });
      aviso = r && r.aviso ? r.aviso : "";
      if (r && r.efeitos) d = r;
      desenhar();
    };
    el.onclick = async (ev) => {
      const item = ev.target.closest("[data-e]"), b = ev.target.closest("[data-b]");
      if (item) { atual = item.dataset.e; aviso = ""; return desenhar(); }
      if (!b) return;
      if (b.dataset.b === "voltar") {
        const r = await api("config_efeito_voltar", { tipo: atual });
        if (r) { d = r; aviso = ""; desenhar(); }
        return;
      }
      const tipo = atual, r = await api("efeito_ver", { tipo });
      if (!r) return;
      montando = tipo; aviso = "";
      desenhar();
      const mostrar = async (t) => {
        const novo = await api("efeitos", {}, { calado: true });
        if (novo) d = novo;
        aviso = t.situacao === "ok" ? "" : (t.erro || "Não deu para montar a amostra.");
        desenhar();
      };
      app.tarefas.seguir(r.tarefa, (t) => {
        montando = "";
        if (!el.isConnected) return false;
        mostrar(t);
        return true;
      });
    };
    el.onchange = (ev) => {
      if (ev.target.dataset.ligado !== undefined) return mudar(atual, "ligado", ev.target.checked);
      const n = ev.target.dataset.n;
      if (n) mudar(n.startsWith("geral:") ? "geral" : atual, n.replace("geral:", ""), ev.target.value);
    };
    desenhar();
  },

  // ==================================================================== SONS DO STUDIO (aprovar um por um)
  async sons() {
    let d = await api("sons");
    if (!d) return;
    const app = this.app, tocador = new Audio();
    let tocando = "";
    const el = this.abrir({ titulo: "Sons criados pelo Studio", tamanho: "m", aoFechar: () => tocador.pause(),
      sub: "Feitos por conta matemática, sem arquivo de ninguém: não precisam de crédito. Ouça um por um; só os aprovados entram nos vídeos." });
    const selo = { aprovado: '<span class="selo selo-agendado">aprovado</span>', recusado: '<span class="selo selo-erro">recusado</span>', ouvir: "" };
    const doPacote = (s) => `<div class="som ${s.situacao}"><button class="botao icone" data-tocar="${esc(s.arquivo)}" title="Ouvir ${esc(s.nome)}" aria-label="Ouvir ${esc(s.nome)}">${icone(tocando === s.arquivo ? "parar" : "tocar")}</button>
      <div class="som-texto"><strong>${esc(s.nome)}</strong> ${selo[s.situacao]}<small>${esc(s.quando)}</small></div>
      ${s.situacao === "aprovado" ? "" : `<button class="botao" data-aprovar="${s.id}">Aprovar</button>`}
      ${s.situacao === "recusado" ? "" : `<button class="botao fantasma" data-recusar="${s.id}">Não quero</button>`}</div>`;
    const doDono = (s) => `<div class="som"><button class="botao icone" data-tocar="${esc(s.arquivo)}" title="Ouvir" aria-label="Ouvir ${esc(s.rel)}">${icone(tocando === s.arquivo ? "parar" : "tocar")}</button>
      <div class="som-texto"><strong>${esc(s.rel)}</strong><small>${s.origem ? esc(`${s.origem}${s.licenca ? ` · ${s.licenca}` : ""}`) : "Sem anotação de onde veio."}</small></div>
      <select class="campo medio" data-origem="${esc(s.rel)}" aria-label="De onde veio ${esc(s.rel)}"><option value="">De onde veio?</option>${Object.entries(d.origens).map(([k, t]) => `<option value="${k}" ${k === s.tipo ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></div>`;
    const desenhar = () => {
      const rolou = el.querySelector(".sons"), topo = rolou ? rolou.scrollTop : 0;
      el.innerHTML = `<div class="sons"><div class="sub" role="status">${d.faltam ? `Faltam ${d.faltam} de ${d.pacote.length} para ouvir.` : "Você já ouviu todos. Dá para mudar de ideia quando quiser."}</div>
        ${d.pacote.map(doPacote).join("")}
        <h3>Os seus sons</h3><div class="sub">Os arquivos que você pôs na pasta de efeitos. Anote de onde veio cada um: assim, daqui a um ano, você sabe que pode usar.</div>
        ${d.pasta.map(doDono).join("") || '<div class="nada">Nenhum ainda.</div>'}</div>
        <footer class="janela-pe"><button class="botao" data-abrir>Abrir a pasta dos efeitos</button><span class="espaco"></span><button class="botao principal" data-fim>Pronto</button></footer>`;
      el.querySelector(".sons").scrollTop = topo;
    };
    tocador.onended = tocador.onpause = () => { tocando = ""; if (el.isConnected) desenhar(); };
    el.onclick = async (ev) => {
      const b = ev.target.closest("button");
      if (!b) return;
      if (b.dataset.tocar) {
        if (tocando === b.dataset.tocar) return tocador.pause();
        const este = b.dataset.tocar;
        tocador.src = arq(este);
        try { await tocador.play(); } catch (e) { return app.avisar("Não consegui tocar esse som.", "erro"); }
        tocando = este;
        return desenhar();
      }
      if (b.dataset.abrir !== undefined) return api("config_abrir", { qual: "efeitos" });
      if (b.dataset.fim !== undefined) return this.fechar();
      const r = b.dataset.aprovar ? await api("config_som_aprovar", { id: b.dataset.aprovar })
        : b.dataset.recusar ? await api("config_som_recusar", { id: b.dataset.recusar }) : null;
      if (r) { d = r; desenhar(); }
    };
    el.onchange = async (ev) => {
      const rel = ev.target.dataset.origem, tipo = ev.target.value;
      if (!rel || !tipo) return;
      const onde = tipo === "dono" ? "" : await app.dialogo.perguntar({ titulo: "De onde veio este som?", valor: "",
        texto: tipo === "outro" ? "Escreva o site e se pode usar sem crédito." : "Se quiser, cole o link ou o nome (pode deixar vazio)." });
      const r = onde === null ? null : await api("config_som_origem", { rel, tipo, onde });
      if (r) d = r;
      desenhar();
    };
    desenhar();
  },
});
