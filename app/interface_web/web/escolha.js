// A ESCOLHA DOS SHORTS: todos os trechos avaliados numa live (os que viraram Short, os que ficaram de reserva e os que nao
// passaram), cada um com a nota de 0 a 100 aberta em cinco criterios, a frase que prova a graca, o motivo e o juiz. Daqui se
// troca um Short por outro trecho ou se faz mais um. O motor e interface_web/escolha.py. Entra na classe Janelas.
"use strict";

Object.assign(Janelas.prototype, {
  /** trocarN = o Short que vai sair (0 = so olhar, ou fazer mais um). */
  async escolhaDosShorts(nome, trocarN = 0) {
    const app = this.app;
    let d = await api("escolha_ver", { p: nome });
    if (!d) return;
    const el = this.abrir({ titulo: trocarN ? `Trocar o Short ${trocarN}` : "A escolha dos Shorts", tamanho: "g",
      sub: trocarN ? `${nome} · escolha o trecho que entra no lugar dele` : `${nome} · todos os trechos avaliados, com a nota e o motivo` });
    const grupos = () => {
      const usados = d.candidatos.filter((c) => c.short), livres = d.candidatos.filter((c) => !c.short);
      const g = [["Passaram na nota", livres.filter((c) => c.situacao !== "reprovado")], ["Ficaram de fora", livres.filter((c) => c.situacao === "reprovado")]];
      const shorts = [trocarN ? "Já são Shorts" : "Viraram Short", usados];
      return (trocarN ? [...g, shorts] : [shorts, ...g]).filter(([, lista]) => lista.length);
    };
    let atual = null, tocando = null;
    const achar = (id) => d.candidatos.find((c) => c.id === id);
    const primeiro = () => { const g = grupos(); return g.length ? g[0][1][0].id : null; };
    const item = (c) => `<button class="esc-item ${c.id === atual ? "ativo" : ""}" data-id="${esc(c.id)}">
        <span class="esc-nota ${c.nota >= d.linha && c.situacao !== "reprovado" ? "passou" : ""}">${c.nota ?? "—"}</span>
        <span class="esc-textos"><strong title="${esc(c.titulo)}">${esc(c.titulo)}</strong><small>${esc(c.tempo.split(" a ")[0])} · ${c.segundos} s${c.short ? ` · Short ${c.short}` : ""}</small></span></button>`;
    const situacao = (c) => c.short ? `Este trecho é o Short ${c.short}.`
      : c.situacao === "reprovado" ? `Ficou de fora: ${c.por_que_nao || "não passou na nota"}.`
        : c.situacao === "reserva" ? `De reserva: ${c.por_que_nao}.` : "Passou na nota, mas não é um Short agora.";
    const barra = (p) => `<div class="esc-ponto"><span>${esc(p.nome)}</span><i><b style="width:${p.maximo ? Math.round((100 * p.valor) / p.maximo) : 0}%"></b></i><span class="mono">${Math.round(p.valor)}/${Math.round(p.maximo)}</span></div>`;
    const lado = (c) => `<h3>${esc(c.titulo)}</h3>
        <p class="esc-situacao ${c.situacao === "reprovado" && !c.short ? "fora" : ""}">${esc(situacao(c))}</p>
        <div class="esc-total"><strong>${c.nota ?? "—"}</strong><span class="sub">de 100 · passa com ${d.linha}</span></div>
        <div class="esc-pontos">${c.pontos.map(barra).join("")}</div>
        ${c.prova ? `<div><div class="rotulo-campo">A frase que prova</div><p>“${esc(c.prova)}”</p></div>` : ""}
        ${c.motivo ? `<div><div class="rotulo-campo">Por que ${c.situacao === "reprovado" ? "não" : "sim"}</div><p>${esc(c.motivo)}</p></div>` : ""}
        ${c.juiz ? `<div><div class="rotulo-campo">O juiz</div><p>${esc(c.juiz)}${c.juiz_por_que ? `: ${esc(c.juiz_por_que)}` : ""}</p></div>` : ""}
        ${c.fontes.length ? `<div><div class="rotulo-campo">Quem apontou</div><p>${esc(c.fontes.join(" · "))}</p></div>` : ""}`;
    const desenhar = () => {
      const lista = el.querySelector(".esc-lista"), topo = lista ? lista.scrollTop : 0;
      if (!d.candidatos.length) {
        el.innerHTML = `<div class="esc-vazio"><p>Este vídeo foi escolhido antes de o Studio guardar a nota de cada trecho.</p>
          <p class="sub">Peça os cortes de novo para ver todos os trechos avaliados. Os Shorts que você já gerou, editou ou agendou ficam como estão.</p>
          ${d.sugestoes ? `<button class="botao" data-b="sugestoes" ${d.rodando ? "disabled" : ""}>Dar nota só às ${d.sugestoes} sugestões da série</button>` : ""}</div>`;
        return;
      }
      if (!achar(atual)) atual = primeiro();
      const c = achar(atual);
      if (!lista) {
        el.innerHTML = `<div class="esc"><nav class="esc-lista" aria-label="Trechos avaliados"></nav>
          <div class="esc-meio"><div class="kit-video">${d.video ? "<video data-video controls preload=\"metadata\"></video>" : '<div class="nada">O vídeo desta live não está mais no computador.</div>'}</div><div class="esc-tempo sub" data-tempo></div></div>
          <div class="esc-lado" data-lado></div></div><footer class="janela-pe" data-pe></footer>`;
        ligarVideo();
      }
      el.querySelector(".esc-lista").innerHTML = grupos().map(([titulo, x]) => `<h4>${titulo} <span class="sub">${x.length}</span></h4>${x.map(item).join("")}`).join("");
      el.querySelector(".esc-lista").scrollTop = topo;
      el.querySelector("[data-lado]").innerHTML = lado(c);
      el.querySelector("[data-tempo]").textContent = `${c.tempo} da live · ${c.segundos} segundos${c.virada ? ` · a virada é em ${c.virada}` : ""}`;
      const shorts = d.candidatos.filter((x) => x.short).length;
      const sub = d.rodando ? `Espere “${esc(d.rodando)}” terminar.` : `${d.candidatos.length} trechos avaliados · ${shorts ? `${shorts} ${shorts > 1 ? "são Shorts" : "é Short"}` : "nenhum Short"}. A régua não baixa para preencher o dia.`;
      el.querySelector("[data-pe]").innerHTML = `<span class="sub">${sub}</span><span class="espaco"></span>
        ${d.sugestoes ? `<button class="botao" data-b="sugestoes" ${d.rodando ? "disabled" : ""}>Dar nota às ${d.sugestoes} sugestões da série</button>` : ""}
        <button class="botao ${c.situacao === "reprovado" && !trocarN ? "" : "principal"}" data-b="trocar" ${c.short || d.rodando ? "disabled" : ""}>${c.short ? `Já é o Short ${c.short}` : trocarN ? `Trocar o Short ${trocarN} por este` : "Fazer um Short com este"}</button>`;
    };
    const video = () => el.querySelector("[data-video]");
    const ligarVideo = () => {
      const v = video();
      if (!v) return;
      v.ontimeupdate = () => { if (tocando != null && v.currentTime >= tocando) { v.pause(); tocando = null; } };
      v.src = arq(d.video);
      v.onloadedmetadata = () => irPara(false);
    };
    const irPara = (tocar = true) => {
      const v = video(), c = achar(atual);
      if (!v || !v.readyState || !c) return;
      v.pause();
      v.currentTime = c.inicio;
      tocando = c.fim;
      if (tocar) v.play().catch(() => app.avisar("O player não conseguiu abrir este vídeo aqui.", "aviso"));
    };
    const recarregar = async () => {
      const novo = await api("escolha_ver", { p: nome }, { calado: true });
      if (novo && el.isConnected) { d = novo; desenhar(); }
    };
    const seguir = (r, texto) => {
      app.avisar(texto);
      recarregar();
      app.tarefas.seguir(r.tarefa, (t) => {
        if (el.isConnected) recarregar();
        return false; // o aviso de sempre (terminou, ou o erro) aparece
      });
    };
    el.onclick = async (e) => {
      const it = e.target.closest("[data-id]"), b = e.target.closest("[data-b]");
      if (it) { atual = it.dataset.id; desenhar(); return irPara(); }
      if (!b) return;
      if (b.dataset.b === "sugestoes") {
        const r = await api("escolha_sugestoes", { p: nome });
        if (r) seguir(r, "O Claude está dando a nota das sugestões. Acompanhe em Rodando agora.");
        return;
      }
      const c = achar(atual), porque = c.situacao === "reprovado" ? `Este trecho não passou na nota (${c.por_que_nao || `menos de ${d.linha}`}). A escolha é sua.\n\n` : "";
      const depois = c.tem_textos ? "O Studio já gera o vídeo novo." : "O Claude escreve o título e a legenda, e o Studio já gera o vídeo novo.";
      const ok = await app.dialogo.confirmar(trocarN
        ? { titulo: `Trocar o Short ${trocarN}?`, sim: "Trocar", texto: `${porque}O Short ${trocarN} sai da lista (o vídeo vai para a Lixeira) e entra “${c.titulo}”, com outro número. ${depois}` }
        : { titulo: "Fazer um Short com este trecho?", sim: "Fazer o Short", texto: `${porque}“${c.titulo}” entra na lista. ${depois}` });
      if (!ok) return;
      const r = await api("escolha_trocar", { p: nome, n: trocarN, id: c.id, inicio: c.inicio, fim: c.fim });
      if (!r) return;
      trocarN = 0; // o Short antigo ja saiu: daqui em diante e so olhar
      seguir(r, "Fazendo o Short. Acompanhe em Rodando agora.");
    };
    desenhar();
  },
});
