// O LOTE DE SHORTS (1.30.0): escolher varios videos e gerar os Shorts de todos, um depois do outro, sem o Studio
// perguntar mais nada; e a janela que acompanha (pausar, cancelar, tentar de novo o que deu erro). Pode fechar a
// janela: o lote continua e aparece em "Rodando agora". O motor e interface_web/lote.py. Entra na classe Janelas.
"use strict";

Object.assign(Janelas.prototype, {
  /** Abre o que fizer sentido: o lote que esta rodando ou a escolha dos videos. */
  async lote() {
    const e = await api("lote_estado");
    if (e && e.lote && !e.lote.acabou) return this.acompanharLote(e.lote);
    const d = await api("lote_opcoes");
    if (!d) return;
    if (!d.videos.length) return this.app.avisar("Ainda não tem projeto para pôr no lote. Adicione uma live primeiro.", "aviso");
    this._prepararLote(d);
  },

  async retomarLote() {
    const escolha = await this.app.dialogo.escolher({ titulo: "Lote de Shorts parado", texto: "O Studio fechou no meio do lote. O que já ficou pronto está guardado: dá para continuar de onde parou.",
      opcoes: [{ valor: "descartar", texto: "Não continuar" }, { valor: "retomar", texto: "Continuar o lote", tipo: "principal" }] });
    if (!escolha) return;
    const r = await api(`lote_${escolha}`);
    if (r && r.lote) this.acompanharLote(r.lote); else this.app.recarregar();
  },

  _prepararLote(d) {
    const app = this.app;
    const est = { lista: d.videos.map((v) => ({ ...v, entra: !v.shorts, refazer: false })) };
    est.lista.sort((a, b) => Number(b.entra) - Number(a.entra));
    const el = this.abrir({ titulo: "Gerar os Shorts de vários vídeos", tamanho: "m", sub: "Rodam na ordem da lista, um depois do outro. Depois de começar, o Studio não pergunta mais nada." });
    const desenhar = () => {
      const sel = est.lista.filter((v) => v.entra), falta = sel.some((v) => v.claude) && !d.claude_ok;
      el.innerHTML = `<div class="lote">
        ${falta ? '<div class="aviso-amarelo">Não achei o Claude Code neste computador, e é ele que escolhe os cortes. Dá para rodar só os vídeos que já têm os cortes.</div>' : ""}
        ${d.falta_camera ? '<div class="aviso-amarelo aviso-com-botao"><span>A câmera ainda não foi marcada: os Shorts saem com o fundo desfocado.</span><button class="botao" data-b="camera">Marcar agora</button></div>' : ""}
        ${d.placa ? "" : '<div class="sub">Este computador não tem placa NVIDIA: transcrever e gerar demora mais.</div>'}
        <div class="lote-lista">${est.lista.map((v, k) => `<div class="lote-linha ${v.entra ? "entra" : ""}" data-k="${k}">
          <label class="opcao"><input type="checkbox" data-entra ${v.entra ? "checked" : ""}><span><strong>${esc(v.nome)}</strong><small>${esc(v.entra && v.shorts && !v.refazer ? "já tem Shorts" : v.plano)}</small></span></label>
          ${v.shorts ? `<label class="opcao lote-refazer" title="Os ${v.shorts} Shorts de agora vão para a Lixeira"><input type="checkbox" data-refazer ${v.refazer ? "checked" : ""}><span>gerar de novo (${v.shorts})</span></label>` : ""}
          <button class="botao fantasma icone" data-mover="-1" title="Subir ${esc(v.nome)}">${icone("subir")}</button><button class="botao fantasma icone" data-mover="1" title="Descer ${esc(v.nome)}">${icone("descer")}</button></div>`).join("")}</div></div>
        <footer class="janela-pe"><span class="sub">${sel.length ? `${sel.length} vídeo${sel.length > 1 ? "s" : ""} no lote` : "Marque os vídeos que entram"}</span><span class="espaco"></span>
          <button class="botao" data-b="cancelar">Cancelar</button><button class="botao principal" data-b="ok" ${sel.length && !falta ? "" : "disabled"}>${icone("tocar")} Começar</button></footer>`;
    };
    el.onchange = (e) => {
      const v = est.lista[e.target.closest("[data-k]").dataset.k];
      if ("refazer" in e.target.dataset) { v.refazer = e.target.checked; v.entra = v.refazer; }
      else { v.entra = e.target.checked; if (v.shorts) v.refazer = v.entra; } // ja tem Shorts: entrar e gerar de novo
      desenhar();
    };
    el.onclick = async (e) => {
      const m = e.target.closest("[data-mover]"), b = e.target.closest("[data-b]");
      if (m) {
        const k = Number(m.closest("[data-k]").dataset.k), para = k + Number(m.dataset.mover);
        if (para >= 0 && para < est.lista.length) { const [x] = est.lista.splice(k, 1); est.lista.splice(para, 0, x); desenhar(); }
        return;
      }
      if (!b) return;
      if (b.dataset.b === "cancelar") return this.fechar();
      if (b.dataset.b === "camera") return this.camera(() => setTimeout(() => this.lote(), 0));
      const sel = est.lista.filter((v) => v.entra), refazer = sel.filter((v) => v.refazer);
      if (refazer.length && !(await app.dialogo.confirmar({ titulo: "Gerar de novo?", perigo: true, sim: "Começar o lote", texto: "Os Shorts de agora destes vídeos vão para a Lixeira (dá para restaurar):", lista: refazer.map((v) => `${v.nome} (${v.shorts})`) }))) return;
      const r = await api("lote_comecar", { nomes: sel.map((v) => v.nome), refazer: refazer.map((v) => v.nome) });
      if (r) this.acompanharLote(r.lote);
    };
    desenhar();
  },

  acompanharLote(lote) {
    const app = this.app;
    let escolhido = null, relogio = null;
    const el = this.abrir({ titulo: "Lote de Shorts", tamanho: "m", sub: "Pode fechar esta janela: o lote continua (veja em Rodando agora). Nada é publicado sozinho.", aoFechar: () => clearInterval(relogio) });
    app.tarefas.comecou("lote");
    const desenhar = () => {
      const l = lote, pausado = l.situacao === "pausado" && !l.acabou;
      const estado = l.acabou ? (l.situacao === "cancelado" ? "Cancelado" : "Pronto") : pausado ? "Pausa quando terminar a etapa de agora" : l.falta || "calculando o tempo que falta...";
      el.innerHTML = `<div class="lote"><div class="lote-geral"><strong>${l.pct}%</strong><span>${esc(estado)} · ${tempoTxt(l.segundos, true)} passados · ${l.shorts} Shorts prontos${l.erros ? ` · ${l.erros} com erro` : ""}</span></div>
        <div class="barra"><div class="barra-cheia" style="width:${l.pct}%"></div></div>
        <div class="lote-lista">${l.videos.map((v) => `<div class="lote-linha etapa-${v.etapa}"><div class="lote-textos"><strong>${esc(v.nome)}</strong><small class="${v.etapa === "erro" ? "erro-linha" : ""}">${esc([v.texto, v.detalhe].filter(Boolean).join(" — "))}</small></div>
          <span class="mono">${v.etapa === "pronto" ? `${v.shorts} Shorts` : ["transcrevendo", "cortando", "renderizando"].includes(v.etapa) ? `${v.pct}%` : ""}</span>
          ${v.shorts && ["pronto", "pulado"].includes(v.etapa) ? `<button class="botao" data-revisar="${esc(v.nome)}">Revisar</button>` : ""}
          ${v.etapa === "erro" && l.acabou ? `<button class="botao" data-tentar="${esc(v.nome)}">Tentar de novo</button>` : ""}</div>`).join("")}</div></div>
        <footer class="janela-pe"><span class="espaco"></span>${l.acabou ? '<button class="botao principal" data-b="fechar">Fechar</button>' : `<button class="botao" data-b="cancelar">Cancelar o lote</button><button class="botao principal" data-b="pausar">${pausado ? "Continuar" : "Pausar"}</button>`}</footer>`;
    };
    const receber = (r) => { if (r && r.lote && el.isConnected) { const novo = JSON.stringify(r.lote); if (novo !== escolhido) { escolhido = novo; lote = r.lote; desenhar(); } if (lote.acabou) clearInterval(relogio); } };
    const acompanhar = () => { clearInterval(relogio); relogio = setInterval(async () => receber(await api("lote_estado", {}, { calado: true })), 1500); };
    el.onclick = async (e) => {
      const rev = e.target.closest("[data-revisar]"), ten = e.target.closest("[data-tentar]"), b = e.target.closest("[data-b]");
      if (rev) return this.revisarShorts(rev.dataset.revisar);
      if (ten) { receber(await api("lote_tentar", { nome: ten.dataset.tentar })); return acompanhar(); }
      if (!b) return;
      if (b.dataset.b === "fechar") return this.fechar();
      if (b.dataset.b === "cancelar" && !(await app.dialogo.confirmar({ titulo: "Cancelar o lote?", perigo: true, sim: "Cancelar o lote", nao: "Deixar rodando", texto: "A etapa de agora para. Os Shorts que já ficaram prontos continuam na pasta de cada vídeo." }))) return;
      receber(await api(`lote_${b.dataset.b}`));
    };
    desenhar();
    acompanhar();
  },

  /** Videos longos > Analisar varias: uma live depois da outra (o motor e interface_web/do_claude.py). */
  analisarVarias(itens) {
    const app = this.app;
    const lista = itens.filter((i) => i.transcrito && !["compilacao", "melhores_serie"].includes(i.tipo));
    if (!lista.length) return app.avisar("Nenhuma live transcrita para analisar.", "aviso");
    const el = this.abrir({ titulo: "Analisar várias lives", tamanho: "m", sub: "Uma depois da outra. Dá para continuar usando o Studio; a revisão é depois, no editor." });
    el.innerHTML = `<div class="lote"><div class="lote-lista">${lista.map((i, k) => `<div class="lote-linha"><label class="opcao"><input type="checkbox" value="${k}"><span><strong>${esc(i.nome)}</strong><small>${esc(i.situacao || "")}</small></span></label></div>`).join("")}</div>
      <label class="opcao"><input type="checkbox" data-sem-claude><span>Sem o Claude (mais rápido, não gasta o limite)</span></label></div>
      <footer class="janela-pe"><span class="espaco"></span><button class="botao" data-b="cancelar">Cancelar</button><button class="botao principal" data-b="ok">Analisar</button></footer>`;
    el.onclick = async (e) => {
      const b = e.target.closest("[data-b]");
      if (!b) return;
      if (b.dataset.b === "cancelar") return this.fechar();
      const nomes = [...el.querySelectorAll("input[value]:checked")].map((c) => lista[Number(c.value)].nome);
      if (await api("analisar_varias", { nomes, sem_claude: el.querySelector("[data-sem-claude]").checked })) { this.fechar(); app.avisar("Analisando as lives. Acompanhe em Rodando agora."); }
    };
  },
});
