// MELHORES MOMENTOS DE SERIE (1.20.0, Fase 10): as janelas "Nova serie" (uma ou varias, em fila), a revisao do roteiro
// em lista (a tela principal e a trilha, mesa.js) (ordem, trocar, ajustar, efeitos, zonas proibidas em vermelho), o checklist antes de gerar, o perfil da serie e a
// retencao. O motor e interface_web/serie.py. Entra na classe Janelas (janelas.js). A retrospectiva do ano (1.21.0) usa
// a mesma revisao: cada bloco e um jogo (ou um tema, a abertura, o final) e o selo de um momento e "Jogo · mes".
"use strict";

const EFEITO_NOME = { flash: "Flash", camera: "Câmera", zoom: "Zoom", lento: "Câmera lenta", meme: "Meme", falha: "Preto e branco", whip: "Deslize" };
const CLIMA_NOME = { engracado: "engraçado", caotico: "caótico", epico: "épico" };
const clima = (c) => CLIMA_NOME[c] || c;

Object.assign(Janelas.prototype, {
  // ==================================================================== NOVA SERIE (fila)
  async novaSerie() {
    const app = this.app;
    const o = await api("serie_opcoes");
    if (!o) return;
    const el = this.abrir({ titulo: "Melhores momentos de série", sub: "Uma playlist de episódios já publicados vira um vídeo com os melhores momentos (e um Top 10). O Studio tira intro, despedida e outro de cada episódio.", tamanho: "m" });
    let series = [];
    const desenhar = () => {
      el.innerHTML = `<div class="serie-nova">
        ${o.tem_outro ? "" : '<div class="aviso-amarelo">A pasta do outro está vazia. Ponha nela o vídeo do seu outro (Configurações > Pasta do outro): é por ele que o Studio acha e tira o outro de cada episódio.</div>'}
        <div class="linha"><button class="botao" data-b="pasta">${icone("pasta")} Escolher a pasta da playlist</button>
          ${o.series.length ? `<select class="campo medio" data-projetos><option value="">ou uma série dos projetos…</option>${o.series.map((s) => `<option>${esc(s)}</option>`).join("")}</select>` : ""}</div>
        <div class="sub">Pode ser a pasta de uma playlist ou uma pasta com várias dentro: cada uma entra na fila e o Studio analisa uma depois da outra.</div>
        <div class="retro-clipes">${series.map((s, k) => `<div class="retro-clipe" data-k="${k}"><span class="num">${k + 1}</span>
          <div class="retro-textos"><input class="campo" data-nome value="${esc(s.serie)}" aria-label="Nome da série" ${s.pasta ? "" : "readonly"}>
            <small>${esc(s.detalhe)}</small></div>
          <button class="botao fantasma icone" data-b="tirar" title="Tirar da fila">${icone("fechar")}</button></div>`).join("") || '<div class="nada">Nenhuma série escolhida ainda.</div>'}</div>
        <div class="duas-colunas"><div><label class="rotulo-campo">Perfil (jogo, música, palavras da intro)</label>
          <select class="campo" data-perfil><option value="">Um perfil próprio para cada série</option>${o.perfis.map((p) => `<option value="${esc(p)}">Usar o de ${esc(p)}</option>`).join("")}</select></div>
          <div><label class="rotulo-campo">Vídeos</label><label class="opcao"><input type="checkbox" data-top checked><span>Fazer também o Top 10</span></label></div></div></div>
        <footer class="janela-pe"><span class="sub">Demora: cada episódio sem transcrição é transcrito antes.</span><span class="espaco"></span><button class="botao" data-b="cancelar">Cancelar</button>
          <button class="botao principal" data-b="analisar" ${series.length ? "" : "disabled"}>${icone("estrela")} Analisar${series.length > 1 ? ` as ${series.length} séries` : ""}</button></footer>`;
    };
    const guardar = () => el.querySelectorAll("[data-nome]").forEach((c, k) => { series[k].serie = c.value.trim(); });
    // desenha de novo sem perder o perfil e o Top 10 ja escolhidos
    const redesenhar = () => {
      const perfil = el.querySelector("[data-perfil]").value, top = el.querySelector("[data-top]").checked;
      desenhar();
      el.querySelector("[data-perfil]").value = perfil;
      el.querySelector("[data-top]").checked = top;
    };
    const por = (novas) => {
      guardar();
      for (const s of novas) if (!series.some((x) => (s.pasta ? x.pasta === s.pasta : !x.pasta && x.serie === s.serie))) series.push(s);
      redesenhar();
    };
    el.onchange = (e) => {
      if (e.target.dataset.projetos !== undefined && e.target.value) por([{ pasta: "", serie: e.target.value, detalhe: "Episódios que já estão nos projetos do Studio" }]);
    };
    el.onclick = async (e) => {
      const b = e.target.closest("[data-b]");
      if (!b) return;
      if (b.dataset.b === "cancelar") return this.fechar();
      if (b.dataset.b === "tirar") { guardar(); series.splice(Number(b.closest("[data-k]").dataset.k), 1); return redesenhar(); }
      if (b.dataset.b === "pasta") {
        const r = await api("serie_pasta");
        if (r) por(r.series.map((s) => ({ ...s, detalhe: `${s.episodios} episódio(s) · ${s.tamanho}${s.ja_existe ? " · já analisada antes: só refaz o que mudou" : ""}` })));
        return;
      }
      guardar();
      const r = await api("serie_nova", { series: series.map(({ pasta, serie }) => ({ pasta, serie })), perfil: el.querySelector("[data-perfil]").value, top10: el.querySelector("[data-top]").checked });
      if (r) { this._fecharJa(); app.avisar("Analisando. Acompanhe em Rodando agora; quando terminar, abra a série em Vídeos longos para revisar.", "info"); }
    };
    desenhar();
  },

  // ==================================================================== REVISAR A SERIE
  async revisarSerieLista(nome) {
    const app = this.app;
    const r = await api("serie_abrir", { p: nome });
    if (!r) return;
    let d = r.dados;
    let tocando = null; // {id, fim}
    let puxado = null;
    const doAno = d.modo === "retrospectiva";
    const el = this.abrir({ titulo: d.serie, sub: `${doAno ? "Os melhores momentos do ano, em blocos por jogo" : "Melhores momentos da série"}: confira a ordem, troque o que não gostar e gere.`, tamanho: "g" });
    el.innerHTML = `<div class="serie"><div data-topo></div>
      <div class="retro-player escondida" data-player><video controls data-video></video><button class="botao" data-b="fechar_player">Fechar o vídeo</button></div>
      <div data-lista></div></div>
      <footer class="janela-pe"><button class="botao" data-b="trilha">Voltar para a trilha</button><button class="botao" data-b="desfazer">${icone("de_novo")} Desfazer</button><button class="botao" data-b="perfil">${doAno ? "Ajustes do vídeo" : "Perfil da série"}</button><button class="botao" data-b="analisar">Analisar de novo</button>
        <span class="espaco"></span><button class="botao" data-b="checklist">Conferir</button><button class="botao principal" data-b="gerar">${icone("tocar")} Gerar os vídeos</button></footer>`;
    const video = el.querySelector("[data-video]");
    const pct = (t, total) => `${Math.max(0, Math.min(100, (100 * t) / total)).toFixed(2)}%`;
    const linha = (m, k) => `<div class="retro-clipe serie-momento" data-id="${esc(m.id)}" ${k >= 0 ? `data-k="${k}" draggable="true"` : ""}>
        ${k >= 0 ? `<span class="num" title="Arraste para mudar a ordem">${k + 1}</span>` : ""}
        <button class="retro-mini serie-ouvir" data-op="ouvir" title="Ouvir com as bordas de agora" ${m.existe ? "" : "disabled"}>${m.existe ? `<img loading="lazy" src="${mini(m.video, 96, 54, Math.round((m.inicio + m.fim) / 2))}" alt="">` : ""}<i>${icone("tocar")}</i></button>
        <div class="retro-textos"><strong title="${esc(m.porque)}">${esc(m.titulo || "(sem título)")}</strong>
          <small>${esc(m.rotulo)} · ${esc(m.tipo)} · ${esc(clima(m.clima))} · nota ${m.nota} · ${m.duracao.toFixed(0)} s · ${esc(m.de)}${m.top ? ` · <b>#${m.top} no Top</b>` : ""}${m.climax ? " · <b>clímax</b>" : ""}</small>
          ${k >= 0 ? `<div class="serie-efeitos">${[...d.efeitos, ...["meme", "falha", "whip"].filter((f) => m.efeitos.includes(f))].map((f) => `<button class="ficha ${m.efeitos.includes(f) ? "ligada" : ""}" data-op="efeito" data-v="${f}" aria-pressed="${m.efeitos.includes(f)}">${esc(EFEITO_NOME[f] || f)}</button>`).join("")}${m.sem_short ? "" : `<button class="ficha ${m.short ? "ligada" : ""}" data-op="short" aria-pressed="${m.short}">Virar Short</button>`}</div>` : ""}</div>
        ${k >= 0 ? `<div class="serie-ajustes"><div class="retro-ajuste"><span class="sub">começo</span><button class="botao pequeno" data-op="ajustar" data-v="-1,0">−1</button><button class="botao pequeno" data-op="ajustar" data-v="1,0">+1</button></div>
          <div class="retro-ajuste"><span class="sub">fim</span><button class="botao pequeno" data-op="ajustar" data-v="0,-1">−1</button><button class="botao pequeno" data-op="ajustar" data-v="0,1">+1</button></div></div>
        <button class="botao fantasma icone" data-op="trocar" title="Trocar por um de reserva" ${d.reservas.length ? "" : "disabled"}>${icone("de_novo")}</button>
        <button class="botao fantasma icone" data-op="mover" data-v="${k - 1}" title="Subir" ${k ? "" : "disabled"}>${icone("subir")}</button>
        <button class="botao fantasma icone" data-op="mover" data-v="${k + 1}" title="Descer" ${k + 1 < d.momentos.length ? "" : "disabled"}>${icone("descer")}</button>
        <button class="botao fantasma icone" data-op="tirar" title="Tirar do vídeo (vai para a reserva)">${icone("fechar")}</button>`
        : `<button class="botao" data-op="por">${icone("mais")} Pôr no vídeo</button>`}</div>`;
    let mapaAberto = d.episodios.length <= 30; // com 100 lives o mapa abre fechado
    const desenhar = () => {
      const mapa = el.querySelector(".serie-mapa");
      if (mapa) mapaAberto = mapa.open;
      const usados = {};
      for (const m of d.momentos) (usados[m.ep] = usados[m.ep] || []).push(m);
      el.querySelector("[data-topo]").innerHTML = `<div class="linha"><label class="rotulo-campo">Título</label><input class="campo grande" data-titulo maxlength="100" value="${esc(d.titulo)}"></div>
        <div class="serie-contador"><div><strong>${esc(d.resumo.agora)}</strong><small>duração de agora</small></div><div><strong>${esc(d.resumo.alvo)}</strong><small>alvo</small></div>
          <div><strong>${esc(d.resumo.bom)}</strong><small>material bom</small></div><div><strong>${d.resumo.momentos}</strong><small>momentos</small></div></div>
        ${d.partes ? `<div class="sub">Passou do teto: sai em ${d.partes} partes.</div>` : ""}
        ${d.rodando ? '<div class="aviso-amarelo"><span class="girando"></span> Este projeto está sendo analisado ou gerado agora. Dá para olhar, mas não para mudar.</div>' : ""}
        ${d.avisos.map((a) => `<div class="sub">⚠ ${esc(a)}</div>`).join("")}
        <details class="serie-mapa ${doAno ? "do-ano" : ""}" ${mapaAberto ? "open" : ""}><summary>Onde estão os momentos em cada ${doAno ? "live" : "episódio"} <span class="sub">(<i class="cor usada"></i> no vídeo <i class="cor reserva"></i> reserva <i class="cor zona"></i> proibido: intro, despedida, outro)</span></summary>
          ${d.episodios.map((e) => `<div class="serie-ep"><span title="${esc(e.titulo)}">${esc(e.rotulo)}</span><div class="serie-barra">
            ${e.zonas.map((z) => `<i class="zona" title="${esc(z[2])}" style="left:${pct(z[0], e.duracao)};width:${pct(z[1] - z[0], e.duracao)}"></i>`).join("")}
            ${d.reservas.filter((m) => m.ep === e.ep).map((m) => `<i class="reserva" title="${esc(m.titulo)}" style="left:${pct(m.inicio, e.duracao)};width:${pct(m.fim - m.inicio, e.duracao)}"></i>`).join("")}
            ${(usados[e.ep] || []).map((m) => `<i class="usada" title="${esc(m.titulo)}" style="left:${pct(m.inicio, e.duracao)};width:${pct(m.fim - m.inicio, e.duracao)}"></i>`).join("")}</div></div>`).join("")}</details>`;
      let html = "", bloco = null;
      d.momentos.forEach((m, k) => {
        if (m.bloco !== bloco) {
          bloco = m.bloco;
          const b = d.blocos[bloco] || {};
          const nome = doAno ? b.nome || m.rotulo : `episódio ${bloco}`;
          const semCartela = b.papel === "abertura" && !b.cartela; // o video comeca direto na acao: nem cartela, nem a musica dela
          html += `<div class="serie-bloco" data-bloco="${bloco}"><input class="campo" data-cartela maxlength="80" value="${esc(b.cartela || "")}" aria-label="Cartela: ${esc(nome)}" ${b.papel === "abertura" ? 'placeholder="Abertura: o vídeo começa direto na ação (sem cartela)"' : ""}>
            ${semCartela ? "" : `<select class="campo" data-clima aria-label="Música: ${esc(nome)}">${d.climas.map((c) => `<option value="${esc(c)}" ${b.clima_musica === c ? "selected" : ""}>música: ${esc(clima(c))}</option>`).join("")}</select>`}</div>`;
        }
        html += linha(m, k);
      });
      const fim = doAno ? `<div class="linha serie-fim"><label class="rotulo-campo">Frase no fim do vídeo</label><input class="campo grande" data-agradecimento maxlength="60" value="${esc(d.agradecimento)}" placeholder="vazio = sem frase, direto para o outro"></div>` : "";
      el.querySelector("[data-lista]").innerHTML = `<div class="retro-clipes">${html}</div>${fim}
        <h3 class="serie-titulo">Reserva <span class="sub">${d.reservas.length} momento(s) que ficaram de fora</span></h3>
        <div class="retro-clipes">${d.reservas.map((m) => linha(m, -1)).join("") || '<div class="nada">Nada na reserva.</div>'}</div>`;
      el.querySelector('[data-b="desfazer"]').disabled = !d.desfazer || d.rodando;
      el.querySelector('[data-b="gerar"]').disabled = d.rodando;
    };
    const mudar = async (op, id, valor) => {
      const x = await api("serie_mudar", { p: nome, op, id, valor });
      if (x) d = x.dados;
      desenhar(); // com erro tambem: o campo volta para o que esta gravado
      return !!x;
    };
    const achar = (id) => d.momentos.find((m) => m.id === id) || d.reservas.find((m) => m.id === id);
    const ouvir = (m) => {
      el.querySelector("[data-player]").classList.remove("escondida");
      const novo = arq(m.video);
      tocando = { id: m.id, fim: m.fim };
      const ir = () => { video.currentTime = m.inicio; video.play().catch(() => app.avisar("O player não conseguiu abrir este vídeo aqui.", "aviso")); };
      if (video.dataset.src === novo && video.readyState) return ir();
      video.dataset.src = novo;
      video.src = novo;
      video.onloadedmetadata = ir;
    };
    video.ontimeupdate = () => { if (tocando && video.currentTime >= tocando.fim) { video.pause(); tocando = null; } };
    el.onchange = (e) => {
      const alvo = e.target;
      if (alvo.dataset.titulo !== undefined) mudar("titulo", "", alvo.value);
      if (alvo.dataset.agradecimento !== undefined) mudar("agradecimento", "", alvo.value);
      const bloco = alvo.closest("[data-bloco]");
      if (bloco && alvo.dataset.cartela !== undefined) mudar("cartela", bloco.dataset.bloco, alvo.value);
      if (bloco && alvo.dataset.clima !== undefined) mudar("clima", bloco.dataset.bloco, alvo.value);
    };
    el.ondragstart = (e) => {
      const l = e.target.closest && e.target.closest(".serie-momento[data-k]");
      if (!l) return;
      puxado = l.dataset.id;
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", puxado);
    };
    el.ondragover = (e) => {
      const l = puxado && e.target.closest(".serie-momento[data-k]");
      el.querySelectorAll(".alvo").forEach((x) => x.classList.remove("alvo"));
      if (l) { e.preventDefault(); l.classList.add("alvo"); }
    };
    el.ondrop = (e) => {
      const l = puxado && e.target.closest(".serie-momento[data-k]");
      if (l && l.dataset.id !== puxado) { e.preventDefault(); mudar("mover", puxado, Number(l.dataset.k)); }
      puxado = null;
    };
    el.ondragend = () => { puxado = null; el.querySelectorAll(".alvo").forEach((x) => x.classList.remove("alvo")); };
    el.onclick = async (e) => {
      const b = e.target.closest("[data-op]");
      if (b) {
        const id = b.closest("[data-id]").dataset.id, m = achar(id), op = b.dataset.op;
        if (op === "ouvir") return ouvir(m);
        if (op === "ajustar") { if (await mudar(op, id, b.dataset.v.split(",").map(Number)) && m.existe) ouvir(achar(id)); return; }
        if (op === "mover") return mudar(op, id, Number(b.dataset.v));
        if (op === "efeito") return mudar(op, id, b.dataset.v);
        if (op === "tirar") {
          const motivo = await app.dialogo.perguntar({ titulo: "Tirar do vídeo", texto: `“${m.titulo}” vai para a reserva.\nPor quê? (opcional: o Studio aprende para os próximos vídeos)`, sim: "Tirar", dica: "ex.: demora para acontecer algo" });
          return motivo === null ? undefined : mudar(op, id, motivo);
        }
        if (op === "trocar") {
          const perto = [...d.reservas].sort((x, y) => (y.grupo === m.grupo) - (x.grupo === m.grupo) || y.nota - x.nota).slice(0, 8);
          const s = await app.dialogo.escolher({ titulo: "Trocar por um de reserva", texto: `No lugar de “${m.titulo}”:`,
            opcoes: [{ valor: null, texto: "Cancelar" }, ...perto.map((x) => ({ valor: x.id, texto: `${x.rotulo} · nota ${x.nota} · ${x.duracao.toFixed(0)} s · ${x.titulo}` }))] });
          return s ? mudar(op, id, s) : undefined;
        }
        return mudar(op, id);
      }
      const x = e.target.closest("[data-b]");
      if (!x) return;
      const acao = x.dataset.b;
      if (acao === "fechar_player") { video.pause(); el.querySelector("[data-player]").classList.add("escondida"); }
      else if (acao === "trilha") this.revisarSerie(nome);
      else if (acao === "desfazer") mudar("desfazer", "");
      else if (acao === "perfil") this.perfilDaSerie(nome);
      else if (acao === "analisar") {
        if (await app.dialogo.confirmar({ titulo: "Analisar de novo", texto: "O Studio refaz só o que mudou (ajustes, modelo, vídeo novo). Se o roteiro for refeito, o que você mexeu na revisão é trocado (o Desfazer volta ao seu).\n\nAnalisar de novo?", sim: "Analisar" })
          && await api("serie_analisar", { p: nome, mesmo_assim: true })) { this._fecharJa(); app.avisar("Analisando. Acompanhe em Rodando agora."); }
      } else if (acao === "checklist") {
        const c = await api("serie_checklist", { p: nome });
        if (c) this._checklist(c.checklist, false);
      } else if (acao === "gerar" && (await this.gerarSerie(nome))) this._fecharJa();
    };
    desenhar();
  },

  /** O checklist numa pergunta. Devolve true para "gerar mesmo assim". */
  _checklist(lista, perguntar) {
    const faltam = lista.filter((x) => !x.ok).length;
    const itens = [...lista].sort((a, b) => a.ok - b.ok).map((x) => `${x.ok ? "✓" : "✗"} ${x.texto}${x.detalhe ? `: ${x.detalhe}` : ""}`);
    const texto = faltam ? `${faltam} ponto(s) para olhar:` : "Tudo certo para gerar.";
    if (!perguntar) return this.app.dialogo.mostrar({ titulo: "Conferência", texto, lista: itens, botao: "Fechar" });
    return this.app.dialogo.confirmar({ titulo: "Antes de gerar", texto, lista: itens, nao: "Voltar e arrumar", sim: "Gerar mesmo assim", perigo: true });
  },

  async gerarSerie(nome) {
    const pedido = { p: nome };
    let r = await api("serie_gerar", pedido);
    if (r && !r.gerando && !r.comparar) {
      if (!(await this._checklist(r.checklist, true))) return false;
      pedido.mesmo_assim = true;
      r = await api("serie_gerar", pedido);
    }
    if (r && r.comparar) { // a mesma serie em duas duracoes: quem escolhe e voce, assistindo
      const quais = await this.app.dialogo.escolher({ titulo: "Quanto tempo o vídeo deve ter?",
        texto: `Os momentos bons desta série dão um vídeo de ${r.comparar.completa}. Também dá para fazer uma versão curta, de ${r.comparar.curta}, só com os mais fortes.\n\nO Studio pode gerar as duas: você assiste e escolhe qual vai ao ar. Demora um pouco mais, mas o que é igual nas duas só é feito uma vez.`,
        opcoes: [{ valor: null, texto: "Cancelar" }, { valor: "completa", texto: `Só a de ${r.comparar.completa}` }, { valor: "duas", texto: "Gerar as duas", tipo: "principal" }] });
      if (!quais) return false;
      r = await api("serie_gerar", { ...pedido, comparar: quais === "duas" });
    }
    if (!r) return false;
    this.app.avisar("Gerando os vídeos. Acompanhe em Rodando agora; se parar no meio, gere de novo que ele continua de onde parou.");
    return true;
  },

  // ==================================================================== A MESMA SERIE EM DUAS DURACOES
  async escolherDuracao(nome) {
    const app = this.app;
    const r = await api("serie_duracoes", { p: nome });
    if (!r) return;
    const el = this.abrir({ titulo: "Qual duração ficou melhor?", sub: `“${nome}”: os mesmos momentos em duas durações. Assista e escolha a que vai ao ar.`, tamanho: "g" });
    el.innerHTML = `<div class="serie-perfil"><div class="duas-colunas serie-duas">${r.versoes.map((v) => `
        <section class="bloco"><div class="bloco-topo"><h2>${esc(v.rotulo)}</h2><span class="sub">${esc(v.duracao)} · ${v.momentos} momentos</span></div>
          ${v.arquivos.map((a) => `<video controls preload="metadata" src="${arq(a)}"></video>`).join("")}
          <button class="botao principal" data-ficar="${esc(v.id)}">Ficar com esta</button></section>`).join("")}</div>
      <label class="opcao"><input type="checkbox" data-sempre checked><span>Usar esta duração nas próximas séries também<small>Dá para mudar depois em Configurações, em “Melhores momentos de série”.</small></span></label></div>
      <footer class="janela-pe"><span class="espaco"></span><button class="botao" data-fechar>Decidir depois</button></footer>`;
    const videos = [...el.querySelectorAll("video")];
    videos.forEach((v) => { v.onplay = () => videos.forEach((x) => { if (x !== v) x.pause(); }); });
    el.onclick = async (e) => {
      if (e.target.closest("[data-fechar]")) return this._fecharJa();
      const b = e.target.closest("[data-ficar]");
      if (!b) return;
      const v = r.versoes.find((x) => x.id === b.dataset.ficar);
      if (!(await app.dialogo.confirmar({ titulo: `Ficar com a ${v.rotulo.toLowerCase()} (${v.duracao})?`, sim: "Ficar com esta",
        texto: "É ela que vai ser publicada. A outra não é apagada: vai para a pasta “antigos”, dentro da pasta dos vídeos da série." }))) return;
      const sempre = el.querySelector("[data-sempre]").checked;
      videos.forEach((x) => { x.pause(); x.removeAttribute("src"); x.load(); }); // solta o arquivo: o Windows nao move video aberto
      if (!(await api("serie_escolher", { p: nome, qual: v.id, sempre }))) { this._fecharJa(); return; }
      this._fecharJa();
      app.avisar("Escolhido! Agora é só publicar.", "ok");
    };
  },

  // ==================================================================== PERFIL DA SERIE
  async perfilDaSerie(nome) {
    const app = this.app;
    const r = await api("serie_perfil", { p: nome });
    if (!r) return;
    const f = r.perfil, doAno = r.modo === "retrospectiva";
    const el = this.abrir({ titulo: `${doAno ? "Ajustes" : "Perfil"}: ${r.nome_perfil}`, sub: `${doAno ? "Como este vídeo é montado." : "O que o Claude e o Studio sabem desta série."} Mudou algo? Clique em Analisar de novo na revisão.`, tamanho: "m" });
    const texto = (chave, rotulo, valor, dica = "") => `<div><label class="rotulo-campo">${esc(rotulo)}</label><input class="campo" data-f="${chave}" value="${esc(Array.isArray(valor) ? valor.join(", ") : valor == null ? "" : String(valor))}" placeholder="${esc(dica)}"></div>`;
    el.innerHTML = `<div class="serie-perfil"><div class="duas-colunas">
      ${doAno ? "" : texto("jogo", "Jogo", f.jogo) + texto("genero", "Gênero", f.genero, "plataforma, terror, RPG...")}
      <div><label class="rotulo-campo">Música</label><select class="campo" data-f="musica_modo"><option value="pontual" ${f.musica_modo === "pontual" ? "selected" : ""}>Só em alguns pontos</option><option value="cama" ${f.musica_modo === "cama" ? "selected" : ""}>O tempo todo, baixinha</option></select></div>
      ${texto("clima_musica", "Climas de música", f.clima_musica, r.climas.join(", "))}
      ${texto("duracao_alvo_min", "Duração do vídeo (min)", f.duracao_alvo_min, "vazio = o Studio calcula")}
      ${texto("modelo_titulo", "Modelo do título", f.modelo_titulo, "vazio = o Claude escreve no jeito do canal")}
      ${texto("palavras_intro", "Frases da sua intro", f.palavras_intro, "separe por vírgula")}${texto("palavras_despedida", "Frases da despedida", f.palavras_despedida, "separe por vírgula")}</div>
      <label class="opcao"><input type="checkbox" data-f="top10" ${f.top10 ? "checked" : ""}><span>Fazer o Top 10</span></label></div>
      <footer class="janela-pe"><span class="espaco"></span><button class="botao" data-b="voltar">Voltar</button><button class="botao principal" data-b="salvar">Salvar</button></footer>`;
    el.onclick = async (e) => {
      const b = e.target.closest("[data-b]");
      if (!b) return;
      if (b.dataset.b === "salvar") {
        const novo = {};
        el.querySelectorAll("[data-f]").forEach((c) => { novo[c.dataset.f] = c.type === "checkbox" ? c.checked : c.value; });
        if (!(await api("serie_perfil", { p: nome, perfil: novo }))) return;
        app.avisar("Perfil salvo.", "ok");
      }
      this._fecharJa();
      const i = app.telas.longos.item(nome);
      if (!i || i.codigo !== "serie_analisar") this.revisarSerie(nome);
    };
  },

  // ==================================================================== RETENCAO (depois de publicado)
  async retencaoDaSerie(nome) {
    const app = this.app, canal = await api("canal", {}, { calado: true });
    if (canal && canal.situacao.ligado && canal.contas) { // com o canal ligado nao precisa mais do Claude lendo o grafico
      app.avisar("Com o canal ligado, o Studio lê a retenção sozinho e já usa nas próximas séries. Clique no vídeo para ver as quedas e os picos.", "ok");
      return app.mostrarTela("canal");
    }
    const o = await app.dialogo.escolher({ titulo: "Ler a retenção", texto: "O Claude abre o YouTube Studio no seu Chrome e anota onde o público foi embora. O Studio descobre em qual momento foi e usa isso nas próximas séries.\n\n1. Copie o pedido e cole no Claude.\n2. Quando ele terminar, clique em “Já leu: aprender”.",
      opcoes: [{ valor: null, texto: "Cancelar" }, { valor: "aprender", texto: "Já leu: aprender" }, { valor: "pedir", texto: "Copiar o pedido", tipo: "principal" }] });
    if (o === "pedir") {
      const r = await api("serie_retencao", { p: nome });
      if (r) app.dialogo.texto({ titulo: "Pedido para o Claude", texto: r.texto, explicacao: r.copiado ? "Já copiei. Cole (Ctrl+V) no Claude." : "Copie e cole no Claude." });
    } else if (o === "aprender") {
      const r = await api("serie_aprender", { p: nome });
      if (r) app.dialogo.mostrar({ titulo: "Aprendi com a retenção", texto: r.quedas.length ? "Os momentos em que mais gente saiu:" : "O Claude não anotou nenhuma queda (o vídeo ainda pode estar sem dados).", lista: r.quedas });
    }
  },
});
