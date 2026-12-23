// QUE JOGO GRAVAR (1.25.0, tela Canal): as ideias em ordem de nota, as perguntas que formam a nota, os pesos e a previsao
// comparada com o que aconteceu 28 dias depois. O motor e interface_web/jogos.py. Entra na classe Janelas, depois do canal.js.
"use strict";

const NOMES_ONDE = { youtube: "Buscar no YouTube", steam: "Ver na Steam", twitch: "Ver na Twitch", tendencias: "Ver no Google Trends" };

Object.assign(Janelas.prototype, {
  async queJogoGravar() {
    let d = await api("jogos");
    if (!d) return;
    const app = this.app, est = { aberta: null, rascunho: null, pesos: false };
    const el = this.abrir({ titulo: "Que jogo gravar", sub: "Compare as ideias antes de gastar uma tarde gravando", tamanho: "g",
      aoFechar: () => app.telas.canal && app.telas.canal.carregar() });
    const nota = (n) => (n == null ? "–" : n);

    const formulario = () => {
      const r = est.rascunho, velhas = r.velhas || [];
      return `<div class="jogo-form"><div class="linha"><input class="campo" data-j="jogo" list="jogos-feitos" maxlength="80" value="${esc(r.jogo)}" placeholder="Jogo ou tema" aria-label="Jogo ou tema">
          <input class="campo" data-j="ideia" maxlength="200" value="${esc(r.ideia || "")}" placeholder="A ideia do vídeo (opcional)" aria-label="A ideia do vídeo"></div>
        ${velhas.length ? `<div class="aviso-amarelo">Procura e momento mudam rápido, e ${velhas.length > 1 ? `${velhas.length} respostas têm` : "uma resposta tem"} mais de duas semanas. Olhe de novo. <button class="botao" data-j-b="conferi">Olhei, continua igual</button></div>` : ""}
        ${Object.entries(d.partes).map(([parte, nome]) => `<fieldset class="jogo-parte"><legend>${esc(nome)} <small>peso ${d.pesos[parte]}</small></legend>
          ${d.perguntas.filter((q) => q.parte === parte).map((q) => `<div class="jogo-pergunta"><div><span>${esc(q.texto)}${velhas.includes(q.id) ? " <em>(olhe de novo)</em>" : ""}</span>
            ${q.onde ? `<button class="botao fantasma" data-j-onde="${q.onde}">${icone("link")} ${NOMES_ONDE[q.onde]}</button>` : ""}</div>
            <div class="abas" role="group" aria-label="${esc(q.texto)}">${q.opcoes.map(([v, t]) => `<button class="aba ${r.respostas[q.id] === v ? "ativa" : ""}" data-j-q="${q.id}" data-v="${v}" aria-pressed="${r.respostas[q.id] === v}">${esc(t)}</button>`).join("")}</div></div>`).join("")}</fieldset>`).join("")}
        <div class="linha"><button class="botao principal" data-j-b="guardar">Guardar</button><button class="botao" data-j-b="cancelar">Cancelar</button>
          <span class="espaco"></span>${r.id ? `<button class="botao fantasma" data-j-b="tirar">${icone("lixo")} Tirar da lista</button>` : ""}</div></div>`;
    };
    const ideia = (x) => {
      const partes = Object.keys(d.partes).map((k) => `${esc(d.partes[k].split(" ")[0])} ${nota(x.partes[k])}`).join(" · ");
      const sub = x.nota == null ? "Responda uma pergunta de cada parte para ver a nota" : x.faltam.length ? `Entre ${x.de} e ${x.ate}: ${x.faltam.length > 1 ? `faltam ${x.faltam.length} respostas` : "falta 1 resposta"}` : "";
      const feito = x.ja_feito ? `O canal já tem ${x.ja_feito.lives > 1 ? `${x.ja_feito.lives} lives` : "1 live"} dele (${decimal(x.ja_feito.horas)} h)` : "Jogo novo no canal";
      return `<div class="jogo-item"><b class="jogo-nota ${x.nota != null && x.nota >= d.boa ? "boa" : ""}" aria-label="Nota ${x.nota == null ? "ainda sem valor" : x.nota}">${nota(x.nota)}</b>
        <div class="jogo-nome"><strong>${esc(x.jogo)}</strong>${x.ideia ? `<span>${esc(x.ideia)}</span>` : ""}<small>${partes}</small><small>${[sub, feito, x.velhas.length ? "vale olhar de novo" : ""].filter(Boolean).map(esc).join(" · ")}</small></div>
        <button class="botao" data-j-abrir="${x.id}">${icone("editar")} ${x.nota == null ? "Responder" : "Mudar"}</button>
        <button class="botao" data-j-prever="${x.id}" ${x.nota == null ? "disabled" : ""}>Vou gravar</button></div>${est.aberta === x.id ? formulario() : ""}`;
    };
    const previsao = (p) => {
      const foi = p.resultado || p.do_canal, lado = foi && foi.lado;
      const views = foi && foi.views != null ? `${numero(foi.views)} views em 28 dias` : "";
      const como = lado ? [d.resultados[lado], views, p.resultado ? "" : "pelos números do canal"].filter(Boolean).join(" · ") : p.cobrar ? "Já passaram 28 dias: diga como foi" : p.saiu_em ? `Saiu em ${p.saiu_em.split("-").reverse().join("/")}. O resultado vale 28 dias depois.` : "O vídeo ainda não saiu";
      const forma = est.aberta === p.id ? `<div class="jogo-form"><div class="linha"><input class="campo" data-p="link" value="${esc(p.video ? `https://youtu.be/${p.video}` : "")}" placeholder="Link do vídeo (opcional)" aria-label="Link do vídeo">
          <label class="jogo-data">Saiu em <input class="campo" type="date" data-p="saiu_em" max="${d.hoje}" value="${esc(p.saiu_em)}"></label></div>
        <div class="linha"><div class="abas">${Object.entries(d.resultados).map(([v, t]) => `<button class="aba ${est.lado === v ? "ativa" : ""}" data-p-lado="${v}" aria-pressed="${est.lado === v}">${esc(t)}</button>`).join("")}</div>
          <input class="campo jogo-views" data-p="views" inputmode="numeric" value="${p.resultado && p.resultado.views != null ? p.resultado.views : ""}" placeholder="Views em 28 dias" aria-label="Views em 28 dias"></div>
        <div class="linha"><button class="botao principal" data-j-b="anotar">Guardar</button><button class="botao" data-j-b="cancelar">Cancelar</button><span class="espaco"></span><button class="botao fantasma" data-j-b="tirar">${icone("lixo")} Tirar da lista</button></div></div>` : "";
      return `<div class="jogo-item"><b class="jogo-nota ${p.nota >= d.boa ? "boa" : ""}">${p.nota}</b><div class="jogo-nome"><strong>${esc(p.jogo)}</strong>${p.ideia ? `<span>${esc(p.ideia)}</span>` : ""}
        <small>previsão de ${p.em.split("-").reverse().join("/")}</small><small ${p.cobrar ? 'class="cobrar"' : ""}>${esc(como)}</small></div>
        <button class="botao" data-j-foi="${p.id}">${p.cobrar || lado ? "Como foi" : "Pôr o vídeo"}</button></div>${forma}`;
    };
    const pesos = () => `<div class="jogo-form"><p class="sub">Quanto cada parte vale na nota. As previsões já feitas não mudam.</p>
      <div class="jogo-pesos">${Object.entries(d.partes).map(([k, nome]) => `<label>${esc(nome)}<input class="campo" type="number" min="0" max="100" data-peso="${k}" value="${d.pesos[k]}"></label>`).join("")}</div>
      <div class="linha"><button class="botao principal" data-j-b="pesos-guardar">Guardar pesos</button>${d.de_fabrica ? "" : '<button class="botao" data-j-b="pesos-voltar">Voltar aos do Studio</button>'}<button class="botao" data-j-b="cancelar">Cancelar</button></div></div>`;
    const desenhar = () => {
      const topo = el.querySelector(".jogo-corpo") ? el.querySelector(".jogo-corpo").scrollTop : 0;
      el.innerHTML = `<div class="jogo-corpo"><datalist id="jogos-feitos">${d.jogos.map((j) => `<option value="${esc(j)}">`).join("")}</datalist>
        <p class="sub">A nota soma as suas respostas. Ela ajuda a comparar ideias, não garante views. Se você está doido para jogar um jogo, isso também conta.</p>
        <div class="linha"><button class="botao principal" data-j-b="nova">Nova ideia</button><button class="botao" data-j-b="pesos">Mudar os pesos</button></div>
        ${est.pesos ? pesos() : ""}${est.aberta === "nova" ? formulario() : ""}
        <section><h3>Ideias</h3>${d.ideias.map(ideia).join("") || '<div class="nada">Nenhuma ideia ainda. Comece com dois ou três jogos que você está pensando em gravar.</div>'}</section>
        ${d.previsoes.length ? `<section><h3>A nota acertou?</h3><p class="sub">${esc(d.acertos.texto)}</p>${d.previsoes.map(previsao).join("")}</section>` : ""}</div>`;
      el.querySelector(".jogo-corpo").scrollTop = topo;
    };
    const fechar = () => { est.aberta = null; est.rascunho = null; est.pesos = false; };
    const receber = (r) => { if (!r || !el.isConnected) return false; d = r; fechar(); desenhar(); return true; };
    const lerCampos = () => { for (const n of ["jogo", "ideia"]) { const c = el.querySelector(`[data-j="${n}"]`); if (c && est.rascunho) est.rascunho[n] = c.value; } };
    const valor = (n) => el.querySelector(`[data-p="${n}"]`).value;
    desenhar();
    el.onclick = async (e) => {
      const alvo = (s) => e.target.closest(s), q = alvo("[data-j-q]"), onde = alvo("[data-j-onde]"), lado = alvo("[data-p-lado]");
      const acha = (b, campo, lista) => lista.find((x) => x.id === b.dataset[campo]);
      lerCampos();
      if (q) {
        const { jQ: id, v } = q.dataset, r = est.rascunho.respostas;
        r[id] = r[id] === v ? "" : v; // clicar de novo tira a resposta
        q.parentElement.querySelectorAll(".aba").forEach((b) => { const sim = b.dataset.v === r[id]; b.classList.toggle("ativa", sim); b.setAttribute("aria-pressed", sim); });
        return;
      }
      if (onde) return api("jogos_pesquisar", { onde: onde.dataset.jOnde, jogo: est.rascunho.jogo });
      if (lado) { est.lado = est.lado === lado.dataset.pLado ? "" : lado.dataset.pLado; lado.parentElement.querySelectorAll(".aba").forEach((b) => { const sim = b.dataset.pLado === est.lado; b.classList.toggle("ativa", sim); b.setAttribute("aria-pressed", sim); }); return; }
      const abrir = alvo("[data-j-abrir]"), prever = alvo("[data-j-prever]"), foi = alvo("[data-j-foi]"), b = alvo("[data-j-b]");
      if (abrir) { const x = acha(abrir, "jAbrir", d.ideias); fechar(); est.aberta = x.id; est.rascunho = { ...x, respostas: { ...x.respostas } }; return desenhar(); }
      if (foi) { const x = acha(foi, "jFoi", d.previsoes); fechar(); est.aberta = x.id; est.lado = x.resultado ? x.resultado.lado : ""; return desenhar(); }
      if (prever) {
        const x = acha(prever, "jPrever", d.ideias);
        if (!(await app.dialogo.confirmar({ titulo: `Gravar ${x.jogo}?`, texto: `A nota ${x.nota} fica guardada como previsão e não muda mais. 28 dias depois do vídeo, o Studio compara com o que aconteceu.`, sim: "Vou gravar" }))) return;
        return receber(await api("jogos_prever", { id: x.id }));
      }
      if (!b) return;
      const o = b.dataset.jB;
      if (o === "nova") { fechar(); est.aberta = "nova"; est.rascunho = { id: "", jogo: "", ideia: "", respostas: {} }; desenhar(); return el.querySelector('[data-j="jogo"]').focus(); }
      if (o === "pesos") { const estava = est.pesos; fechar(); est.pesos = !estava; return desenhar(); }
      if (o === "cancelar") { fechar(); return desenhar(); }
      if (o === "guardar") { const { id, jogo, ideia: texto, respostas } = est.rascunho; return receber(await api("jogos_guardar", { id, jogo, ideia: texto, respostas })); }
      if (o === "conferi") return receber(await api("jogos_conferi", { id: est.aberta }));
      if (o === "anotar") return receber(await api("jogos_anotar", { id: est.aberta, link: valor("link"), saiu_em: valor("saiu_em"), views: valor("views"), resultado: est.lado }));
      if (o === "pesos-voltar") return receber(await api("jogos_pesos", { pesos: null }));
      if (o === "pesos-guardar") return receber(await api("jogos_pesos", { pesos: Object.fromEntries([...el.querySelectorAll("[data-peso]")].map((c) => [c.dataset.peso, c.value])) }));
      if (o === "tirar" && await app.dialogo.confirmar({ titulo: "Tirar da lista?", texto: "As respostas e a previsão deste jogo somem.", sim: "Tirar", perigo: true })) receber(await api("jogos_tirar", { id: est.aberta }));
    };
  },
});
