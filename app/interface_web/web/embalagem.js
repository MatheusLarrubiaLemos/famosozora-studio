// EMBALAGEM: na revisao antes de publicar, os avisos do revisor e a janela de sugestoes (5 titulos com a prova, o resumo
// revisado e 3 thumbs, tambem no tamanho em que aparecem no celular). Nada muda sem o clique do dono.
"use strict";

/** Os avisos do revisor sobre um video da revisao (HTML). */
function achadosDoRevisor(it) {
  if (!it.achados.length) return "";
  const erros = it.achados.filter((a) => a.troca), outros = it.achados.filter((a) => !a.troca);
  const linhas = outros.map((a) => `<li class="${a.nivel === "para" ? "para" : ""}">${esc(a.texto)}</li>`);
  if (erros.length) {
    const mostra = erros.slice(0, 5).map((a) => `“${esc(a.trecho)}” → “${esc(a.troca)}”`).join(", ");
    linhas.push(`<li>Português: ${mostra}${erros.length > 5 ? ` e mais ${erros.length - 5}` : ""}. <button class="botao" data-corrigir>Corrigir</button></li>`);
  }
  return `<ul class="aviso-amarelo emb-achados">${linhas.join("")}</ul>`;
}

/** O bloco da thumb na revisao: como ela aparece na lista do celular (168 pontos de largura). */
function thumbNaRevisao(it) {
  if (!it.thumb) return "";
  return `<div class="emb-celular"><img src="${arq(it.thumb)}" alt="A thumb no tamanho do celular"><small>no celular</small></div>`;
}

