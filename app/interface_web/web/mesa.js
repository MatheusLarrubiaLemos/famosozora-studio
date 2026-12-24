// A TELA DA TRILHA (1.28.0): revisar e mexer no video antes de gerar, no jeito do editor. A mesma tela serve para a live e
// para a serie. Em cima, o video e o pedaco escolhido; embaixo, a trilha com o que vai para o video e, na outra, o que
// ficou de fora. Clicar num pedaco de fora mostra ONDE ele entra. O motor e interface_web/mesa.py. Entra na classe Janelas.
"use strict";

const MESA = { cartaoSeg: 1.8, zoomSeg: 2, emendaSeg: 3, blocoIdeal: 132, blocoMin: 26 };

Object.assign(Janelas.prototype, {
  revisarSerie(nome) { return this.mesa("serie", nome); },

  /** Devolve false se deu um erro inesperado (quem chamou pergunta e gera do jeito antigo). */
  async revisarEpisodio(nome, episodio = null) {
    const app = this.app, ed = app.editor;
    if (ed.dados && ed.projeto.nome === nome && ed.temMudancas()) { // senao o que esta no editor e o que esta aqui se apagam
      if (!(await app.dialogo.confirmar({ titulo: "O editor tem mudanças sem salvar", sim: "Salvar e revisar",
        texto: "Você mexeu nos cortes desta live no editor e ainda não salvou. Salvo agora e abro a revisão?" }))) return true;
      await ed.salvar(true);
      if (ed.temMudancas()) return true; // nao salvou (o editor ja disse o motivo)
    }
    return this.mesa("live", nome, episodio);
  },

  async mesa(tipo, nome, episodio = null) {
    const app = this.app, daLive = tipo === "live";
    const abriu = await api("mesa_abrir", { tipo, p: nome, episodio }, { comAviso: true });
    if (!abriu) return false;
    if (abriu.aviso) return true; // o motivo ja apareceu na tela
    let d = abriu, sel = null, fila = [], ocupado = false, mudou = false, pps = 0, arrastando = null, verAvisos = false;
    let sumir = 0, espera = 0; // o cartao que esta na tela agora (setTimeout)
    const el = this.abrir({ titulo: nome, tamanho: "g", sub: "Este é o vídeo como ele vai sair. Clique num pedaço para ver, tirar ou pôr. O vídeo original nunca muda.",
      aoFechar: () => { clearTimeout(espera); if (mudou && daLive) app.editor.recarregarSeForDe(nome); }, tecla: (e) => teclado(e) });
    el.innerHTML = `<div class="mesa"><div class="mesa-cima">
        <div class="mesa-tela"><div class="mesa-quadro"><video data-video preload="auto"></video><div class="mesa-cartao escondida" data-letreiro></div><div class="mesa-nada escondida" data-nada>O arquivo deste vídeo não está mais no computador.</div></div>
          <div class="mesa-controles"><button class="botao principal icone" data-b="tocar" title="Tocar ou pausar (espaço)"></button><span class="mono" data-hora></span><span class="espaco"></span><span class="sub" data-tocando></span></div></div>
        <div class="mesa-lado" data-lado></div></div>
      <div class="mesa-baixo">
        <div class="mesa-rotulo"><strong>No vídeo</strong><span class="sub" data-conta></span><span class="mesa-recado" data-recado role="status"></span><span class="espaco"></span><button class="botao pequeno" data-b="menos" title="Afastar">−</button><button class="botao pequeno" data-b="mais" title="Aproximar">+</button></div>
        <div class="mesa-rolar" data-rolar><div class="mesa-trilha" data-trilha></div></div>
        <div class="mesa-rotulo"><strong>Fora do vídeo</strong><span class="sub" data-conta-fora></span></div>
        <div class="mesa-rolar" data-rolar-fora><div class="mesa-fora" data-fora></div></div></div></div>
      <footer class="janela-pe" data-pe></footer>`;
    const q = (nome_) => el.querySelector(`[data-${nome_}]`);
    const video = q("video"), trilha = q("trilha"), rolar = q("rolar");
    const hora = (s) => tempoTxt(s, true);
    const total = () => d.pecas.reduce((s, p) => s + p.segundos, 0);
    const lista = (onde) => (onde === "fora" ? d.fora : d.pecas);
    const achar = () => sel && lista(sel.onde).find((p) => p.id === sel.id);
    const comCartoes = () => d.duracao / Math.max(1, total()); // os cartoes tambem gastam tempo do video
    const posicao = () => { let t = 0; for (const p of d.pecas) { p.comeca = t * comCartoes(); t += p.segundos; } };
    const largura = (p) => Math.max(MESA.blocoMin, p.segundos * pps);
    const nota = (p) => (p.nota == null ? "" : `<b class="mesa-nota" title="Nota que o Claude deu, de 0 a 10">${p.nota}</b>`);
    const foto = (p) => (p.video ? `<img loading="lazy" draggable="false" src="${mini(p.video, 160, 90, Math.round((p.inicio + p.fim) / 2))}" alt="">` : "");

    // ------------------------------------------------------------ desenhar
    const desenharTrilha = () => {
      posicao();
      if (!pps) pps = Math.max((rolar.clientWidth - 4) / Math.max(1, total()), MESA.blocoIdeal * d.pecas.length / Math.max(1, total()));
      let x = 0;
      const p = achar(), entra = p && sel.onde === "fora" ? p.entra : -1;
      const vaga = () => { const h = `<div class="mesa-vaga" style="left:${x}px" data-vaga><i>${icone("mais")}</i><span>entra aqui</span></div>`; x += 116; return h; };
      let html = "";
      d.pecas.forEach((m, k) => {
        if (k === entra) html += vaga();
        m.x = x;
        const ef = m.efeitos.filter((e) => e.ligado).length;
        html += `<div class="mesa-bloco ${sel && sel.onde === "pecas" && sel.id === m.id ? "ativo" : ""}" data-peca="${esc(m.id)}" data-k="${k}" ${d.ordenar ? 'draggable="true"' : ""} style="left:${x}px;width:${largura(m) - 3}px" title="${esc(m.titulo)}">${foto(m)}
          <span class="mesa-nome">${esc(m.titulo)}</span><span class="mesa-info">${hora(m.segundos)}${ef ? ` · ${ef} efeito${ef > 1 ? "s" : ""}` : ""}</span>${m.cartao && m.cartao.ativo ? '<i class="mesa-tem-cartao" title="Tem um cartão antes deste pedaço"></i>' : ""}</div>`;
        x += largura(m);
      });
      if (entra >= d.pecas.length) html += vaga();
      trilha.style.width = `${x}px`;
      trilha.innerHTML = `${html}<div class="mesa-agulha" data-agulha></div>`;
    };
    const desenharFora = () => {
      q("fora").innerHTML = d.fora.map((m) => `<div class="mesa-carta ${sel && sel.onde === "fora" && sel.id === m.id ? "ativo" : ""}" data-de-fora="${esc(m.id)}" title="${esc(m.titulo)}">${foto(m)}<span class="mesa-nome">${esc(m.titulo)}</span><span class="mesa-info">${hora(m.segundos)}</span>${nota(m)}</div>`).join("")
        || '<div class="nada">Nada ficou de fora.</div>';
    };
    const ponta = (qual, texto) => `<div class="mesa-ponta"><span class="sub">${texto}</span><button class="botao pequeno" data-ajuste="${qual}:-1" title="1 segundo para trás">−1 s</button><button class="botao pequeno" data-ajuste="${qual}:1" title="1 segundo para a frente">+1 s</button></div>`;
    const nomeDe = (p) => `“${esc(p.titulo)}”`;
    const ondeEntra = (p) => {
      const antes = d.pecas[p.entra - 1], depois = d.pecas[p.entra];
      const meio = antes && depois ? `Entre ${nomeDe(antes)} e ${nomeDe(depois)}` : depois ? `No começo, antes de ${nomeDe(depois)}` : `No fim, depois de ${nomeDe(antes)}`;
      return `${meio}, em <b>${hora(depois ? depois.comeca : d.duracao)}</b> do vídeo.`;
    };
    const lado = {
      nada: () => `<h3>O que eu já fiz</h3><ul class="mesa-fiz">${d.fiz.map((f) => `<li>${icone("feito")}<span>${esc(f)}</span></li>`).join("")}</ul>
        <p class="sub">Aperte o play para assistir o vídeo montado. Se estiver bom, é só gerar. Se um pedaço não agradar, clique nele na trilha.</p>
        <p class="sub">Aqui o zoom e os cartões aparecem de um jeito simples, e a música e os outros efeitos só entram no vídeo gerado.</p>`,
      avisos: () => `<h3>Para você olhar</h3>${d.avisos.map((a, k) => `<div class="mesa-aviso"><span>${esc(a.texto)}</span>${a.botao ? `<button class="botao pequeno" data-aviso="${k}">${esc(a.botao.texto)}</button>` : ""}</div>`).join("")}<div><button class="botao" data-b="avisos">Fechar os avisos</button></div>`,
      fora: (p) => `<div class="mesa-selo">Fora do vídeo</div><h3>${esc(p.titulo)}</h3><p class="sub">${esc(p.sub)} · dura ${hora(p.segundos)}${p.nota == null ? "" : ` · nota ${p.nota}`}</p>${p.porque ? `<p>${esc(p.porque)}</p>` : ""}
        <div class="mesa-onde"><strong>Onde ele entra</strong><span>${ondeEntra(p)}</span><span class="sub">O vídeo passa de ${hora(d.duracao)} para uns ${hora(d.duracao + p.segundos)}.</span></div>
        <div class="linha"><button class="botao principal" data-b="por">${icone("mais")} Pôr no vídeo</button><button class="botao" data-b="emenda">${icone("tocar")} Ver como fica</button></div>`,
      pecas: (p) => {
        const k = d.pecas.indexOf(p), c = p.cartao;
        return `<div class="mesa-selo dentro">No vídeo · ${k + 1} de ${d.pecas.length} · em ${hora(p.comeca)}</div><h3>${esc(p.titulo)}</h3><p class="sub">${esc(p.sub)} · dura ${hora(p.segundos)}${p.nota == null ? "" : ` · nota ${p.nota}`}</p>${p.porque ? `<p>${esc(p.porque)}</p>` : ""}
        <div class="linha"><button class="botao mesa-tirar" data-b="tirar">${icone("lixo")} Tirar do vídeo</button>${d.ordenar ? `<button class="botao" data-b="antes" ${k ? "" : "disabled"}>Mover para antes</button><button class="botao" data-b="depois" ${k + 1 < d.pecas.length ? "" : "disabled"}>Mover para depois</button>` : ""}</div>
        <div class="linha">${ponta("inicio", "Começo")}${ponta("fim", "Fim")}</div>
        ${p.efeitos.length ? `<div class="mesa-grupo"><span class="sub">Efeitos (clique para ligar ou desligar)</span><div class="mesa-fichas">${p.efeitos.map((e, i) => `<button class="ficha ${e.ligado ? "ligada" : ""}" data-efeito="${i}" aria-pressed="${e.ligado}" title="${esc(e.porque)}">${esc(e.nome)}${daLive ? ` ${hora(e.tempo - p.inicio)}` : ""}</button>`).join("")}</div></div>` : ""}
        ${c ? `<div class="mesa-grupo"><span class="sub">Cartão antes deste pedaço${daLive || !c.fixo ? " (vazio = sem cartão)" : ""}</span><input class="campo" data-cartao maxlength="70" value="${esc(c.ativo ? c.texto : "")}" aria-label="Texto do cartão"></div>` : ""}`;
      },
    };
    const desenharLado = () => { const p = achar(); q("lado").innerHTML = verAvisos ? lado.avisos() : p ? lado[sel.onde](p) : lado.nada(); };
    const desenhar = () => {
      if (sel && !achar()) sel = null;
      desenharTrilha(); desenharFora(); desenharLado();
      q("conta").textContent = `${hora(d.duracao)} · ${d.pecas.length} ${d.pecas.length === 1 ? "pedaço" : "pedaços"}${d.ordenar ? " · arraste para mudar a ordem" : ""}`;
      q("conta-fora").textContent = d.fora.length ? `${d.fora.length} · clique para ver onde entra` : "";
      const n = d.avisos.length, abas = daLive && d.episodios > 1;
      q("pe").innerHTML = `<button class="botao" data-b="desfazer" ${d.desfazer && !d.rodando ? "" : "disabled"}>${icone("de_novo")} Desfazer</button>
        ${n ? `<button class="botao" data-b="avisos">${icone("alerta")} ${n} ${n === 1 ? "aviso" : "avisos"}</button>` : ""}
        <button class="botao" data-b="lista" title="A tela de antes, com todas as opções">Mais opções</button>${daLive ? '<button class="botao" data-b="editor">Abrir no editor</button>' : ""}
        ${abas ? `<select class="campo" data-episodio aria-label="Episódio">${Array.from({ length: d.episodios }, (_, k) => `<option value="${k + 1}" ${k + 1 === d.episodio ? "selected" : ""}>Episódio ${k + 1}</option>`).join("")}</select>` : ""}
        <span class="espaco"></span>${daLive ? `<button class="botao" data-b="previa" ${d.rodando ? "disabled" : ""}>Prévia de 10 minutos</button>` : ""}
        <button class="botao principal" data-b="gerar" ${d.rodando ? "disabled" : ""}>${d.rodando ? "Gerando agora" : abas ? `Gerar o episódio ${d.episodio}` : "Gerar o vídeo"}</button>`;
    };
    const mostrar = (x, larg) => { // traz o ponto x da trilha para a tela
      if (x < rolar.scrollLeft + 40 || x + larg > rolar.scrollLeft + rolar.clientWidth - 40) rolar.scrollTo({ left: Math.max(0, x + larg / 2 - rolar.clientWidth / 2), behavior: "smooth" });
    };

    // ------------------------------------------------------------ tocar: uma fila de pedacos, um atras do outro
    const pedacosDe = (p, onde) => p.partes.map(([a, b, vel]) => ({ p, onde, a, b, vel }));
    const letreiro = (texto) => { q("letreiro").textContent = texto; q("letreiro").classList.toggle("escondida", !texto); };
    const tocarAgora = () => video.play().catch((e) => { if (e.name !== "AbortError") app.avisar("O player não conseguiu abrir este vídeo aqui.", "aviso"); });
    const comecar = (toca = true) => { // poe o video no comeco do primeiro da fila
      clearTimeout(espera); espera = 0; letreiro("");
      const f = fila[0];
      if (!f) { video.pause(); return; }
      q("nada").classList.toggle("escondida", !!f.p.video);
      if (!f.p.video) { video.pause(); fila = []; return; }
      const c = f.cartao;
      const ir = () => {
        video.currentTime = f.a; video.playbackRate = f.vel;
        if (!toca) return;
        if (!c) { tocarAgora(); return; }
        video.pause(); letreiro(c); // o cartao fica parado na tela, como no video pronto
        espera = setTimeout(() => { espera = 0; letreiro(""); tocarAgora(); }, MESA.cartaoSeg * 1000);
      };
      if (video.dataset.arquivo === f.p.video && video.readyState) return ir();
      video.pause();
      video.dataset.arquivo = f.p.video;
      video.onloadedmetadata = ir;
      video.src = arq(f.p.video);
    };
    const doPedaco = (k) => d.pecas.slice(k).flatMap((p) => { // do pedaco k ate o fim do video
      const l = pedacosDe(p, "pecas");
      if (p.cartao && p.cartao.ativo) l[0].cartao = p.cartao.texto;
      return l;
    });
    const verPeca = (id, desde = 0, toca = true) => {
      const k = d.pecas.findIndex((p) => p.id === id);
      if (k < 0) return;
      let resto = desde;
      const out = doPedaco(k);
      while (out.length > 1 && resto >= (out[0].b - out[0].a) / out[0].vel) { resto -= (out[0].b - out[0].a) / out[0].vel; out.shift(); }
      if (resto > 0) { out[0] = { ...out[0], a: Math.min(out[0].b - 0.2, out[0].a + resto * out[0].vel), cartao: "" }; }
      fila = out;
      comecar(toca);
    };
    const verEmenda = (p) => { // o fim do pedaco de antes, o pedaco e o comeco do proximo
      const antes = d.pecas[p.entra - 1], depois = d.pecas[p.entra], out = [];
      if (antes) { const u = pedacosDe(antes, "pecas").pop(); out.push({ ...u, a: Math.max(u.a, u.b - MESA.emendaSeg) }); }
      out.push(...pedacosDe(p, "fora"));
      if (depois) { const u = pedacosDe(depois, "pecas")[0]; out.push({ ...u, b: Math.min(u.b, u.a + MESA.emendaSeg) }); }
      fila = out;
      comecar();
    };
    const andar = () => {
      if (!el.isConnected) return;
      requestAnimationFrame(andar);
      const f = fila[0], tocando = !video.paused || !!espera;
      const bt = el.querySelector('[data-b="tocar"]');
      if (bt.dataset.estado !== String(tocando)) { bt.dataset.estado = String(tocando); bt.innerHTML = `<svg viewBox="0 0 24 24">${tocando ? ICONE.pausar : ICONE.tocar}</svg>`; }
      if (!f || video.readyState < 1 || video.seeking || video.dataset.arquivo !== f.p.video) return;
      const t = video.currentTime;
      if (!video.paused && (t >= f.b - 0.02 || video.ended)) {
        const ultimo = fila.length === 1, junto = fila[1] && !fila[1].cartao && fila[1].p.video === f.p.video && Math.abs(fila[1].a - f.b) < 0.05;
        fila.shift();
        if (ultimo) { video.pause(); return; }
        if (junto) { video.playbackRate = fila[0].vel; return; }
        comecar();
        return;
      }
      // onde estamos no video pronto
      const agulha = q("agulha"), dentro = f.onde === "pecas" && f.p.x != null;
      agulha.classList.toggle("escondida", !dentro);
      if (dentro) {
        let antes = 0;
        for (const [a, b, v] of f.p.partes) { if (t >= b) antes += (b - a) / v; else { antes += Math.max(0, t - a) / v; break; } }
        const x = f.p.x + (largura(f.p) * Math.min(1, antes / Math.max(0.1, f.p.segundos)));
        agulha.style.transform = `translateX(${x}px)`;
        if (tocando && !arrastando && (x < rolar.scrollLeft || x > rolar.scrollLeft + rolar.clientWidth - 30)) rolar.scrollLeft = Math.max(0, x - 60);
        q("hora").textContent = `${hora(f.p.comeca + antes)} de ${hora(d.duracao)}`;
      } else q("hora").textContent = `${hora(t - f.p.inicio)} de ${hora(f.p.segundos)}`;
      q("tocando").textContent = f.onde === "fora" ? "tocando um pedaço que está fora" : f.p.titulo;
      const zoom = f.p.efeitos.some((e) => e.ligado && t >= e.tempo && t < e.tempo + MESA.zoomSeg);
      video.classList.toggle("com-zoom", zoom);
    };

    // ------------------------------------------------------------ mudar
    const mudar = async (op, dados = {}) => {
      if (ocupado) return false;
      ocupado = true;
      el.classList.add("mesa-ocupada");
      const novo = await api("mesa_mudar", { tipo, p: nome, episodio: d.episodio, op, ...dados });
      ocupado = false;
      if (!el.isConnected) return false;
      el.classList.remove("mesa-ocupada");
      if (novo) { d = novo; mudou = true; fila = []; video.pause(); clearTimeout(espera); espera = 0; letreiro(""); }
      desenhar();
      return !!novo;
    };
    /** Depois de mudar, o mesmo pedaco pode ter outro numero (na live ele se chama pelo tempo): acha pelo meio dele. */
    const acharDeNovo = (meio, id) => d.pecas.find((p) => (daLive ? p.inicio <= meio && p.fim >= meio : p.id === id));
    const escolher = (onde, id, toca = true) => {
      sel = { onde, id }; verAvisos = false;
      desenhar();
      const p = achar();
      if (!p) return;
      if (onde === "fora") { const v = q("vaga"); if (v) mostrar(parseFloat(v.style.left), 116); fila = pedacosDe(p, "fora"); if (toca) comecar(); } else { mostrar(p.x, largura(p)); if (toca) verPeca(id); }
    };
    const pordentro = async (op, p, dados) => {
      const meio = (p.inicio + p.fim) / 2;
      if (!(await mudar(op, { id: p.id, inicio: p.inicio, fim: p.fim, ...dados }))) return false;
      const agora = acharDeNovo(meio, p.id);
      if (agora) { sel = { onde: "pecas", id: agora.id }; desenhar(); mostrar(agora.x, largura(agora)); verPeca(agora.id, 0, false); }
      return agora;
    };
    const mover = (p, k) => pordentro("mover", p, { valor: k });
    const recado = (texto) => { q("recado").textContent = texto; clearTimeout(sumir); sumir = setTimeout(() => { if (el.isConnected) q("recado").textContent = ""; }, 7000); };
    const botoes = {
      tocar: () => {
        if (espera) { clearTimeout(espera); espera = 0; letreiro(""); return; }
        if (!video.paused) return video.pause();
        if (fila.length) return tocarAgora();
        const p = achar();
        if (p && sel.onde === "fora") { fila = pedacosDe(p, "fora"); return comecar(); }
        if (d.pecas.length) verPeca(p ? p.id : d.pecas[0].id);
      },
      tirar: async () => { const p = achar(), k = d.pecas.indexOf(p); if (!(await mudar("tirar", { id: p.id, inicio: p.inicio, fim: p.fim }))) return; recado("Tirei do vídeo. Errou? É só Desfazer."); const prox = d.pecas[Math.min(k, d.pecas.length - 1)]; if (prox) { escolher("pecas", prox.id, false); verPeca(prox.id, 0, false); } },
      por: async () => { const p = achar(); const x = await pordentro("por", p); if (x) { recado(`Pus no vídeo, em ${hora(x.comeca)}.`); } },
      emenda: () => verEmenda(achar()),
      antes: () => { const p = achar(); mover(p, d.pecas.indexOf(p) - 1); },
      depois: () => { const p = achar(); mover(p, d.pecas.indexOf(p) + 1); },
      desfazer: () => mudar("desfazer"),
      avisos: () => { verAvisos = !verAvisos; desenharLado(); },
      lista: () => (daLive ? this.revisarEpisodioLista(nome, d.episodio) : this.revisarSerieLista(nome)),
      editor: () => { this.fechar(); app.abrirEditor(nome); },
      mais: () => zoom(1.5), menos: () => zoom(1 / 1.5),
      previa: async () => { if (await api("previa_episodio", { p: nome, episodio: d.episodio })) { app.avisar("Gerando a prévia. Ela abre sozinha quando terminar."); this.fechar(); } },
      gerar: async () => {
        video.pause();
        if (!daLive) { if (await this.gerarSerie(nome)) this._fecharJa(); return; }
        if (await api("gerar_episodio", { p: nome, episodio: d.episodio })) { app.avisar("Gerando o vídeo. Acompanhe em Rodando agora."); this.fechar(); }
      },
    };
    const zoom = (vezes) => {
      const meio = (rolar.scrollLeft + rolar.clientWidth / 2) / Math.max(1, trilha.offsetWidth);
      pps = Math.min(40, Math.max((rolar.clientWidth - 4) / Math.max(1, total()), pps * vezes));
      desenharTrilha();
      rolar.scrollLeft = meio * trilha.offsetWidth - rolar.clientWidth / 2;
    };
    const teclado = (e) => {
      if (e.target.closest("input, select, textarea")) return;
      if (e.code === "Space") { e.preventDefault(); if (e.target.blur) e.target.blur(); botoes.tocar(); }
      if (e.key === "Delete" && sel && sel.onde === "pecas" && achar()) botoes.tirar();
    };
    el.onclick = (e) => {
      const alvo = (s) => e.target.closest(s);
      const b = alvo("[data-b]"), p = achar();
      if (b) return botoes[b.dataset.b]();
      if (alvo("[data-ajuste]")) {
        const [qual, n] = alvo("[data-ajuste]").dataset.ajuste.split(":");
        return pordentro("ajustar", p, { valor: qual === "inicio" ? [Number(n), 0] : [0, Number(n)] }).then((x) => { if (!x) return; if (qual === "inicio") verPeca(x.id); else verPeca(x.id, Math.max(0, x.segundos - MESA.emendaSeg)); });
      }
      if (alvo("[data-efeito]")) { const f = p.efeitos[Number(alvo("[data-efeito]").dataset.efeito)]; return pordentro("efeito", p, { tempo: f.id, ligado: !f.ligado }); }
      if (alvo("[data-aviso]")) { const a = d.avisos[Number(alvo("[data-aviso]").dataset.aviso)].botao; return mudar("manter", a); }
      if (alvo("[data-vaga]")) return botoes.por();
      const bloco = alvo("[data-peca]"), carta = alvo("[data-de-fora]");
      if (carta) return escolher("fora", carta.dataset.deFora);
      if (bloco) {
        const m = d.pecas[Number(bloco.dataset.k)], parte = (e.clientX - bloco.getBoundingClientRect().left) / bloco.offsetWidth;
        const jaEra = sel && sel.onde === "pecas" && sel.id === m.id;
        escolher("pecas", m.id, false); // o primeiro clique toca do comeco; no pedaco ja escolhido, do ponto clicado
        return verPeca(m.id, jaEra ? parte * m.segundos : 0);
      }
      return null;
    };
    el.onchange = (e) => {
      const p = achar();
      if (e.target.dataset.episodio != null) { sel = null; return this.mesa(tipo, nome, Number(e.target.value)); }
      if (e.target.dataset.cartao != null && p) { const texto = e.target.value.trim(); return pordentro("cartao", p, { ...p.cartao, texto: texto || p.cartao.texto, ativo: !!texto }); }
      return null;
    };
    // arrastar para mudar a ordem (so na serie)
    el.ondragstart = (e) => { const b = e.target.closest && e.target.closest("[data-peca]"); if (!b || !d.ordenar) return; arrastando = b.dataset.peca; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", arrastando); };
    el.ondragover = (e) => { const b = arrastando && e.target.closest("[data-peca]"); el.querySelectorAll(".alvo").forEach((x) => x.classList.remove("alvo")); if (b) { e.preventDefault(); b.classList.add("alvo"); } };
    el.ondrop = (e) => { const b = arrastando && e.target.closest("[data-peca]"), p = d.pecas.find((x) => x.id === arrastando); arrastando = null; if (b && p && b.dataset.peca !== p.id) { e.preventDefault(); mover(p, Number(b.dataset.k)); } };
    el.ondragend = () => { arrastando = null; el.querySelectorAll(".alvo").forEach((x) => x.classList.remove("alvo")); };
    for (const r of [rolar, q("rolar-fora")]) r.addEventListener("wheel", (e) => { if (!e.deltaX) { e.preventDefault(); r.scrollLeft += e.deltaY; } }, { passive: false }); // a rodinha anda para os lados
    desenhar();
    if (d.pecas.length) verPeca(d.pecas[0].id, 0, false);
    andar();
    return true;
  },
});
