// QUALIDADE (Configuracoes > Qualidade): o KIT OURO (um Short por vez, bom ou ruim, com uma frase do porque) e o
// pedido de COMPARAR a versao anterior com a nova. O motor e interface_web/qualidade.py. Entra na classe Janelas.
"use strict";

Object.assign(Janelas.prototype, {
  // ==================================================================== KIT OURO
  async kitOuro() {
    const r = await api("kit_abrir");
    if (!r) return;
    let { fila, resumo } = r, k = 0, ocupado = false;
    const escrevendo = (e) => ["TEXTAREA", "INPUT"].includes(e.target.tagName);
    const el = this.abrir({
      titulo: "Shorts bons e ruins (kit ouro)", tamanho: "g",
      sub: `Marque uns ${resumo.meta} bons e uns ${resumo.meta} ruins, com uma frase do porquê. É com eles que o Studio vai conferir se a nota dos cortes separa mesmo o bom do ruim.`,
      tecla: (e) => {
        if (e.ctrlKey || e.altKey || e.metaKey) return;
        if (escrevendo(e)) { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.target.blur(); } return; }
        const acao = { b: "bom", r: "ruim", p: "pulado", z: "desfazer", " ": "tocar" }[e.key.toLowerCase()];
        if (!acao) return;
        e.preventDefault();
        fazer(acao);
      },
    });
    const barra = (n, texto, cor) => `<div class="kit-conta"><span><b>${n}</b> ${texto}</span><div class="barra"><div class="barra-cheia" style="width:${Math.min(100, 100 * n / resumo.meta)}%;background:var(${cor})"></div></div></div>`;
    const desenhar = (porque = "") => {
      const s = fila[k];
      el.innerHTML = `<div class="kit"><div class="kit-video">${s
        ? `<video src="${arq(s.video)}" controls autoplay loop playsinline></video>`
        : `<div class="nada">${resumo.bons + resumo.ruins ? "Acabaram os Shorts para marcar." : "Ainda não tem Short pronto para marcar. Gere os Shorts de um vídeo e volte aqui."}</div>`}</div>
        <div class="kit-lado">
          <div class="kit-contas" role="status">${barra(resumo.bons, resumo.bons === 1 ? "bom" : "bons", "--verde")}${barra(resumo.ruins, resumo.ruins === 1 ? "ruim" : "ruins", "--vermelho")}</div>
          ${resumo.completo ? '<div class="ok">Já dá para usar! Quanto mais você marcar, melhor.</div>' : ""}
          ${s ? `<div><h3>${esc(s.titulo)}</h3><div class="sub">${esc(s.projeto)} · Short ${s.numero}</div></div>
          <label class="rotulo-campo" for="kit-porque">Por quê?</label>
          <textarea class="campo" id="kit-porque" rows="3" placeholder="Ex.: a reação prende logo no começo. Ou: demora para acontecer alguma coisa.">${esc(porque)}</textarea>
          <div class="kit-botoes"><button class="botao kit-bom" data-b="bom">BOM <small>B</small></button>
            <button class="botao kit-ruim" data-b="ruim">RUIM <small>R</small></button></div>` : ""}
          <div class="linha">${s ? '<button class="botao" data-b="pulado">Pular <small>P</small></button>' : ""}
            <button class="botao fantasma" data-b="desfazer">Desfazer o último <small>Z</small></button></div>
          ${s ? '<div class="sub">Julgue como quem está rolando o feed: você assistiria até o fim? Escrevendo a frase, aperte Enter e depois B ou R.</div>' : ""}
        </div></div>`;
    };
    const fazer = async (acao) => {
      const video = el.querySelector("video");
      if (acao === "tocar") { if (video) { if (video.paused) video.play(); else video.pause(); } return; }
      if (ocupado || (acao !== "desfazer" && !fila[k])) return;
      ocupado = true;
      try {
        if (acao === "desfazer") {
          const d = await api("kit_desfazer");
          if (!d) return;
          if (!d.item) return this.app.avisar("Não tem nada para desfazer.");
          const novo = await api("kit_abrir");  // o Short voltou para a fila: mostra ele de novo, com a frase
          if (!novo) return;
          const volta = novo.fila.find((s) => s.id === d.item.id);
          fila = volta ? [volta, ...novo.fila.filter((s) => s !== volta)] : novo.fila;
          resumo = novo.resumo; k = 0;
          desenhar(volta ? d.item.porque : "");
        } else {
          const d = await api("kit_marcar", { id: fila[k].id, valor: acao, porque: el.querySelector("#kit-porque").value });
          if (!d) return;
          resumo = d.resumo; k += 1;
          desenhar();
        }
      } finally { ocupado = false; }
    };
    el.onclick = (e) => { const b = e.target.closest("[data-b]"); if (b) { b.blur(); fazer(b.dataset.b); } };
    desenhar();
  },

  // ==================================================================== COMPARAR COM A VERSAO ANTERIOR
  async compararVersoes() {
    const o = await api("qualidade_opcoes");
    if (!o) return;
    const el = this.abrir({ titulo: "Comparar com a versão anterior", tamanho: "p",
      sub: `O Studio faz o mesmo material duas vezes: com a ${o.antes} e com esta versão. No fim abre uma página para você ver qual ficou melhor.` });
    const caixas = (p) => p.materiais.map((m) => `<label class="opcao"><input type="checkbox" data-m="${m}" checked><span>${esc(o.nomes[m])}${m === "episodio" ? "<small>Os primeiros 10 minutos</small>" : ""}</span></label>`).join("");
    el.innerHTML = `<div class="kit-comparar"><label class="rotulo-campo" for="q-projeto">Projeto</label>
      <select class="campo" id="q-projeto">${o.projetos.map((p) => `<option>${esc(p.nome)}</option>`).join("")}</select>
      <div class="rotulo-campo">O que comparar</div><div data-caixas>${caixas(o.projetos[0])}</div>
      <label class="linha-numero"><span>Quantos Shorts</span><select class="campo medio" id="q-shorts"><option value="6">Os 6 de maior nota</option><option value="0">Todos</option></select></label>
      <div class="sub">Demora: é o tempo de gerar tudo duas vezes. Dá para fechar o Studio no meio: pedindo a mesma comparação de novo, ela continua de onde parou. Nada muda nos seus projetos.</div></div>
      <footer class="janela-pe"><span class="espaco"></span><button class="botao" data-b="cancelar">Cancelar</button><button class="botao principal" data-b="comparar">Comparar</button></footer>`;
    const projeto = el.querySelector("#q-projeto");
    projeto.onchange = () => { el.querySelector("[data-caixas]").innerHTML = caixas(o.projetos[projeto.selectedIndex]); };
    el.onclick = async (e) => {
      const b = e.target.closest("[data-b]");
      if (!b) return;
      if (b.dataset.b === "cancelar") return this.fechar();
      const materiais = [...el.querySelectorAll("[data-m]:checked")].map((c) => c.dataset.m);
      const r = await api("qualidade_comparar", { projeto: projeto.value, materiais, shorts: Number(el.querySelector("#q-shorts").value) });
      if (r) { this._fecharJa(); this.app.avisar("Comparando. Acompanhe em Rodando agora; no fim a página abre sozinha no navegador.", "info"); }
    };
  },
});