Object.assign(Janelas.prototype, {
  /** Por cima da revisao: ela continua aberta embaixo. usar(revisao) redesenha a revisao com o que foi escolhido. */
  async sugestoesDaRevisao(id, item, usar) {
    const app = this.app, quem = { id, item }, fundo = document.createElement("div");
    fundo.className = "emb-fundo";
    fundo.innerHTML = `<div class="emb-janela" role="dialog" aria-modal="true" aria-label="Sugestões de título e thumb" tabindex="-1">
      <div class="emb-topo"><h2>Sugestões de título e thumb</h2><button class="botao icone" data-x aria-label="Fechar">${icone("fechar")}</button></div>
      <div class="emb-corpo" data-corpo-emb></div></div>`;
    document.body.append(fundo);
    const corpo = fundo.querySelector("[data-corpo-emb]"), antes = document.activeElement;
    fundo.firstElementChild.focus();
    const tecla = (e) => { if (e.key === "Escape") { e.stopImmediatePropagation(); e.preventDefault(); fechar(); } };
    const fechar = () => { document.removeEventListener("keydown", tecla, true); fundo.remove(); if (antes && antes.isConnected) antes.focus(); };
    document.addEventListener("keydown", tecla, true);
    const seguir = (tarefa) => { corpo.innerHTML = '<div class="nada"><span class="girando"></span> O Claude está vendo o que acontece no vídeo. Leva uns minutos; pode fechar esta janela.</div>';
      app.tarefas.seguir(tarefa, () => { if (fundo.isConnected) desenhar(); }); };
    const pedir = async () => { const r = await api("embalagem_pedir", quem); if (r) seguir(r.tarefa); };
    const desenhar = async () => {
      const r = await api("embalagem_ver", quem);
      if (!r) return fechar();
      if (r.tarefa_rodando) return seguir(r.tarefa_rodando);
      const s = r.sugestoes, vez = Date.now(); // “Fazer outras” grava com o mesmo nome: sem isto apareceria a velha
      if (!s.titulos) {
        corpo.innerHTML = `<div class="emb-comeco"><p>O Claude lê o que acontece no vídeo e escreve 5 títulos, cada um com a frase que prova que aquilo acontece, e um resumo para a descrição. O Studio monta 3 thumbs com quadros do próprio vídeo.</p>
          <button class="botao principal" data-pedir>Fazer as sugestões</button></div>`;
        return;
      }
      const titulos = s.titulos.map((t, n) => `<div class="emb-titulo"><div><strong>${esc(t.titulo)}</strong><small>Prova: “${esc(t.prova)}”${t.por_que ? ` · ${esc(t.por_que)}` : ""}</small></div>
        <button class="botao" data-usar="titulo" data-n="${n}">Usar</button></div>`).join("");
      const thumbs = s.thumbs.map((t, n) => `<figure class="emb-thumb"><img src="${arq(t.arquivo)}&v=${vez}" alt="Thumb ${n + 1}${t.texto ? `: ${esc(t.texto)}` : ""}">
        <figcaption><img src="${arq(t.arquivo)}&v=${vez}" alt=""><div><small>${t.no_video != null ? `Aos ${tempoTxt(t.no_video, true)}` : ""}${t.ideia ? `${t.no_video != null ? ": " : ""}${esc(t.ideia)}` : ""}</small>
          ${t.parecida ? `<small class="emb-parecida">Parecida com a de “${esc(t.parecida)}”</small>` : ""}<button class="botao" data-usar="thumb" data-n="${n}">Usar</button></div></figcaption></figure>`).join("");
      corpo.innerHTML = `${s.aviso ? `<div class="aviso-amarelo">${esc(s.aviso)}</div>` : ""}
        ${titulos ? `<h3>Títulos</h3><div class="emb-titulos">${titulos}</div>` : ""}
        ${thumbs ? `<h3>Thumbs</h3><div class="emb-thumbs">${thumbs}</div>` : ""}
        ${s.resumo ? `<h3>Começo da descrição</h3><div class="emb-titulo"><p>${esc(s.resumo)}</p><button class="botao" data-usar="resumo">Usar</button></div>` : ""}
        <div class="linha"><button class="botao fantasma" data-pedir>${icone("de_novo")} Fazer outras</button></div>`;
    };
    fundo.onclick = async (e) => {
      if (e.target === fundo || e.target.closest("[data-x]")) return fechar();
      if (e.target.closest("[data-pedir]")) return pedir();
      const b = e.target.closest("[data-usar]");
      if (!b) return;
      const r = await api("embalagem_usar", { ...quem, qual: b.dataset.usar, n: Number(b.dataset.n || 0) });
      if (!r) return;
      usar(r.revisao);
      fundo.querySelectorAll(`[data-usar="${b.dataset.usar}"]`).forEach((x) => { x.textContent = x === b ? "Usando" : "Usar"; x.classList.toggle("principal", x === b); });
    };
    desenhar();
  },

  /** As descricoes dos videos antigos: o que muda em cada um, e so muda o que for marcado. */
  async correcoesDoCanal(depois) {
    const app = this.app, el = this.abrir({ titulo: "Arrumar as descrições", tamanho: "g", aoFechar: depois,
      sub: "Só a descrição muda, e só nos vídeos que você marcar. O texto de antes fica guardado 30 dias para desfazer." });
    el.innerHTML = `<div class="relacionados emb-correcoes"></div><footer class="janela-pe"><button class="botao" data-b="marcar">Marcar todos</button><span class="espaco"></span>
      <button class="botao" data-b="dispensar">Não precisa</button><button class="botao" data-b="pedir">Pedir ao Claude</button><button class="botao principal" data-b="aplicar">Arrumar</button></footer>`;
    const corpo = el.querySelector(".emb-correcoes"), botao = (n) => el.querySelector(`[data-b="${n}"]`);
    let d = { itens: [], feitas: [] }, marcados = new Set();
    const mudaveis = () => d.itens.filter((i) => i.trocas.length || i.proximo);
    const contar = () => {
      const sel = d.itens.filter((i) => marcados.has(i.codigo)), n = sel.filter((i) => i.trocas.length || i.proximo).length;
      botao("aplicar").classList.toggle("escondida", !d.pode);
      botao("pedir").classList.toggle("principal", !d.pode);
      botao("aplicar").textContent = d.rodando ? "Arrumando..." : n ? `Arrumar (${n})` : "Arrumar";
      botao("aplicar").disabled = !n || d.rodando;
      botao("pedir").disabled = !n;
      botao("dispensar").disabled = !sel.length;
      botao("marcar").disabled = !mudaveis().length;
      corpo.querySelectorAll("[data-c]").forEach((x) => { x.checked = marcados.has(x.dataset.c); });
    };
    const ler = async () => {
      const r = await api("canal_correcoes");
      if (!r || !el.isConnected) return;
      d = r;
      marcados = new Set([...marcados].filter((c) => d.itens.some((i) => i.codigo === c)));
      const linha = (i) => `<label class="emb-correcao"><input type="checkbox" data-c="${esc(i.codigo)}"><div><strong>${esc(i.titulo)}</strong>
        ${i.trocas.length ? `<span>${i.trocas.map((t) => `<del>${esc(t.de)}</del> <ins>${esc(t.para)}</ins>`).join(" · ")}</span>` : ""}
        ${i.proximo ? `<span>Entra o link do próximo episódio: ${esc(i.proximo.replace("https://", ""))}</span>` : ""}
        ${i.aviso ? `<span class="emb-parecida">Fala mal do próprio vídeo: “${esc(i.aviso.replace(/[.!]+$/, ""))}”. Reescreva no YouTube Studio. <button class="botao" data-abrir="${esc(i.codigo)}">Abrir</button></span>` : ""}</div></label>`;
      corpo.innerHTML = (d.itens.length ? d.itens.map(linha).join("") : '<div class="vazio-tabela">Nenhuma descrição para arrumar.</div>')
        + (d.feitas.length ? `<h3>Já arrumadas</h3>${d.feitas.map((f) => `<div class="emb-titulo"><span>${esc(f.titulo)}</span><button class="botao" data-desfazer="${esc(f.codigo)}">Desfazer</button></div>`).join("")}` : "");
      contar();
    };
    corpo.onclick = async (e) => {
      const abrir = e.target.closest("[data-abrir]"), volta = e.target.closest("[data-desfazer]");
      if (abrir) { e.preventDefault(); window.open(`https://studio.youtube.com/video/${abrir.dataset.abrir}/edit`, "_blank"); return; }
      if (!volta) return;
      if (!(await app.dialogo.confirmar({ titulo: "Desfazer a correção", texto: "A descrição deste vídeo volta no canal ao texto de antes.", sim: "Desfazer" }))) return;
      const r = await api("canal_corrigir", { fazer: "desfazer", codigos: [volta.dataset.desfazer] });
      if (r) app.avisar(r.texto, "ok");
      ler();
    };
    corpo.onchange = (e) => { const c = e.target.dataset.c; if (c) { e.target.checked ? marcados.add(c) : marcados.delete(c); contar(); } };
    el.querySelector(".janela-pe").onclick = async (e) => {
      const b = e.target.closest("[data-b]");
      if (!b) return;
      const fazer = b.dataset.b;
      if (fazer === "marcar") { marcados = new Set(mudaveis().map((i) => i.codigo)); return contar(); }
      const sel = d.itens.filter((i) => marcados.has(i.codigo) && (fazer === "dispensar" || i.trocas.length || i.proximo));
      if (fazer !== "dispensar") {
        const lista = sel.slice(0, 8).map((i) => i.titulo).concat(sel.length > 8 ? [`e mais ${sel.length - 8}`] : []);
        if (!(await app.dialogo.confirmar({ titulo: "Mudar no canal", sim: fazer === "pedir" ? "Pedir ao Claude" : "Arrumar", lista,
          texto: `${fazer === "pedir" ? "O Claude abre o YouTube Studio no seu Chrome e muda" : "O Studio muda"} só a descrição ${sel.length === 1 ? "deste vídeo" : `destes ${sel.length} vídeos`}:` }))) return;
      }
      const r = await api("canal_corrigir", { fazer, codigos: sel.map((i) => i.codigo) });
      if (!r) return;
      marcados = new Set();
      if (r.tarefa) app.tarefas.seguir(r.tarefa, ler);
      else if (fazer === "pedir") await app.dialogo.mostrar({ titulo: "Pedido mandado", texto: r.texto });
      else app.avisar(r.texto, "ok");
      ler();
    };
    ler();
  },

  /** Titulo, descricao e thumb para a live que ainda vai acontecer. O dono copia para o YouTube. */
  async pacoteDaLive() {
    const app = this.app, el = this.abrir({ titulo: "Preparar a live", sub: "Diga o que vai acontecer. O título sai com o jogo e o desafio, sem inventar nada.", tamanho: "g" });
    el.innerHTML = `<div class="emb-corpo emb-live"><div class="linha"><input class="campo" data-l="jogo" list="emb-jogos" placeholder="Jogo" aria-label="Jogo"><datalist id="emb-jogos"></datalist>
        <input class="campo" data-l="com" placeholder="Com quem (opcional)" aria-label="Com quem"></div>
      <textarea class="campo" data-l="desafio" rows="2" aria-label="O que vai acontecer" placeholder="O que vai acontecer. Ex.: zerar sem usar poção, 1ª vez no mapa novo"></textarea>
      <div class="linha"><button class="botao principal" data-pedir>Fazer o pacote</button></div><div data-pronto></div></div>`;
    const campo = (n) => el.querySelector(`[data-l="${n}"]`), pronto = el.querySelector("[data-pronto]");
    let p = {};
    const seguir = (id) => { el.querySelector("[data-pedir]").disabled = true; pronto.innerHTML = '<div class="nada"><span class="girando"></span> Escrevendo os títulos e montando as thumbs...</div>';
      app.tarefas.seguir(id, () => { if (el.isConnected) ler(); }); };
    const ler = async () => {
      const r = await api("live_ver");
      if (!r || !el.isConnected) return;
      el.querySelector("[data-pedir]").disabled = false;
      el.querySelector("datalist").innerHTML = r.jogos.map((j) => `<option value="${esc(j)}">`).join("");
      if (r.tarefa_rodando) return seguir(r.tarefa_rodando);
      p = r.pacote;
      if (!p.titulos) { pronto.innerHTML = ""; return; }
      for (const n of ["jogo", "desafio", "com"]) if (!campo(n).value) campo(n).value = p[n] || "";
      const copiar = (o, n) => `<button class="botao" data-copiar="${o}" data-n="${n}">${icone("copiar")} Copiar</button>`;
      pronto.innerHTML = `${p.aviso ? `<div class="aviso-amarelo">${esc(p.aviso)}</div>` : ""}
        ${p.titulos.length ? `<h3>Títulos</h3><div class="emb-titulos">${p.titulos.map((t, n) => `<div class="emb-titulo"><div><strong>${esc(t.titulo)}</strong><small>${esc(t.por_que)}</small></div>${copiar("titulo", n)}</div>`).join("")}</div>` : ""}
        ${p.thumbs.length ? `<h3>Thumbs</h3><div class="emb-thumbs">${p.thumbs.map((t) => `<figure class="emb-thumb"><img src="${arq(t.arquivo)}&v=${Date.now()}" alt="${esc(t.texto || "Thumb")}"><figcaption><small>${esc(t.ideia)}</small></figcaption></figure>`).join("")}</div>
          <div class="linha"><button class="botao" data-pasta>${icone("pasta")} Abrir a pasta das thumbs</button></div>` : ""}
        <h3>Descrição</h3><div class="emb-titulo"><p class="emb-texto">${esc(p.descricao)}</p>${copiar("descricao", 0)}</div>
        <h3>Antes de abrir a live</h3><ul class="emb-antes"><li>Ligue o modo streamer do jogo, se ele tiver: música com dono pode calar ou bloquear a gravação.</li><li>Convidado menor de idade? Pare e confira a regra de hoje do YouTube no Brasil.</li><li>O título e a thumb mostram só o que vai acontecer mesmo.</li></ul>`;
    };
    el.onclick = async (e) => {
      const c = e.target.closest("[data-copiar]");
      if (c) { await copiarTexto(c.dataset.copiar === "titulo" ? p.titulos[Number(c.dataset.n)].titulo : p.descricao); return app.avisar("Copiado.", "ok"); }
      if (e.target.closest("[data-pasta]")) return api("live_pasta");
      if (!e.target.closest("[data-pedir]")) return;
      const r = await api("live_pedir", { jogo: campo("jogo").value, desafio: campo("desafio").value, com: campo("com").value });
      if (r) seguir(r.tarefa);
    };
    ler();
  },

  /** O que falta nos videos longos que ja sairam e so da para fazer no site do YouTube. */
  async acabamentos(depois) {
    const app = this.app, el = this.abrir({ titulo: "Acabamento dos vídeos longos", tamanho: "m", aoFechar: depois,
      sub: "A tela final e o teste de thumbs só existem no site do YouTube. O Claude faz por você no Chrome, ou você marca o que já fez." });
    el.innerHTML = `<div class="relacionados emb-correcoes"></div><footer class="janela-pe"><button class="botao" data-b="dispensado">Não precisa</button><span class="espaco"></span>
      <button class="botao" data-b="feito">Já fiz</button><button class="botao principal" data-b="pedir">Pedir ao Claude</button></footer>`;
    const corpo = el.querySelector(".emb-correcoes");
    const marcados = () => { const m = {}; corpo.querySelectorAll("input:checked").forEach((x) => { (m[x.dataset.c] ||= []).push(x.dataset.passo); }); return m; };
    const contar = () => el.querySelectorAll("[data-b]").forEach((b) => { b.disabled = !corpo.querySelector("input:checked"); });
    const ler = async () => {
      const r = await api("acabamento");
      if (!r || !el.isConnected) return;
      corpo.innerHTML = r.itens.map((i) => `<div class="emb-correcao sem-clique"><div><strong>${esc(i.titulo)}</strong>
        ${i.faltam.map((f) => `<label><input type="checkbox" checked data-c="${esc(i.codigo)}" data-passo="${f.passo}"> ${esc(f.nome)}</label>`).join("")}</div></div>`).join("") || '<div class="vazio-tabela">Nada faltando.</div>';
      contar();
    };
    corpo.onchange = contar;
    el.querySelector(".janela-pe").onclick = async (e) => {
      const b = e.target.closest("[data-b]");
      if (!b) return;
      const fazer = b.dataset.b;
      if (fazer === "pedir" && !(await app.dialogo.confirmar({ titulo: "Pedir ao Claude", sim: "Pedir ao Claude", texto: "O Claude abre o YouTube Studio no seu Chrome e faz só os passos marcados. Título, descrição e data ficam como estão." }))) return;
      const r = await api("acabamento_fazer", { fazer, marcados: marcados() });
      if (!r) return;
      if (fazer === "pedir") await app.dialogo.mostrar({ titulo: "Pedido mandado", texto: r.texto });
      ler();
    };
    ler();
  },
});
