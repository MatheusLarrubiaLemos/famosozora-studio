// NOVO VÍDEO: uma janela só para começar qualquer vídeo. Primeiro o que é (episódio, melhores momentos ou retrospectiva), depois as
// caixinhas daquele tipo e, no fim, "O que o Studio vai fazer", que o dono confere antes de clicar em Fazer tudo. O que é
// obrigatório, a memória da série e a confirmação ficam em Python (interface_web/novo_video.py): aqui é só a tela.
"use strict";

const NV_TIPOS = [["episodio", "Episódio de série", "Uma gravação vira um episódio."], ["melhores", "Melhores momentos", "Vários episódios viram um vídeo."],
  ["retrospectiva", "Retrospectiva", "As lives do ano num vídeo só."]];
const NV_SIM_NAO = [[true, "Sim"], [false, "Não"]];
const NV_PAPO = [["fica", "Fica"], ["avisa", "Só me avise"], ["tirar", "Tirar"]];
const NV_LINHAS = ["corretor", "tirar_saidas", "tirar_esperas", "resumir_farm", "papo_chato"];

Object.assign(Janelas.prototype, {
  /** dados: {videos} (escolhidos ou arrastados), {item} (gravação da pasta esperando conferir), {tipo} ou nada. */
  async novoVideo({ videos = [], item = "", tipo = "" } = {}) {
    const r = await api("novo_video_opcoes", { videos, item });
    if (!r) return;
    const app = this.app, d = r.pedido;
    if (tipo) d.tipo = tipo;
    let partes = r.partes, mesmaLive = r.mesma_live, serie = r.da_serie, playlist = r.pasta_playlist, lives = null, conferi = false, vez = 0, vezSerie = 0, faltam = [];
    let doNome = r.do_nome; // o vídeo cujo nome disse a série
    const el = this.abrir({ titulo: "Novo vídeo", sub: "Preencha, confira e deixe com o Studio.", tamanho: "g" });
    el.innerHTML = `<div class="nv"><fieldset class="nv-tipos" data-c="tipo" aria-label="O que é"></fieldset><div class="nv-caixas" data-caixas></div><section class="nv-fazer" data-fazer></section></div>
      <div class="nv-frase" data-frase aria-live="polite"></div>
      <footer class="janela-pe nv-pe"><label class="opcao escondida" data-conferi><input type="checkbox"><span>Conferi tudo</span></label><span class="espaco"></span>
        <button class="nv-faltam escondida" data-b="faltam"></button><button class="botao" data-b="cancelar">Cancelar</button><button class="botao principal grande-m" data-b="fazer" disabled>Fazer tudo</button></footer>`;
    const q = (s) => el.querySelector(s);
    const tem = (c) => r.campos[d.tipo].includes(c);
    const opcoes = (campo, lista, sugestao) => lista.map(([v, nome, frase]) => `<label class="nv-op"><input type="radio" name="nv-${campo}" value="${esc(String(v))}" ${d[campo] === v ? "checked" : ""}>
      <span>${esc(nome)}${v === sugestao ? " <small>Recomendado</small>" : ""}${frase ? `<small> ${esc(frase)}</small>` : ""}</span></label>`).join("");
    const grupo = (campo, lista, sugestao) => `<fieldset class="nv-grupo" aria-label="${esc(r.nomes[campo])}">${opcoes(campo, lista, sugestao)}</fieldset>`;
    const caixa = (campo, nome, html, larga = false) => `<div class="nv-caixa ${larga ? "larga" : ""}" data-c="${campo}"><span class="rotulo-campo">${esc(nome)}</span>${html}</div>`;
    const precisaConferir = () => conhecida() || r.da_ponte; // preenchido pela memória da série ou pelo Claude: o dono olha antes
    /** Redesenha sem perder o lugar de quem está usando o teclado. */
    const semPerderFoco = (desenhar) => {
      const a = document.activeElement, dono = el.contains(a) && a.closest("[data-c]"), lista = (x) => [...x.querySelectorAll("input, button")];
      const n = dono ? lista(dono).indexOf(a) : -1, meio = a && a.type === "text" ? a.selectionStart : null;
      desenhar();
      if (n < 0 || document.contains(a)) return;
      const novo = q(`.nv [data-c="${dono.dataset.c}"]`), x = novo && lista(novo)[n];
      if (x) { x.focus(); if (meio !== null && x.type === "text") x.setSelectionRange(meio, meio); }
    };
    const conhecida = () => d.tipo !== "retrospectiva" && !!(serie && serie.lembra);
    const categoria = () => r.categorias.find((c) => c.id === (d.categoria || (serie && serie.categoria) || "plataforma"));

    // ---------------------------------------------------------- desenho
    const tipos = () => { q(".nv-tipos").innerHTML = NV_TIPOS.map(([v, nome, frase]) => `<label class="nv-op"><input type="radio" name="nv-tipo" value="${v}" ${d.tipo === v ? "checked" : ""}><span><strong>${nome}</strong><small>${frase}</small></span></label>`).join(""); };
    const video = () => {
      const linhas = partes.map((p, k) => `<div class="nv-parte"><div title="${esc(p.caminho)}">${esc(p.nome)}</div><small class="sub">${esc(p.detalhe)}</small><button class="botao fantasma icone pequeno" data-b="tirar" data-k="${k}" aria-label="Tirar ${esc(p.nome)}">${icone("fechar")}</button></div>`).join("");
      const aviso = partes.length > 1 ? (mesmaLive ? `<div class="sub">${partes.length} partes da mesma live. O Studio junta antes.</div>` : '<div class="aviso-amarelo">Estes vídeos não parecem partes da mesma live. Se não forem, tire os outros: eles seriam juntados nesta ordem.</div>') : "";
      return caixa("video", "Vídeo ou partes", `<div class="nv-partes">${linhas}</div>${aviso}<button class="botao" data-b="videos">${icone("mais")} ${partes.length ? "Adicionar parte" : "Escolher o vídeo"}</button>`, true);
    };
    const observacao = () => caixa("observacao", "Observação sobre o vídeo", `<div class="linha"><input class="campo" data-observacao maxlength="${r.observacao_max}" value="${esc(d.observacao)}" placeholder="Algo que o Studio precisa saber" aria-label="Observação" ${d.observacao_nenhuma ? "disabled" : ""}>
      <label class="opcao"><input type="checkbox" data-nenhuma ${d.observacao_nenhuma ? "checked" : ""}><span>Nenhuma</span></label></div>${serie && serie.observacao && serie.observacao !== d.observacao ? `<div class="nv-copiar"><span class="sub">No último vídeo desta série você escreveu: “${esc(serie.observacao)}”</span><button class="botao" data-b="copiar_observacao">${icone("copiar")} Usar esta</button></div>` : ""}`, true);
    const campoSerie = () => caixa("serie", "Série", `<input class="campo" data-serie list="nv-series" value="${esc(d.serie)}" placeholder="${d.tipo === "episodio" ? "Nome da série (opcional)" : "Nome da série"}" aria-label="Série"><datalist id="nv-series">${r.series.map((s) => `<option value="${esc(s)}">`).join("")}</datalist>
      ${d.tipo === "melhores" ? `<button class="botao fantasma" data-b="playlist">${icone("pasta")} Usar a pasta de uma playlist</button>` : ""}`);
    const duracao = () => caixa("duracao", "Duração em minutos", `<input class="campo curto" data-duracao inputmode="numeric" value="${d.duracao_alvo_min || ""}" aria-label="Duração em minutos"> <span class="sub">Vazio: o Studio decide.</span>`);
    const zoeira = () => (tem("zoeira") ? caixa("zoeira", "Zoeira", grupo("zoeira", r.zoeira.map((z) => [z.id, z.nome, z.frase]), "normal")) : "");
    const shorts = () => (tem("shorts") ? caixa("shorts", "Quer Shorts?", grupo("shorts", NV_SIM_NAO)) : "");
    const caixas = () => semPerderFoco(desenharCaixas), fazer = () => semPerderFoco(desenharFazer);
    const desenharCaixas = () => {
      let h = "";
      if (d.tipo === "episodio") {
        h = video() + campoSerie() + caixa("episodio", "Número do episódio", `<input class="campo curto" data-episodio inputmode="numeric" value="${d.episodio ?? ""}" aria-label="Número do episódio"> <span class="sub">Opcional.</span>`)
          + caixa("categoria", "Categoria do jogo", `${grupo("categoria", r.categorias.map((c) => [c.id, c.nome]), (serie && serie.categoria) || (serie ? "plataforma" : null))}<div class="sub" data-da-categoria>${d.categoria ? esc(categoria().frase) : ""}</div>`, true) + shorts() + observacao();
      } else if (d.tipo === "melhores") {
        const eps = (serie && serie.episodios) || [];
        h = campoSerie() + caixa("episodios", "Quais episódios entram", eps.length ? `<div class="nv-lista">${eps.map((e) => `<label><input type="checkbox" data-ep="${e.ep}" ${(d.episodios || []).includes(e.ep) ? "checked" : ""}><span>${e.ep}. ${esc(e.titulo)}</span></label>`).join("")}</div>` : `<div class="nada">${d.serie ? "Não achei episódios desta série neste PC." : "Escolha a série primeiro."}</div>`)
          + duracao() + caixa("top10", "Top 10", grupo("top10", NV_SIM_NAO)) + zoeira() + shorts() + observacao();
      } else {
        const linha = (l, k) => `<div class="nv-live" data-k="${k}"><label><input type="checkbox" data-live ${l.marcada ? "checked" : ""}><span>${esc(l.nome)}</span></label><input class="campo" type="date" data-data value="${esc(l.data)}" aria-label="Data de ${esc(l.nome)}"><input class="campo" data-jogo value="${esc(l.jogo)}" placeholder="Jogo" aria-label="Jogo de ${esc(l.nome)}"></div>`;
        h = caixa("ano", "Ano", `<input class="campo curto" data-ano inputmode="numeric" value="${d.ano ?? ""}" aria-label="Ano">`) + duracao()
          + caixa("lives", "Lives", lives === null ? '<div class="nada"><span class="girando"></span> Procurando as lives neste PC…</div>' : lives.length ? `<div class="nv-lista">${lives.map(linha).join("")}</div>` : '<div class="nada">Não achei lives deste ano neste PC.</div>', true) + zoeira() + observacao();
      }
      q("[data-caixas]").innerHTML = h;
    };
    const desenharFazer = () => {
      const linhas = NV_LINHAS.filter(tem), sugere = categoria().recomendado, lembra = conhecida() ? serie.lembra : null;
      q("[data-fazer]").innerHTML = linhas.length ? `<h3>O que o Studio vai fazer</h3>${linhas.map((c) => `<div class="nv-linha ${lembra && lembra[c] !== null && d[c] !== lembra[c] ? "nv-mudou" : ""}" data-c="${c}"><div><strong>${esc(r.nomes[c])}</strong><span class="sub">${esc(r.explica[c])}</span></div>${grupo(c, c === "papo_chato" ? NV_PAPO.filter(([v]) => r.papo.includes(v) || d.papo_chato === v) : NV_SIM_NAO, lembra && lembra[c] !== null ? undefined : sugere[c])}</div>`).join("")}` : "";
    };
    const botao = () => {
      const n = faltam.length + (precisaConferir() && !conferi ? 1 : 0), f = q('[data-b="faltam"]');
      q('[data-b="fazer"]').disabled = n > 0;
      q("[data-conferi]").classList.toggle("escondida", !precisaConferir());
      q("[data-conferi] input").checked = conferi;
      f.classList.toggle("escondida", !n);
      f.textContent = faltam.length ? (faltam.length === 1 ? "Falta 1 campo" : `Faltam ${faltam.length} campos`) : "Marque Conferi tudo";
    };
    const conferir = async () => { // quem sabe o que falta é o servidor: a mesma conta que ele repete no Fazer tudo
      const minha = ++vez, x = await api("novo_video_conferir", { pedido: d, lives: vaiDeLives() }, { calado: true });
      if (!x || minha !== vez || !document.contains(el)) return;
      faltam = [...(d.tipo === "episodio" && !partes.length ? ["video"] : []), ...x.faltam];
      q("[data-frase]").textContent = x.frase;
      botao();
    };
    const tudo = () => { tipos(); caixas(); fazer(); return conferir(); };
    const mudou = () => { el.querySelectorAll(".nv-falta").forEach((x) => x.classList.remove("nv-falta")); q('[data-b="fazer"]').disabled = true; conferir(); };

    // ---------------------------------------------------------- os dados
    const vaiDeLives = () => (d.tipo === "retrospectiva" ? (lives || []).filter((l) => l.marcada).map(({ arquivo, jogo, data, data_certa }) => ({ arquivo, jogo, data, data_certa })) : []);
    const buscarLives = async () => {
      const ano = d.ano;
      lives = null;
      const x = await api("retro_lives", { ano });
      if (!document.contains(el) || ano !== d.ano) return;
      lives = ((x && x.lives) || []).filter((l) => !l.data || l.data.startsWith(String(ano))).map((l) => ({ ...l, marcada: true }));
      if (d.tipo === "retrospectiva") { caixas(); conferir(); }
    };
    const usarSerie = async (nome, pasta = "") => {
      const minha = ++vezSerie, antes = serie && serie.lembra;
      d.serie = nome.trim().replace(/\s+/g, " ");
      conferi = false; botao();
      playlist = pasta;
      const x = d.serie ? await api("novo_video_serie", { serie: d.serie, pasta }) : null;
      if (!document.contains(el) || minha !== vezSerie) return; // já trocou de série outra vez: esta resposta não vale
      serie = x ? x.da_serie : null; doNome = ""; conferi = false; // o que ele marcou antes de a memória chegar não vale
      const l = serie && serie.lembra;
      for (const c of ["categoria", "shorts", "zoeira", ...NV_LINHAS]) d[c] = l ? l[c] : antes ? null : d[c]; // série nova: fica o que ele respondeu, nunca a memória da outra
      d.jogo = serie ? serie.jogo : "";
      d.episodio = (serie && serie.proximo) || (antes ? null : d.episodio);
      d.episodios = serie ? serie.episodios.map((e) => e.ep) : null;
      caixas(); fazer(); conferir();
      if (serie && !serie.categoria && d.tipo === "episodio") { // jogo que o Studio não conhece: pergunta uma vez ao Claude, sem segurar a tela
        const qual = serie, c = await api("novo_video_categoria", { jogo: serie.jogo }, { calado: true });
        if (c && c.categoria && serie === qual && document.contains(el)) { qual.categoria = c.categoria; if (!el.contains(document.activeElement) || !document.activeElement.matches(".campo")) { caixas(); fazer(); } }
      }
    };
    const trocarVideos = async (caminhos) => {
      const x = await api("novo_video_opcoes", { videos: caminhos });
      if (!x || !document.contains(el)) return;
      const saiu = (c) => !x.partes.some((p) => p.caminho === c), foiEmbora = doNome && saiu(doNome); // o vídeo que dizia a série
      const outro = !partes.length || partes.every((p) => saiu(p.caminho)) || foiEmbora;
      partes = x.partes; mesmaLive = x.mesma_live; item = ""; conferi = false; botao();
      if (x.pedido.serie && (outro || !d.serie)) { // outro vídeo, e o nome dele diz a série: a observação já escrita fica
        const { observacao: o, observacao_nenhuma: n } = d;
        vezSerie += 1; Object.assign(d, x.pedido, { tipo: d.tipo, observacao: o, observacao_nenhuma: n }); serie = x.da_serie; doNome = x.do_nome; fazer();
      } else if (foiEmbora) { d.episodio = null; await usarSerie(""); } // a série era do vídeo que saiu, e o novo não diz qual é
      caixas(); conferir();
    };

    el.onchange = (e) => {
      const a = e.target;
      if (a.type === "radio") {
        const campo = a.name.slice(3), valor = a.value === "true" ? true : a.value === "false" ? false : a.value;
        d[campo] = valor;
        if (campo === "tipo") {
          conferi = false;
          if (valor === "retrospectiva" && !d.ano) { d.ano = r.ano; buscarLives(); }
          if (valor === "melhores" && !d.episodios && serie) d.episodios = serie.episodios.map((x) => x.ep);
          caixas(); fazer();
        } else if (campo === "categoria") { q("[data-da-categoria]").textContent = categoria().frase; fazer(); }
        else if (NV_LINHAS.includes(campo) && conhecida()) a.closest(".nv-linha").classList.toggle("nv-mudou", serie.lembra[campo] !== null && serie.lembra[campo] !== valor);
        return mudou();
      }
      if (a.closest("[data-conferi]")) { conferi = a.checked; return botao(); }
      if ("serie" in a.dataset) return usarSerie(a.value);
      if ("nenhuma" in a.dataset) { d.observacao_nenhuma = a.checked; const o = q("[data-observacao]"); o.disabled = a.checked; if (a.checked) { d.observacao = ""; o.value = ""; } }
      if ("ep" in a.dataset) { const n = Number(a.dataset.ep); d.episodios = (d.episodios || []).filter((x) => x !== n).concat(a.checked ? [n] : []).sort((x, y) => x - y); }
      if ("ano" in a.dataset) { d.ano = Number(a.value) || null; caixas(); if (d.ano) buscarLives(); }
      const l = a.closest("[data-k]") && lives && lives[Number(a.closest("[data-k]").dataset.k)];
      if (l) { if ("live" in a.dataset) l.marcada = a.checked; if ("data" in a.dataset) { l.data = a.value; l.data_certa = !!a.value; } if ("jogo" in a.dataset) l.jogo = a.value; }
      mudou();
    };
    el.oninput = (e) => {
      const a = e.target.dataset;
      if ("observacao" in a) d.observacao = e.target.value;
      else if ("episodio" in a) d.episodio = Number(e.target.value) || null;
      else if ("duracao" in a) d.duracao_alvo_min = Number(String(e.target.value).replace(",", ".")) || null;
      else if ("serie" in a) { q('[data-b="fazer"]').disabled = true; return; } // só vale quando sair da caixa: aí a memória dela entra
      else return;
      mudou();
    };
    el.onclick = async (e) => {
      const b = e.target.closest("[data-b]"), o = b && b.dataset.b;
      if (!o) return;
      if (o === "cancelar") return this.fechar();
      if (o === "videos") { const x = await api("escolher_videos"); if (x && x.videos && x.videos.length) trocarVideos([...partes.map((p) => p.caminho), ...x.videos]); return; }
      if (o === "tirar") { const c = partes.filter((_, k) => k !== Number(b.dataset.k)).map((p) => p.caminho); if (c.length) return trocarVideos(c); partes = []; item = ""; caixas(); return conferir(); }
      if (o === "copiar_observacao") { d.observacao = serie.observacao; d.observacao_nenhuma = false; caixas(); return mudou(); }
      if (o === "playlist") { const x = await api("novo_video_pasta"); if (x && x.pasta) usarSerie(x.serie, x.pasta); return; }
      if (o === "faltam") {
        const alvo = faltam.length ? q(`.nv [data-c="${faltam[0]}"]`) : q("[data-conferi]");
        if (!alvo) return;
        if (faltam.length) alvo.classList.add("nv-falta");
        alvo.scrollIntoView({ block: "center" });
        (alvo.querySelector("input:checked") || alvo.querySelector("input:not(:disabled), button"))?.focus();
        return;
      }
      if (o !== "fazer") return;
      b.disabled = true;
      const dados = { pedido: d, item, videos: item ? [] : partes.map((p) => p.caminho), pasta_playlist: playlist, lives: vaiDeLives(), conferi };
      let x = await api("novo_video_confirmar", dados);
      if (x && x.pergunta) x = await app.dialogo.confirmar({ titulo: "Fazer de novo?", texto: x.pergunta, sim: "Fazer de novo" }) ? await api("novo_video_confirmar", { ...dados, mesmo_assim: true }) : null;
      if (!x) return botao();
      this._fecharJa();
      app.telas.prontos.carregar();
      app.avisar(x.pausada ? "Na fila. A edição automática está pausada: clique em Continuar na tela Automático." : "Pronto. Agora é com o Studio: o vídeo aparece em Automático quando terminar.", "ok");
    };
    if (d.tipo === "retrospectiva" && !d.ano) d.ano = r.ano;
    if (d.tipo === "retrospectiva") buscarLives();
    if (d.tipo === "melhores" && !d.episodios && serie) d.episodios = serie.episodios.map((x) => x.ep);
    tudo();
    setTimeout(() => q(`input[name="nv-tipo"]:checked`)?.focus(), 30);
  },
});
