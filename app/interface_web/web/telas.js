// AS TELAS do Studio (1.19.0, desenho "Grafite + Foco"): Shorts e Videos longos (a lista de projetos a esquerda e o
// cartao do projeto escolhido a direita, com a trilha de etapas e o botao laranja do proximo passo), Publicacao (a
// fila do YouTube), Reels e TikTok (o robo), Rodando agora (as tarefas) e Configuracoes. Os dados e os botoes
// sao os mesmos das telas antigas: vem do motor em Python (/api/lista, /api/acao: interface_web/dados.py,
// acoes.py e paginas.py).
"use strict";

const COR_SITUACAO = { pronto: "ok", agendar: "vez", revisar: "vez", publicar: "vez", gerar: "vez", cortes: "vez",
  transcrever: "vez", editar: "vez", retro_revisar: "vez", retro_montar: "",
  serie_revisar: "vez", serie_analisar: "vez", serie_escolher: "vez" };

function topoDaTela(titulo, sub, botoes = "") {
  return `<header class="tela-topo"><div><h1>${esc(titulo)}</h1>${sub ? `<div class="sub" data-sub>${esc(sub)}</div>` : ""}</div>
    <span class="espaco"></span>${botoes}</header>`;
}

function etapasHtml(etapas) {
  return (etapas || []).map((e, i) => `${i ? '<span class="etapa-traco">—</span>' : ""}
    <span class="etapa ${e.feito ? "feita" : ""} ${e.vez ? "vez" : ""}"><span class="etapa-bola"></span>${esc(e.nome)}${e.conta != null && e.conta !== "" ? ` <small>${esc(e.conta)}</small>` : ""}</span>`).join("");
}

// ====================================================================== SHORTS e VIDEOS LONGOS
class TelaProjetos {
  constructor(app, tipo) {
    this.app = app;
    this.tipo = tipo; // "shorts" ou "longos"
    this.el = $(`tela-${tipo}`);
    this.itens = [];
    this.escolhido = null;
    this.filtro = "";
    this.verFontes = false; // os episodios que so alimentam melhores momentos e retrospectiva (issue #46)
    this.montar();
  }

  montar() {
    const shorts = this.tipo === "shorts";
    const botoes = shorts
      ? `<button class="botao" data-b="lote">${icone("de_novo")} Gerar vários de uma vez</button>
         <button class="botao" data-b="publicar_todos">${icone("enviar")} Publicar todos os prontos</button>
         <button class="botao principal" data-b="adicionar">${icone("mais")} Adicionar live</button>`
      : `<button class="botao" data-b="serie_nova">${icone("estrela")} Melhores da série</button>
         <button class="botao" data-b="retro_nova">${icone("estrela")} Retrospectiva</button>
         <button class="botao" data-b="varias">${icone("de_novo")} Analisar várias</button>
         <button class="botao" data-b="juntar">${icone("juntar")} Juntar partes</button>
         <button class="botao principal" data-b="adicionar">${icone("mais")} Adicionar live</button>`;
    this.el.innerHTML = `${topoDaTela(shorts ? "Shorts" : "Vídeos longos", "", botoes)}
      <div class="proj-corpo">
        <section class="bloco proj-lista-bloco">
          <div class="proj-filtro"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
            <input type="text" placeholder="Filtrar pelo nome…" data-filtro aria-label="Filtrar"></div>
          <div class="proj-lista" data-lista></div>
          <button class="botao fantasma escondida" data-fontes></button>
        </section>
        <section class="proj-detalhe" data-detalhe></section>
      </div>`;
    this.el.querySelector("[data-filtro]").oninput = (e) => { this.filtro = e.target.value; this.desenharLista(); };
    this.el.querySelector(".tela-topo").onclick = (e) => {
      const b = e.target.closest("button[data-b]");
      if (!b) return;
      const qual = b.dataset.b;
      if (qual === "adicionar") this.app.adicionarLive(this.tipo === "longos");
      else if (qual === "lote") this.app.janelas.lote();
      else if (qual === "publicar_todos") this.app.janelas.publicarDe(api("publicar_todos"));
      else if (qual === "varias") this.app.janelas.analisarVarias(this.visiveis());
      else if (qual === "juntar") this.app.janelas.juntar([]);
      else if (qual === "retro_nova") this.app.janelas.novaRetrospectiva();
      else if (qual === "serie_nova") this.app.janelas.novaSerie();
    };
    this.el.querySelector("[data-fontes]").onclick = () => {
      this.verFontes = !this.verFontes;
      this.arrumarEscolhido();
      this.desenharLista();
      this.desenharDetalhe();
    };
    this.el.querySelector("[data-lista]").onclick = (e) => {
      const linha = e.target.closest("[data-nome]");
      if (linha) this.escolher(linha.dataset.nome);
    };
    this.el.querySelector("[data-lista]").oncontextmenu = (e) => {
      const linha = e.target.closest("[data-nome]");
      if (!linha) return;
      e.preventDefault();
      const nome = linha.dataset.nome;
      this.escolher(nome);
      abrirMenu(e.clientX, e.clientY, [{ texto: "Abrir a pasta", fazer: () => this.fazer("pasta", nome) }, null,
        { texto: "Excluir…", fazer: () => this.fazer("excluir", nome) }]);
    };
    this.el.querySelector("[data-detalhe]").onclick = (e) => {
      const b = e.target.closest("button[data-acao]");
      if (b && this.escolhido) this.fazer(b.dataset.acao, this.escolhido);
    };
  }

  async carregar() {
    let r;
    try { r = await (await fetch(`/api/lista?tipo=${this.tipo}`)).json(); } catch (e) { return; }
    this.itens = r.projetos || [];
    const sub = this.el.querySelector("[data-sub]") || Object.assign(document.createElement("div"), { className: "sub" });
    sub.dataset.sub = "";
    if (!sub.parentElement) this.el.querySelector(".tela-topo div").appendChild(sub);
    const meus = this.itens.filter((i) => !i.so_fonte);
    const faltam = meus.filter((i) => i.codigo !== "pronto" && i.codigo !== "sem_corte").length;
    sub.textContent = `${meus.length} projeto${meus.length === 1 ? "" : "s"}` + (faltam ? ` · ${faltam} esperando você` : "");
    this.arrumarEscolhido();
    this.desenharLista();
    this.desenharDetalhe();
  }

  /** O que a lista mostra. Os episodios que so servem de fonte ficam de fora, a nao ser que voce peca ou procure pelo nome. */
  visiveis() { return this.itens.filter((i) => !i.so_fonte || this.verFontes || this.filtro.trim()); }

  arrumarEscolhido() {
    const lista = this.visiveis();
    if (!lista.find((i) => i.nome === this.escolhido)) this.escolhido = lista.length ? lista[0].nome : null;
  }

  escolher(nome) {
    this.escolhido = nome;
    this.desenharLista();
    this.desenharDetalhe();
  }

  item(nome) { return this.itens.find((i) => i.nome === nome); }

  desenharLista() {
    const sem = (t) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    const f = sem(this.filtro.trim());
    const lista = this.visiveis().filter((i) => !f || sem(i.nome).includes(f));
    const caixa = this.el.querySelector("[data-lista]");
    const fontes = this.itens.filter((i) => i.so_fonte).length, bt = this.el.querySelector("[data-fontes]");
    bt.classList.toggle("escondida", !fontes || !!f);
    bt.textContent = this.verFontes ? "Esconder os episódios das séries" : `Mostrar os episódios das séries (${fontes})`;
    bt.title = "São os vídeos que o Studio usa para montar os melhores momentos e as retrospectivas. Você não precisa editar nenhum.";
    if (!f && !lista.length) {
      caixa.innerHTML = `<div class="nada" style="padding:16px">Nenhum projeto ainda. Clique em “Adicionar live”.</div>`;
      return;
    }
    caixa.innerHTML = lista.map((i) => {
      const cor = COR_SITUACAO[i.codigo] || "";
      const numeros = this.tipo === "shorts"
        ? `<span title="Shorts gerados / cortes">${esc(i.shorts)}</span>${i.publicados && i.publicados !== "—" ? `<span title="Publicados">${esc(i.publicados)} no ar</span>` : ""}`
        : `<span>${esc(i.edicao || "")}</span>`;
      const bolas = (i.etapas || []).map((e) => `<i class="${e.feito ? "feita" : e.vez ? "vez" : ""}"></i>`).join("");
      return `<button class="proj-linha ${i.nome === this.escolhido ? "escolhida" : ""}" data-nome="${esc(i.nome)}">
        <div class="proj-mini" style="background-image:url('/midia/capa?p=${encodeURIComponent(i.nome)}')"></div>
        <div class="proj-textos"><strong title="${esc(i.nome)}">${esc(i.nome)}</strong>
          <small class="sit ${cor}">${esc(i.situacao || "")}</small></div>
        <div class="proj-direita"><div class="proj-bolas">${bolas}</div><div class="proj-numeros">${numeros}</div></div></button>`;
    }).join("") || '<div class="nada" style="padding:16px">Nada com esse nome.</div>';
  }

  _botoesShorts(i) {
    const b = (acao, texto, ic, ativo = true) => `<button class="botao" data-acao="${acao}" ${ativo ? "" : "disabled"}>${icone(ic)} ${esc(texto)}</button>`;
    return [
      b("cortes", i.codigo === "cortes" ? "Escolher os cortes" : "Pedir cortes de novo", "cortes", i.transcrito),
      i.tem_escolha ? b("escolha", "Ver os trechos e as notas", "olho") : "",
      i.sugestoes ? b("sugestoes", `Dar nota às sugestões da série (${i.sugestoes})`, "feito", i.transcrito) : "",
      b("pedido_cortes", "Copiar o pedido para o Claude", "copiar", i.transcrito),
      b("colar_cortes", "Colar a resposta do Claude", "legenda", i.transcrito),
      b("gerar", i.tem_shorts ? "Gerar de novo" : "Gerar os Shorts", "de_novo", !["transcrever", "cortes", "sem_corte"].includes(i.codigo)),
      b("revisar", "Revisar os Shorts", "legenda", i.tem_shorts),
      b("publicar", "Publicar os Shorts", "enviar", i.tem_shorts),
      b("link", i.link ? "Mudar o link do vídeo completo" : "Link do vídeo completo", "link"),
      b("pasta_prontos", "Abrir a pasta dos Shorts", "pasta", i.tem_shorts),
      b("pasta", "Abrir a pasta do projeto", "pasta"),
      `<button class="botao perigo-leve" data-acao="excluir">${icone("lixo")} Excluir…</button>`,
    ].join("");
  }

  _botoesLongo(i) {
    const b = (acao, texto, ic, ativo = true) => `<button class="botao" data-acao="${acao}" ${ativo ? "" : "disabled"}>${icone(ic)} ${esc(texto)}</button>`;
    if (i.tipo === "compilacao") {
      return [b("retro_revisar", "Revisar a retrospectiva", "editar"), b("retro_montar", "Montar de novo (Claude)", "de_novo"),
        b("retro_gerar", "Gerar a retrospectiva", "tocar"), b("publicar_episodio", "Publicar", "enviar", i.tem_episodio),
        b("pasta_episodio", "Abrir a pasta do vídeo", "pasta", i.tem_episodio), b("pasta", "Abrir a pasta do projeto", "pasta"),
        `<button class="botao perigo-leve" data-acao="excluir">${icone("lixo")} Excluir…</button>`].join("");
    }
    if (i.tipo === "melhores_serie") {
      const tem = i.codigo !== "serie_analisar";
      return [b("serie_revisar", "Revisar os momentos", "editar", tem), b("serie_gerar", "Gerar os vídeos", "tocar", tem),
        b("serie_analisar", "Analisar de novo", "de_novo"), b("serie_perfil", i.do_ano ? "Ajustes do vídeo" : "Perfil da série", "pessoa"),
        i.do_ano ? "" : b("serie_escolher", "Escolher a duração", "comparar", i.codigo === "serie_escolher"), // a retrospectiva sai numa duracao so
        b("publicar_episodio", "Publicar", "enviar", i.tem_episodio && i.codigo !== "serie_escolher"), b("serie_retencao", "Pedir ao Claude para ler a retenção", "olho", i.tem_episodio),
        b("pasta_episodio", "Abrir a pasta dos vídeos", "pasta", i.tem_episodio), b("pasta", "Abrir a pasta do projeto", "pasta"),
        `<button class="botao perigo-leve" data-acao="excluir">${icone("lixo")} Excluir…</button>`].join("");
    }
    return [
      b("editor", "Abrir no editor de vídeo", "editar", i.transcrito),
      b("analisar", "Analisar de novo", "de_novo", i.transcrito),
      b("gerar_episodio", i.tem_episodio ? "Revisar e gerar de novo" : "Revisar e gerar o episódio", "tocar", i.transcrito),
      b("previa_episodio", "Prévia de 10 minutos", "olho", i.transcrito),
      b("edicao_pedir", "Pedir os cortes grandes ao Claude", "cortes", i.transcrito),
      b("edicao_copiar", "Copiar o pedido da edição", "copiar", i.transcrito),
      b("colar_edicao", "Colar a resposta do Claude", "legenda", i.transcrito),
      b("publicar_episodio", "Publicar o episódio", "enviar", i.tem_episodio),
      b("pasta_episodio", "Abrir a pasta do episódio", "pasta", i.tem_episodio),
      b("pasta", "Abrir a pasta do projeto", "pasta"),
      `<button class="botao perigo-leve" data-acao="excluir">${icone("lixo")} Excluir…</button>`,
    ].join("");
  }

  desenharDetalhe() {
    const caixa = this.el.querySelector("[data-detalhe]");
    const i = this.item(this.escolhido);
    if (!i) {
      caixa.innerHTML = `<div class="passo vazio-passo"><div class="passo-texto"><div class="passo-rotulo">Começar</div>
        <h1>Adicione uma live</h1><div class="passo-detalhe">O Studio transcreve, o Claude escolhe os melhores momentos e você só revisa.</div></div></div>`;
      return;
    }
    const rodando = this.app.tarefas.rodando().filter((t) => t.projeto === i.nome);
    const pronto = i.codigo === "pronto";
    caixa.innerHTML = `
      <section class="passo passo-projeto">
        <div class="passo-texto">
          <div class="passo-rotulo ${pronto ? "ok" : ""}">${esc(i.situacao || "")}</div>
          <h1>${esc(i.nome)}</h1>
          <div class="passo-etapas">${etapasHtml(i.etapas)}</div>
          <ul class="proj-linhas">${(i.linhas || []).map((l) => `<li>${esc(l)}</li>`).join("")}</ul>
        </div>
        <div class="passo-botoes">
          <button class="botao principal grande" data-acao="${esc(i.botao.acao)}">${esc(i.botao.texto)}</button>
        </div>
      </section>
      ${rodando.length ? `<section class="bloco"><div class="bloco-topo"><h2>Rodando neste projeto</h2></div>
        ${rodando.map((t) => tarefaHtml(t, false)).join("")}</section>` : ""}
      <section class="bloco"><div class="bloco-topo"><h2>Mais ações</h2></div>
        <div class="acoes-grade">${this.tipo === "shorts" ? this._botoesShorts(i) : this._botoesLongo(i)}</div></section>`;
  }

  /** O que cada botao faz (as mesmas perguntas da tela antiga). */
  async fazer(acao, nome) {
    const app = this.app;
    const i = this.item(nome) || { nome, codigo: "", tem_shorts: false };
    const p = nome;
    if (acao === "transcrever" || acao === "transcrever_longo") {
      if (await api(acao, { p })) app.avisar(`Transcrevendo “${p}”. Acompanhe em Rodando agora.`);
    } else if (acao === "cortes") {
      if (i.codigo !== "cortes" && i.codigo !== "transcrever" && !(await app.dialogo.confirmar({ titulo: "Pedir cortes de novo?",
        texto: i.codigo === "sem_corte" ? "O Claude já leu esta live e nenhum trecho passou na nota. Pedir de novo gasta o limite do Claude outra vez e costuma dar no mesmo: veja antes “Ver os trechos e as notas”."
          : "Os Shorts que você já gerou, editou ou agendou ficam no número deles. Os outros cortes dão lugar aos novos (a lista de agora vai para cortes_anterior.json).",
        sim: "Pedir de novo" }))) return;
      const r = await api("cortes", { p }, { comAviso: true, calado: true });
      if (r && r.aviso) {
        const copiar = await app.dialogo.confirmar({ titulo: "Escolher os cortes", texto: r.aviso, sim: "Copiar o pedido", nao: "Fechar" });
        if (copiar) this.fazer("pedido_cortes", p);
      } else if (r) app.avisar("O Claude está escolhendo os cortes. Acompanhe em Rodando agora.");
    } else if (acao === "pedido_cortes") {
      const r = await api("pedido_cortes", { p });
      if (r) app.dialogo.texto({ titulo: "Pedido para o Claude", texto: r.texto,
        explicacao: r.copiado ? "Já copiei. Cole (Ctrl+V) na conversa com o Claude e, quando ele responder, copie a resposta e clique em “Colar a resposta do Claude”." : "Copie e cole na conversa com o Claude." });
    } else if (acao === "gerar") {
      let refazer = false;
      if (i.tem_shorts) {
        const r = await app.dialogo.escolher({ titulo: "Gerar os Shorts", texto: "Este vídeo já tem Shorts gerados. O que fazer?",
          opcoes: [{ valor: null, texto: "Cancelar" }, { valor: "faltam", texto: "Só os que faltam" }, { valor: "todos", texto: "Refazer todos", tipo: "principal" }] });
        if (!r) return;
        refazer = r === "todos";
      }
      if (await api("gerar", { p, refazer })) app.avisar("Gerando os Shorts. Acompanhe em Rodando agora.");
    } else if (acao === "escolha") {
      app.janelas.escolhaDosShorts(p);
    } else if (acao === "sugestoes") {
      if (await api("escolha_sugestoes", { p })) app.avisar("O Claude está dando a nota das sugestões da série. Acompanhe em Rodando agora.");
    } else if (acao === "revisar") {
      app.janelas.revisarShorts(p);
    } else if (acao === "publicar") {
      app.janelas.publicarDe(api("publicar", { p }));
    } else if (acao === "link") {
      const link = await app.dialogo.perguntar({ titulo: "Link do vídeo completo", texto: "O link do vídeo inteiro no YouTube (vai na descrição dos Shorts). Vazio = sem link.", valor: i.link || "", dica: "https://youtube.com/..." });
      if (link !== null && (await api("link", { p, link }))) { app.avisar("Link salvo.", "ok"); this.carregar(); }
    } else if (acao === "pasta") api("pasta", { p });
    else if (acao === "pasta_prontos") api("pasta", { p, sub: "prontos" });
    else if (acao === "pasta_episodio") api("pasta", { p, sub: "episodio" });
    else if (acao === "excluir") app.janelas.excluir(p, this.tipo);
    else if (acao === "editor") app.abrirEditor(p);
    else if (acao === "edicao_pedir") {
      if (!(await app.dialogo.confirmar({ titulo: "Pedir os cortes grandes ao Claude", sim: "Pedir", texto: `O Claude lê a transcrição inteira de “${p}” e marca as partes sem jogo, os capítulos e o título. Gasta o limite do Claude.\n\nSe já tem uma edição, a de agora vai para edicao_anterior.json. Você revisa antes de gerar.` }))) return;
      if (await api("edicao_pedir", { p })) app.avisar("O Claude está lendo a live. Acompanhe em Rodando agora.");
    } else if (acao === "edicao_copiar") {
      const r = await api("edicao_copiar_pedido", { p });
      if (r) app.dialogo.texto({ titulo: "Pedido da edição", texto: r.texto, explicacao: `${r.copiado ? "Já copiei. " : ""}Cole na conversa com o Claude. Quando ele responder, copie a resposta e clique em “Colar a resposta do Claude”.` });
    } else if (acao === "colar_edicao" || acao === "colar_cortes") {
      const tipo = acao === "colar_edicao" ? "edicao" : "cortes";
      const texto = await app.dialogo.perguntar({ titulo: "Colar a resposta do Claude", multilinha: true, texto: tipo === "edicao" ? "Cole (Ctrl+V) a resposta inteira. Se esta live já tem uma edição, ela vai para edicao_anterior.json." : "Cole (Ctrl+V) a resposta inteira. Os cortes de agora dão lugar aos novos (os Shorts já gerados ficam)." });
      if (texto === null) return;
      const r = await api("claude_colar", { p, tipo, texto });
      if (!r) return;
      if (r.avisos.length) await app.dialogo.mostrar({ titulo: r.texto, lista: r.avisos }); else app.avisar(r.texto, "ok");
      this.carregar();
    }
    else if (acao === "analisar") {
      if (app.tarefas.rodando().some((t) => t.projeto === p && t.modulo === "autoedit.analisar")) return app.avisar("Esta live já está sendo analisada. Acompanhe em Rodando agora.", "info");
      if (!(await app.dialogo.confirmar({ titulo: "Analisar de novo", sim: "Analisar",
        texto: `Analisar “${p}” de novo?\n\nO que já estava pronto é reaproveitado: o Studio só refaz o que faltou ou mudou. Os cortes que você fez ou revisou ficam; as outras sugestões são trocadas.` }))) return;
      if (await api("analisar", { p })) app.avisar("Analisando a live. Acompanhe em Rodando agora.");
    }
    else if (acao === "gerar_episodio" || acao === "previa_episodio") {
      const previa = acao === "previa_episodio";
      if (!previa && (await app.janelas.revisarEpisodio(p))) return; // antes de gerar: as conversas que vao sair, os cartoes...
      if (!(await app.dialogo.confirmar({ titulo: previa ? "Prévia de 10 minutos" : "Gerar o episódio",
        texto: previa ? "Gera só os 10 primeiros minutos, para conferir o corte e o som antes do episódio inteiro." : "Não consegui abrir a revisão. Gera o episódio com a edição salva (o que sai e o que acelera). Uma live longa pode levar um tempo.",
        sim: previa ? "Gerar a prévia" : "Gerar" }))) return;
      if (await api(acao, { p })) app.avisar("Gerando. Acompanhe em Rodando agora.");
    } else if (acao === "publicar_episodio") {
      this._publicarEpisodio(p, {});
    } else if (acao === "serie_revisar") app.janelas.revisarSerie(p);
    else if (acao === "serie_gerar") app.janelas.gerarSerie(p);
    else if (acao === "serie_escolher") app.janelas.escolherDuracao(p);
    else if (acao === "serie_perfil") app.janelas.perfilDaSerie(p);
    else if (acao === "serie_retencao") app.janelas.retencaoDaSerie(p);
    else if (acao === "serie_analisar") {
      let r = await api("serie_analisar", { p });
      if (r && r.perguntar) {
        if (!(await app.dialogo.confirmar({ titulo: "Analisar de novo", texto: `${r.perguntar}\n\nAnalisar de novo?`, sim: "Analisar" }))) return;
        r = await api("serie_analisar", { p, mesmo_assim: true });
      }
      if (r) app.avisar("Analisando. Acompanhe em Rodando agora.");
    } else if (acao === "retro_revisar") app.janelas.retrospectiva(p);
    else if (acao === "retro_montar") {
      if (!(await app.dialogo.confirmar({ titulo: "Montar de novo", texto: "O Claude escolhe os momentos de novo e a lista de agora (com o que você mexeu) é trocada.\n\nMontar de novo?", sim: "Montar de novo" }))) return;
      if (await api("retro_montar", { p })) app.avisar("Montando. Acompanhe em Rodando agora.");
    } else if (acao === "retro_gerar") {
      if (await api("retro_gerar", { p })) app.avisar("Gerando a retrospectiva. Acompanhe em Rodando agora.");
    } else app.avisar("Esse botão ainda não existe.");
  }

  async _publicarEpisodio(p, extra) {
    const app = this.app;
    const r = await api("publicar_episodio", { p, ...extra });
    if (!r) return;
    if (r.tarefa && r.depois) {
      app.avisar("O episódio ainda não tem título: o Claude está escrevendo a partir da transcrição. A revisão abre quando ele terminar.", "info");
      app.tarefas.seguir(r.tarefa, () => this._publicarEpisodio(p, { pedir_textos: false }));
      return;
    }
    if (r.pergunta) {
      const n = r.pergunta.pergunta_shorts;
      const junto = await app.dialogo.escolher({ titulo: "Publicar os Shorts junto?",
        texto: `Este projeto tem ${n} Short(s) pronto(s).\n\nPublicar junto com o episódio? Assim cada Short sai com o link do vídeo longo na descrição, um por dia, depois do episódio.`,
        opcoes: [{ valor: null, texto: "Cancelar" }, { valor: "nao", texto: "Só o episódio" }, { valor: "sim", texto: "Publicar junto", tipo: "principal" }] });
      if (!junto) return;
      return this._publicarEpisodio(p, { ...extra, pedir_textos: false, com_shorts: junto === "sim" });
    }
    if (r.revisao) app.janelas.publicar(r.revisao);
  }
}

function tarefaHtml(t, completo = true) {
  const pct = t.pct == null ? null : Math.round(t.pct);
  const sit = t.situacao;
  const botoes = !completo ? "" : sit === "rodando"
    ? `${t.id === "lote" ? `<button class="botao" data-t="lote" data-id="lote">${icone("olho")} Abrir o lote</button>` : `<button class="botao" data-t="detalhes" data-id="${t.id}">${icone("olho")} Detalhes</button>`}
       <button class="botao perigo-leve" data-t="parar" data-id="${t.id}">${icone("parar")} Parar</button>`
    : `<button class="botao" data-t="detalhes" data-id="${t.id}">${icone("olho")} Detalhes</button>
       <button class="botao fantasma" data-t="dispensar" data-id="${t.id}">${icone("fechar")} Tirar da lista</button>`;
  const rotulo = { rodando: "", ok: "Terminou", erro: "Parou com erro", parado: "Parado" }[sit];
  return `<div class="tarefa tarefa-${sit}" data-id="${t.id}">
    <div class="tarefa-cabeca">
      <div class="tarefa-numero">${sit === "rodando" && pct != null ? `<strong>${pct}%</strong>` : sit === "ok" ? `<strong class="ok">${icone("feito")}</strong>` : ""}
        <span>${esc(sit === "rodando" ? t.falta || "" : rotulo)}</span></div>
      <span class="espaco"></span>${botoes}</div>
    <div class="tarefa-nome">${esc(t.titulo || t.nome)}${t.projeto ? ` <span class="sub">· ${esc(t.projeto)}</span>` : ""}</div>
    ${sit === "rodando" ? `<div class="barra"><div class="barra-cheia ${pct == null ? "indefinida" : ""}" style="width:${pct == null ? 100 : pct}%"></div></div>` : ""}
    <div class="tarefa-frase ${sit === "erro" ? "erro" : ""}">${esc(sit === "erro" ? t.erro : t.frase || "")}</div>
    ${t.pergunta && completo ? `<div class="tarefa-pergunta"><span>${esc(t.pergunta)}</span><input class="campo" data-resposta="${t.id}" placeholder="Sua resposta">
      <button class="botao principal" data-t="responder" data-id="${t.id}">Responder</button></div>` : ""}
    <pre class="tarefa-log escondida" data-log="${t.id}"></pre></div>`;
}

// ====================================================================== RODANDO AGORA
class TelaTarefas {
  constructor(app) {
    this.app = app;
    this.el = $("tela-tarefas");
    this.abertos = new Set();
    this.el.innerHTML = `${topoDaTela("Rodando agora", "O que o Studio está fazendo. Pode fechar esta tela: continua rodando.")}
      <section class="bloco" data-lista></section>`;
    this.el.onclick = async (e) => {
      const b = e.target.closest("button[data-t]");
      if (!b) return;
      const id = b.dataset.id;
      if (b.dataset.t === "lote") return this.app.janelas.lote();
      if (b.dataset.t === "detalhes") { this.abertos.has(id) ? this.abertos.delete(id) : this.abertos.add(id); this.desenhar(); }
      else if (b.dataset.t === "parar") {
        if (await app.dialogo.confirmar({ titulo: "Parar a tarefa?", texto: "O que já foi feito fica; o resto para agora.", sim: "Parar", perigo: true })) await api("parar", { id });
        app.tarefas.atualizar();
      } else if (b.dataset.t === "dispensar") { await api("dispensar", { id }); app.tarefas.atualizar(); }
      else if (b.dataset.t === "responder") {
        const campo = this.el.querySelector(`[data-resposta="${id}"]`);
        await api("responder", { id, texto: campo ? campo.value : "" });
      }
    };
  }

  async desenhar() {
    const lista = this.app.tarefas.lista;
    const caixa = this.el.querySelector("[data-lista]");
    const digitando = document.activeElement && document.activeElement.dataset && document.activeElement.dataset.resposta;
    if (digitando) return; // nao apaga o que voce esta escrevendo
    if (!lista.length) {
      caixa.innerHTML = '<div class="nada">Nada rodando. Quando você transcrever, gerar ou publicar, o andamento aparece aqui.</div>';
      return;
    }
    // 1.19.1: so troca o que mudou. Antes a lista inteira era desenhada de novo a cada 1,5 s e os botoes (Detalhes,
    // Parar) viravam botoes novos no meio do clique: o leitor de tela e a automacao do Claude perdiam o botao.
    const nada = caixa.querySelector(".nada");
    if (nada) nada.remove();
    const ids = new Set(lista.map((t) => t.id));
    for (const velho of [...caixa.querySelectorAll(".tarefa[data-id]")]) if (!ids.has(velho.dataset.id)) velho.remove();
    let antes = null;
    for (const t of lista) {
      const molde = document.createElement("template");
      molde.innerHTML = tarefaHtml(t).trim();
      const novo = molde.content.firstElementChild;
      let el = caixa.querySelector(`.tarefa[data-id="${t.id}"]`);
      const chave = `${t.situacao}|${t.pergunta || ""}`;
      if (el && el.dataset.chave === chave) {
        for (const parte of [".tarefa-numero", ".tarefa-nome", ".tarefa-frase"]) {
          const a = el.querySelector(parte), b = novo.querySelector(parte);
          if (a && b && a.innerHTML !== b.innerHTML) a.innerHTML = b.innerHTML;
        }
        const barra = el.querySelector(".barra"), barraNova = novo.querySelector(".barra");
        if (barra && barraNova && barra.innerHTML !== barraNova.innerHTML) barra.innerHTML = barraNova.innerHTML;
      } else {
        novo.dataset.chave = chave;
        if (el) el.replaceWith(novo); else caixa.appendChild(novo);
        el = novo;
      }
      const depois = antes ? antes.nextElementSibling : caixa.firstElementChild;
      if (depois !== el) caixa.insertBefore(el, depois);
      antes = el;
    }
    for (const log of caixa.querySelectorAll("[data-log]")) log.classList.toggle("escondida", !this.abertos.has(log.dataset.log));
    for (const id of this.abertos) {
      const log = caixa.querySelector(`[data-log="${id}"]`);
      if (!log) continue;
      log.classList.remove("escondida");
      const d = await (await fetch(`/api/tarefa?id=${id}`)).json().catch(() => ({}));
      log.textContent = (d.linhas || []).slice(-80).join("\n") || "(nada escrito ainda)";
      log.scrollTop = log.scrollHeight;
    }
  }

  carregar() { this.desenhar(); }
}

// ====================================================================== PUBLICACAO (a fila do YouTube)
class TelaPublicacao {
  constructor(app) {
    this.app = app;
    this.el = $("tela-publicacao");
    this.itens = [];
    this.sel = new Set();
    this.ultimo = null;
    this.relacionadosEm = 0; // quando leu a lista do "Video relacionado" e o estoque (0 = ler agora)
    this.el.innerHTML = `${topoDaTela("Publicação", "a fila do YouTube", `
      <button class="botao" data-b="escondidos">Mostrar os escondidos</button>
      <button class="botao" data-b="limpar">Limpar a lista</button>
      <button class="botao perigo-leve" data-b="apagar">Apagar tudo</button>
      <button class="botao principal" data-b="todos">${icone("enviar")} Publicar todos os Shorts prontos</button>`)}
      <div class="sub linha-modo" data-modo></div>
      <div class="sub linha-modo escondida" data-estoque></div>
      <div class="linha faixa-relacionado escondida" data-relacionado><span data-frase></span><span class="espaco"></span><button class="botao" data-ver>${icone("link")} <span></span></button></div>
      <section class="bloco tabela-bloco"><table class="tabela"><thead><tr><th>Quando (Brasília)</th><th>Tipo</th><th>Título</th><th>Situação</th><th>Link</th></tr></thead>
        <tbody data-corpo></tbody></table><div class="vazio-tabela escondida" data-vazio>Nada na fila ainda.<br>Revise um Short e clique em Publicar, ou use “Publicar todos os Shorts prontos”.</div></section>
      <section class="bloco barra-selecao escondida" data-acoes></section>`;
    this.el.querySelector(".tela-topo").onclick = (e) => this._topo(e);
    this.el.querySelector("[data-ver]").onclick = () => app.janelas.relacionados(this);
    this.el.querySelector("[data-corpo]").onclick = (e) => this._clicou(e);
    this.el.querySelector("[data-corpo]").ondblclick = (e) => { const tr = e.target.closest("tr[data-id]"); if (tr) this._acao("fila_abrir", [tr.dataset.id]); };
    this.el.querySelector("[data-corpo]").oncontextmenu = (e) => {
      const tr = e.target.closest("tr[data-id]");
      if (!tr) return;
      e.preventDefault();
      if (!this.sel.has(tr.dataset.id)) { this.sel = new Set([tr.dataset.id]); this.ultimo = tr.dataset.id; this.desenhar(); }
      const ids = [...this.sel];
      abrirMenu(e.clientX, e.clientY, [...(ids.length === 1 ? [{ texto: "Assistir o vídeo", fazer: () => this._acao("fila_assistir", ids) }, null] : []),
        { texto: ids.length > 1 ? `Tirar da fila (${ids.length})…` : "Tirar da fila…", fazer: () => this._acao("fila_tirar", ids) }]);
    };
    this.el.querySelector("[data-acoes]").onclick = (e) => { const b = e.target.closest("button[data-a]"); if (b) this._acao(b.dataset.a, [...this.sel]); };
    window.addEventListener("keydown", (e) => {
      if (app.tela !== "publicacao" || app.ocupado()) return;
      if (e.key === "Delete" && this.sel.size) this._acao("fila_tirar", [...this.sel]);
      if (e.ctrlKey && e.key.toLowerCase() === "a" && e.target.tagName !== "INPUT") { e.preventDefault(); this.sel = new Set(this.itens.map((i) => i.id)); this.desenhar(); }
    });
  }

  async carregar() {
    const r = await api("fila", {}, { calado: true });
    if (!r) return;
    for (const a of r.avisos || []) this.app.avisos.mostrar(a.texto, a.tipo, [], 9);
    this.itens = r.itens;
    this.direto = r.direto;
    this.el.querySelector("[data-modo]").textContent = `Shorts às 12:00 (Brasília), um por dia. Vai por: ${r.modo}. Clique num vídeo para ver as opções (Ctrl ou Shift: vários).`;
    const b = this.el.querySelector('[data-b="escondidos"]');
    b.textContent = `Mostrar os escondidos (${r.escondidos})`;
    b.classList.toggle("escondida", !r.escondidos);
    this.sel = new Set([...this.sel].filter((id) => this.itens.find((i) => i.id === id)));
    this.desenhar();
    this._relacionados();
  }

  /** A faixa dos Shorts sem o "Video relacionado". Le todos os projetos: no maximo uma vez por minuto. */
  async _relacionados() {
    if (Date.now() - this.relacionadosEm < 60000) return;
    this.relacionadosEm = Date.now();
    this._estoque();
    const r = await api("relacionados", {}, { calado: true });
    if (!r) return;
    for (const a of r.avisos) this.app.avisos.mostrar(a.texto, a.tipo, [], 9);
    const faixa = this.el.querySelector("[data-relacionado]");
    faixa.classList.toggle("escondida", !r.itens.length);
    faixa.classList.toggle("aviso-amarelo", r.prontos > 0);
    const partes = [r.esperando ? `${r.esperando} esperando o vídeo longo entrar no ar` : "", r.sem_longo ? `${r.sem_longo} sem um vídeo longo` : ""].filter(Boolean).join(" · ");
    faixa.querySelector("[data-frase]").textContent = r.prontos
      ? `${r.prontos === 1 ? "1 Short está" : `${r.prontos} Shorts estão`} sem o vídeo relacionado, o link clicável que leva do Short para o vídeo longo.`
      : `Vídeo relacionado dos Shorts: ${partes}.`;
    faixa.querySelector("[data-ver] span").textContent = r.prontos ? "Ver e ligar" : "Ver a lista";
  }

  /** Quantos Shorts prontos estao sem data e se ficou algum dia sem Short no meio da fila. */
  async _estoque() {
    const r = await api("estoque", {}, { calado: true });
    if (!r) return;
    const n = r.prontos;
    const partes = [
      n ? `Estoque: ${n === 1 ? "1 Short pronto sem data (cobre 1 dia)" : `${n} Shorts prontos sem data (cobrem ${n} dias)`}` : "Estoque: nenhum Short pronto sem data",
      r.ate ? `agendado até ${r.ate}` : "nenhum Short agendado",
      r.vazios.length ? `dias sem Short no meio da fila: ${r.vazios.slice(0, 5).join(", ")}${r.vazios.length > 5 ? "…" : ""}${n ? " (“Publicar todos” preenche esses dias primeiro)" : ""}` : "",
    ].filter(Boolean);
    const linha = this.el.querySelector("[data-estoque]");
    linha.textContent = `${partes.join(" · ")}.`;
    linha.classList.remove("escondida");
  }

  desenhar() {
    const corpo = this.el.querySelector("[data-corpo]");
    corpo.innerHTML = this.itens.map((i) => `<tr data-id="${i.id}" class="${this.sel.has(i.id) ? "sel" : ""} st-${i.status.replace(" ", "-")}">
      <td class="mono">${esc(i.quando)}</td><td>${esc(i.tipo)}</td><td class="titulo">${esc(i.titulo)}</td>
      <td><span class="selo selo-${i.status.replace(" ", "-")}">${esc(i.situacao)}</span>${i.avisos.length ? ' <small>falta algo</small>' : ""}</td>
      <td class="link">${i.link ? `<a href="#" data-link="${esc(i.link)}">${esc(i.link.replace(/^https?:\/\//, ""))}</a>` : ""}</td></tr>`).join("");
    this.el.querySelector("[data-vazio]").classList.toggle("escondida", this.itens.length > 0);
    this.el.querySelector(".tabela").classList.toggle("escondida", !this.itens.length);
    const acoes = this.el.querySelector("[data-acoes]");
    const sel = this.itens.filter((i) => this.sel.has(i.id));
    acoes.classList.toggle("escondida", !sel.length);
    if (!sel.length) return;
    const um = sel.length === 1 ? sel[0] : null;
    const podem = sel.filter((i) => ["na fila", "enviando", "erro"].includes(i.status)).length;
    const b = (a, texto, ic, ativo = true, cls = "") => `<button class="botao ${cls}" data-a="${a}" ${ativo ? "" : "disabled"}>${icone(ic)} ${esc(texto)}</button>`;
    acoes.innerHTML = `<div class="bloco-topo"><h2>${um ? esc(um.titulo) : `${sel.length} vídeos selecionados`}</h2></div>
      ${um && um.erro ? `<div class="erro-linha">Erro: ${esc(um.erro)}</div>` : ""}
      ${um && um.avisos.length ? `<div class="aviso-amarelo">Ficou faltando: ${um.avisos.map(esc).join("<br>")}</div>` : ""}
      <div class="acoes-grade">
        ${um ? b("fila_abrir", um.link ? "Abrir no YouTube" : "Abrir o pacote", "link", !!(um.link || um.pacote)) + b("fila_assistir", "Assistir o vídeo", "tocar") + b("fila_copiar_pedido", "Copiar pedido para o Claude", "copiar", um.pacote && !um.enviado) : ""}
        ${um && um.enviado && um.avisos.length ? b("envio_completar", "Completar o que faltou", "de_novo") : ""}
        ${um && (um.enviado ? um.status === "agendado" || um.status === "erro" : ["na fila", "erro"].includes(um.status)) ? b("envio_data", "Mudar a data…", "editar") : ""}
        ${b("fila_mandar_de_novo", `${this.direto ? "Mandar de novo" : "Mandar para o Claude de novo"}${podem > 1 ? ` (${podem})` : ""}`, "enviar", podem > 0)}
        ${b("fila_mandar_todos", "Mandar de novo todos os com erro", "de_novo")}
        ${um ? b("fila_agendado", "Marcar como agendado (já fiz)", "feito", um.status !== "publicado") : ""}
        ${b("fila_publicado", sel.length > 1 ? `Marcar como publicados (${sel.length})` : "Marcar como publicado", "feito")}
        ${b("fila_tirar", sel.length > 1 ? `Tirar da fila (${sel.length})` : "Tirar da fila", "lixo", true, "perigo-leve")}
      </div>`;
  }

  _clicou(e) {
    const a = e.target.closest("a[data-link]");
    if (a) { e.preventDefault(); window.open(a.dataset.link, "_blank"); return; }
    const tr = e.target.closest("tr[data-id]");
    if (!tr) return;
    const id = tr.dataset.id;
    if (e.shiftKey && this.ultimo) {
      const ids = this.itens.map((i) => i.id);
      const [x, y] = [ids.indexOf(this.ultimo), ids.indexOf(id)].sort((m, n) => m - n);
      ids.slice(x, y + 1).forEach((k) => this.sel.add(k));
    } else if (e.ctrlKey) this.sel.has(id) ? this.sel.delete(id) : this.sel.add(id);
    else this.sel = new Set([id]);
    this.ultimo = id;
    this.desenhar();
  }

  async _topo(e) {
    const b = e.target.closest("button[data-b]");
    if (!b) return;
    const app = this.app;
    if (b.dataset.b === "todos") return app.janelas.publicarDe(api("publicar_todos"));
    if (b.dataset.b === "escondidos") { await api("fila_mostrar_escondidos"); return this.carregar(); }
    if (b.dataset.b === "limpar") {
      if (!(await app.dialogo.confirmar({ titulo: "Limpar a lista", texto: "Tirar da lista os vídeos agendados, no ar ou com erro?\n\nNão cancela nada no YouTube. Os que ainda estão na fila ou com o Claude continuam aparecendo, e os dias já ocupados continuam valendo para os próximos Shorts. Dá para ver de novo em “Mostrar os escondidos”.", sim: "Limpar" }))) return;
      const r = await api("fila_limpar");
      if (r) app.avisar(r.texto, "ok");
    } else if (b.dataset.b === "apagar") {
      if (!this.itens.length) return app.avisar("A fila já está vazia.");
      if (!(await app.dialogo.confirmar({ titulo: "Apagar tudo", perigo: true, sim: "Apagar tudo",
        texto: "Apagar de vez todos os vídeos da fila, inclusive os escondidos, os agendados e os que ainda estão na fila?\n\nNão cancela nada no YouTube: se precisar, apague o agendamento no YouTube Studio.\nOs dias desses Shorts deixam de contar como ocupados e eles somem da tela Reels e TikTok.\n\nOs pacotes de publicação vão para a Lixeira. Os vídeos em si continuam na pasta. Não dá para desfazer." }))) return;
      const r = await api("fila_apagar_tudo");
      if (r) app.avisar(r.texto, "ok");
    }
    this.carregar();
  }

  async _acao(acao, ids) {
    const app = this.app;
    const sel = this.itens.filter((i) => ids.includes(i.id));
    let dados = { ids };
    if (acao === "fila_tirar") {
      const aviso = sel.some((i) => ["enviando", "agendado"].includes(i.status)) ? "\n\nAlgum já foi para o YouTube. Tirar da fila NÃO cancela no YouTube: se precisar, apague o agendamento no YouTube Studio." : "";
      const nome = sel.length === 1 ? `“${sel[0].titulo}”` : `os ${sel.length} vídeos selecionados`;
      if (!(await app.dialogo.confirmar({ titulo: "Tirar da fila", texto: `Tirar ${nome} da fila?${aviso}\n\nO vídeo e o pacote continuam na pasta.`, sim: "Tirar da fila", perigo: true }))) return;
    } else if (acao === "fila_agendado") {
      const link = await app.dialogo.perguntar({ titulo: "Marcar como agendado", texto: "Link do vídeo no YouTube (pode deixar vazio):", valor: sel[0] ? sel[0].link : "", sim: "Marcar" });
      if (link === null) return;
      dados.link = link;
    } else if (acao === "envio_data") {
      const v = await app.dialogo.perguntar({ titulo: "Mudar a data", texto: sel[0].enviado ? "Dia e hora novos (horário de Brasília). Muda também no YouTube." : "Dia e hora novos (horário de Brasília):", valor: sel[0].caixa, sim: "Mudar", calendario: true });
      if (v === null) return;
      dados.horario = v;
    } else if (acao === "fila_mandar_de_novo" || acao === "fila_mandar_todos") {
      const todos = acao === "fila_mandar_todos";
      if (!(await app.dialogo.confirmar({ titulo: "Mandar de novo", sim: "Mandar de novo",
        texto: (todos ? "Mandar de novo todos os vídeos com erro ou parados?" : "Mandar de novo?") + (this.direto ? "\n\nO Studio continua de onde parou e confere se o vídeo já não está no canal." : "\n\nAntes, confira no YouTube Studio se algum já não foi agendado, para não subir duas vezes.") }))) return;
      acao = "fila_mandar_de_novo";
      dados.todos_com_erro = todos;
    }
    const r = await api(acao, dados);
    if (r && r.texto) app.avisar(r.texto, "ok");
    if (r && r.tarefa && !r.texto) app.avisar("Mandando de novo...", "info");
    this.carregar();
  }
}

// ====================================================================== REELS E TIKTOK
class TelaRedes {
  constructor(app) {
    this.app = app;
    this.el = $("tela-redes");
    this.dados = null;
    this.sel = new Set();
    this.maisAntigos = false;
    this.el.innerHTML = `${topoDaTela("Reels e TikTok", "Os Shorts que já saíram no YouTube aparecem aqui no dia em que saem.", `
      <button class="botao" data-b="antigos">Mostrar mais antigos</button>
      <button class="botao" data-b="escondidos">Mostrar os escondidos</button>
      <button class="botao" data-b="contas">${icone("pessoa")} Contas do robô</button>
      <button class="botao principal" data-b="postar">${icone("tocar")} Postar</button>`)}
      <div class="contas-linha" data-contas></div>
      <section class="bloco tabela-bloco"><table class="tabela"><thead><tr><th>Quando</th><th>Título</th><th>TikTok</th><th>Reels</th><th>Situação</th></tr></thead>
        <tbody data-corpo></tbody></table><div class="vazio-tabela escondida" data-vazio></div></section>
      <section class="bloco barra-selecao escondida" data-detalhe></section>
      <div class="sub aviso-risco">O robô usa os sites do TikTok e do Instagram como você usaria. Isso pode ir contra as regras deles sobre automação. Com 1 post por dia o risco é baixo, mas não é zero.</div>`;
    this.el.querySelector(".tela-topo").onclick = (e) => this._topo(e);
    this.el.querySelector("[data-corpo]").onclick = (e) => {
      const tr = e.target.closest("tr[data-id]");
      if (!tr) return;
      const id = tr.dataset.id;
      if (e.ctrlKey) this.sel.has(id) ? this.sel.delete(id) : this.sel.add(id);
      else this.sel = new Set([id]);
      this.desenhar();
    };
    this.el.querySelector("[data-detalhe]").onclick = (e) => { const b = e.target.closest("button[data-a]"); if (b) this._acao(b.dataset.a, b.dataset.rede || ""); };
  }

  async carregar() {
    const r = await api("redes", { mais_antigos: this.maisAntigos }, { calado: true });
    if (!r) return;
    this.dados = r;
    this.sel = new Set([...this.sel].filter((id) => r.linhas.find((l) => l.id === id)));
    this.desenhar();
  }

  linhas() { return this.dados ? this.dados.linhas : []; }

  alvos() {
    const sel = this.linhas().filter((l) => this.sel.has(l.id));
    if (sel.length) return sel;
    const prontas = this.linhas().filter((l) => !l.motivo);
    return prontas.length === 1 ? prontas : [];
  }

  desenhar() {
    const d = this.dados;
    if (!d) return;
    this.el.querySelector("[data-contas]").innerHTML = Object.entries(d.contas).map(([r, ok]) =>
      `<span class="conta ${ok ? "ok" : "falta"}"><i></i>${esc(d.nomes[r])}: ${ok ? "conectado" : "não conectado"}</span>`).join("")
      + (d.robo ? '<span class="conta rodando"><span class="girando"></span> o robô está rodando</span>' : "");
    this.el.querySelector('[data-b="antigos"]').textContent = this.maisAntigos ? "Só os recentes" : "Mostrar mais antigos";
    const corpo = this.el.querySelector("[data-corpo]");
    corpo.innerHTML = d.linhas.map((l) => `<tr data-id="${l.id}" class="${this.sel.has(l.id) ? "sel" : ""} cor-${l.cor}">
      <td class="mono">${esc(l.quando)}</td><td class="titulo">${esc(l.titulo)}</td>
      ${["tiktok", "instagram"].map((r) => `<td><span class="selo rede-${l.redes[r].status}">${esc(l.redes[r].texto)}</span></td>`).join("")}
      <td>${esc(l.situacao)}</td></tr>`).join("");
    const vazio = this.el.querySelector("[data-vazio]");
    vazio.innerHTML = `Nenhum Short saiu no YouTube nos últimos ${d.dias} dias.<br>Eles aparecem aqui sozinhos no dia em que saem.`;
    vazio.classList.toggle("escondida", d.linhas.length > 0);
    this.el.querySelector(".tabela").classList.toggle("escondida", !d.linhas.length);
    // o botao laranja (o unico clique)
    const alvos = this.alvos();
    const nomes = d.ativas.map((r) => d.nomes[r]).join(" e ");
    let motivo = "";
    if (!d.tem_robo) motivo = "Falta a parte do robô. Atualize o Studio.";
    else if (d.robo) motivo = "O robô já está rodando. Espere ele terminar.";
    else if (!alvos.length) motivo = d.linhas.filter((l) => !l.motivo).length > 1 ? "Selecione os Shorts que quer postar." : "Nenhum Short liberado e pendente agora.";
    else if (alvos.every((l) => l.motivo)) motivo = alvos[0].motivo;
    const botao = this.el.querySelector('[data-b="postar"]');
    botao.disabled = !!motivo;
    botao.title = motivo;
    botao.innerHTML = `${icone("tocar")} ${alvos.length === 1 && !motivo ? `Postar “${esc(alvos[0].titulo.slice(0, 28))}” no ${nomes}` : alvos.length > 1 && !motivo ? `Postar ${alvos.length} Shorts no ${nomes}` : `Postar no ${nomes}`}`;
    // detalhe do escolhido
    const det = this.el.querySelector("[data-detalhe]");
    const l = d.linhas.find((x) => this.sel.has(x.id));
    det.classList.toggle("escondida", !l);
    if (!l) return;
    const b = (a, texto, ic, ativo = true, rede = "") => `<button class="botao" data-a="${a}" data-rede="${rede}" ${ativo ? "" : "disabled"}>${icone(ic)} ${esc(texto)}</button>`;
    const pode = (r) => l.liberado && l.tem_video && !d.robo && ["pendente", "erro", "precisa_login"].includes(l.redes[r].status);
    const erros = ["tiktok", "instagram"].filter((r) => l.redes[r].erro).map((r) => `${d.nomes[r]}: ${l.redes[r].erro}`);
    const porRede = ["tiktok", "instagram"].map((r) => {
      const s = l.redes[r].status;
      return [s !== "postado" ? b("redes_ja_esta", `Já está no ${d.nomes[r]}`, "feito", true, r) : "",
        s === "conferir" || s === "postado" ? b("redes_de_novo", `Postar de novo no ${d.nomes[r]}`, "de_novo", !d.robo, r) : "",
        s === "pulado" ? b("redes_voltar", `Voltar a postar no ${d.nomes[r]}`, "de_novo", true, r) : "",
        ["pendente", "erro", "precisa_login"].includes(s) ? b("redes_pular", `Não postar no ${d.nomes[r]}`, "fechar", true, r) : ""].join("");
    }).join("");
    det.innerHTML = `<div class="bloco-topo"><h2>${esc(l.titulo)}</h2><span class="sub">${esc(l.quando)} · ${esc(l.situacao)}</span></div>
      <div class="legenda-previa">${esc(l.legenda).replace(/\n/g, "<br>")}</div>
      <div class="sub">${["tiktok", "instagram"].map((r) => `${d.nomes[r]} ${l.contas[r]}`).join(" · ")}${l.legenda_editada ? " · legenda mudada por você" : " · a mesma legenda do YouTube"}</div>
      ${erros.length ? `<div class="erro-linha">${erros.map(esc).join("<br>")}</div>` : ""}
      <div class="acoes-grade">
        ${b("redes_so_tiktok", "Postar só no TikTok", "tocar", pode("tiktok"), "tiktok")}${b("redes_so_reels", "Postar só no Reels", "tocar", pode("instagram"), "instagram")}
        ${b("redes_mudar_legenda", "Mudar a legenda (só TikTok e Reels)", "editar")}${b("redes_voltar_legenda", "Voltar para a legenda do YouTube", "de_novo", l.legenda_editada)}
        ${b("redes_link", "Abrir no YouTube", "link", !!l.link)}${b("redes_assistir", "Assistir o vídeo", "tocar", l.tem_video)}${b("redes_print", "Ver o print do post / do erro", "olho")}
        ${porRede}${b("redes_esconder", "Esconder este Short", "fechar")}</div>`;
  }

  async _topo(e) {
    const b = e.target.closest("button[data-b]");
    if (!b) return;
    if (b.dataset.b === "antigos") { this.maisAntigos = !this.maisAntigos; return this.carregar(); }
    if (b.dataset.b === "escondidos") { const r = await api("redes_mostrar_escondidos"); if (r) this.app.avisar(r.texto); return this.carregar(); }
    if (b.dataset.b === "contas") return this.app.janelas.contasDoRobo(this);
    if (b.dataset.b === "postar") return this.postar(this.alvos().map((l) => l.id), []);
  }

  async postar(ids, so) {
    const app = this.app;
    const alvos = this.linhas().filter((l) => ids.includes(l.id));
    if (alvos.some((l) => l.situacao === "YouTube não confirmou") && !(await app.dialogo.confirmar({ titulo: "Reels e TikTok",
      texto: "O YouTube ainda não confirmou algum desses Shorts (está “com o Claude” ou deu erro na tela Publicação).\n\nPostar no TikTok e no Reels mesmo assim?", sim: "Postar" }))) return;
    if (alvos.length > 1 && !(await app.dialogo.confirmar({ titulo: "Reels e TikTok", texto: `Postar ${alvos.length} Shorts, um depois do outro?\n\n(Entre um e outro o robô espera 1 a 3 minutos.)`, sim: "Postar" }))) return;
    const r = await api("redes_postar", { ids, so });
    if (r) app.avisar("O robô começou. Acompanhe em Rodando agora.");
    this.carregar();
  }

  async _acao(a, rede) {
    const app = this.app;
    const l = this.linhas().find((x) => this.sel.has(x.id));
    if (!l) return;
    const ids = [l.id];
    if (a === "redes_so_tiktok" || a === "redes_so_reels") return this.postar(ids, [rede]);
    if (a === "redes_link") return window.open(l.link, "_blank");
    if (a === "redes_mudar_legenda") {
      const texto = await app.dialogo.perguntar({ titulo: "Mudar a legenda (só TikTok e Reels)", texto: "Esta legenda vale só para o TikTok e o Reels (o YouTube não muda).", valor: l.legenda, multilinha: true });
      if (texto === null) return;
      await api("redes_legenda", { ids, texto });
    } else if (a === "redes_de_novo") {
      if (!(await app.dialogo.confirmar({ titulo: "Postar de novo", perigo: true, sim: "Postar de novo", texto: `Tem CERTEZA que o Short NÃO está no ${this.dados.nomes[rede]}?\n\nConfira no celular antes: se ele estiver lá, vai ficar duplicado.` }))) return;
      await api("redes_status", { ids, rede, status: "pendente" });
      await this.carregar();
      return this.postar(ids, [rede]);
    } else if (a === "redes_voltar") await api("redes_status", { ids, rede, status: "pendente" });
    else if (a === "redes_pular") await api("redes_status", { ids, rede, status: "pulado" });
    else await api(a, { ids, rede });
    this.carregar();
  }
}

// ====================================================================== CONFIGURACOES
class TelaConfig {
  constructor(app) {
    this.app = app;
    this.el = $("tela-config");
    this.el.onclick = (e) => this._clicou(e);
    this.el.onchange = (e) => this._mudou(e);
  }

  async carregar() {
    const c = await api("config", {}, { calado: true });
    if (!c) return;
    const b = (acao, texto, extra = "") => `<button class="botao config-botao" data-c="${acao}" ${extra}>${esc(texto)}</button>`;
    const secao = (titulo, explica, corpo) => `<section class="bloco config-secao"><div class="bloco-topo"><h2>${esc(titulo)}</h2></div>
      ${explica ? `<div class="sub">${esc(explica)}</div>` : ""}<div class="config-corpo">${corpo}</div></section>`;
    const modos = Object.entries(c.modos).map(([k, t]) => `<label class="opcao"><input type="radio" name="modo" value="${k}" ${c.modo_claude === k ? "checked" : ""} data-chave="publicar_modo"><span>${esc(t)}</span></label>`).join("");
    const caixa = (chave, texto, ligado) => `<label class="opcao"><input type="checkbox" data-chave="${chave}" ${ligado ? "checked" : ""}><span>${esc(texto)}</span></label>`;
    const numero = (chave, texto, valor) => `<label class="linha-numero"><span>${esc(texto)}</span><input class="campo curto" data-chave="${chave}" value="${esc(String(valor))}"></label>`;
    this.el.innerHTML = `${topoDaTela("Configurações", `Versão ${c.versao}`)}
      <div class="config-colunas"><div class="config-coluna">
        ${secao("Pasta de trabalho", `Vídeos e projetos em produção ficam em: ${c.pasta}`, b("abrir:trabalho", "Abrir pasta de trabalho") + b("mudar_pasta", "Mudar pasta de trabalho…") + b("abrir:outro", "Pasta do outro (final dos vídeos longos)"))}
        ${secao("Legenda e Shorts", "", b("pessoas", "Pessoas e cores da legenda…") + b("maximo", `Máximo de Shorts por vídeo… (${c.maximo_shorts || "sem limite"})`) + b("abrir:vocabulario", "Vocabulário (nomes do canal)") + b("abrir:correcoes", "Correções automáticas") + b("abrir:descricao", "Descrição padrão do canal (vídeo longo)") + b("camera", "Marcar a câmera e o jogo (formato do Short)…") + b("abrir:config", "Configurações avançadas (config.json)"))}
        ${secao("Transcrição", `Sem placa NVIDIA, o Whisper roda no processador. Modelo: o "Melhor texto" erra bem menos (o "Mais rápido" chega a pular trechos da fala), mas demora mais. Threads: quantas partes do processador ele usa ao mesmo tempo (0 = automático: ${c.nucleos_fisicos} = um por núcleo; este PC tem ${c.nucleos_logicos} contando o Hyper-Threading). Com o automático, o Gerenciador de Tarefas costuma mostrar uns 50% de uso: é normal.`,
          Object.entries(c.modelos_cpu).map(([k, t]) => `<label class="opcao"><input type="radio" name="modelo_cpu" value="${esc(k)}" ${c.modelo_cpu === k ? "checked" : ""} data-chave="modelo_cpu"><span>${esc(t)}</span></label>`).join("") +
          numero("whisper_threads", "Threads do processador (0 = automático)", c.whisper_threads))}
        ${secao("Cortes automáticos (Auto-Edit)", "As regras que o Studio usa para sugerir cortes no vídeo longo, nos Shorts e nos melhores momentos.", b("regras", "Regras dos cortes automáticos…"))}
        ${secao("Músicas e efeitos sonoros", "", b("abrir:musicas", "Músicas de fundo (por clima)") + b("abrir:efeitos", "Efeitos sonoros (a pasta)") +
          b("sons", `Sons criados pelo Studio: ouvir e aprovar…${c.sons_para_ouvir ? ` (${c.sons_para_ouvir} para ouvir)` : ""}`))}
        ${secao("Efeitos de vídeo", "O zoom da raiva, o congelado da falha, o suspense... Ligue, desligue, mude a força e veja cada um num vídeo seu.", b("efeitos", "Ver e ajustar os efeitos…"))}
      </div><div class="config-coluna">
        ${secao("Espaço em disco", "Uma live de 9 h vira uns 12 GB de projeto, além da própria live. Passou do limite (ou o disco ficou com pouco espaço livre), o Studio avisa no Início e mostra os arquivos mais antigos para mandar para a Lixeira. 0 = desligado.",
          numero("limite_espaco_gb", "Limite do Studio (GB)", c.limite_espaco_gb) + numero("espaco_livre_minimo_gb", "Avisar com menos de (GB livres no disco)", c.espaco_livre_minimo_gb) + b("espaco", "Liberar espaço…"))}
        ${secao("Publicar no YouTube", "Quem envia o vídeo. Nada é publicado sem você revisar e clicar em Confirmar.",
          `<label class="opcao"><input type="radio" name="envio" value="claude" ${c.envio.modo === "claude" ? "checked" : ""}><span>O Claude, pelo seu Chrome</span></label>
          <label class="opcao"><input type="radio" name="envio" value="direto" ${c.envio.modo === "direto" ? "checked" : ""} ${c.envio.pode && c.envio.teste ? "" : "disabled"}><span>Direto pelo Studio (sobe privado e entra no ar na hora marcada)${c.envio.pode && c.envio.teste ? "" : " · antes, dê a permissão e faça o envio de teste"}</span></label>` + b("canal", "Permissão e envio de teste…"))}
        ${secao("Claude", "Como o Claude trabalha quando é ele que publica.",
          modos + caixa("traducao_ingles", "Pôr título e descrição em inglês como tradução no YouTube", c.ingles) + `<div class="sub config-resultado" data-resultado></div>` + b("login", "Entrar na conta do Claude") + b("logado", "Ver se o Claude está logado") + b("testar", "Testar: achar o Claude neste computador") + b("abrir:publicar", "Abrir a pasta dos pacotes de postagem"))}
        ${secao("Melhores momentos de série", "Vale para todas as séries novas. O que é de uma série só (jogo, música, frases da intro) fica no perfil dela.",
          c.melhores.escolhas.map(([k, t, op, v]) => `<label class="linha-numero"><span>${esc(t)}</span><select class="campo medio" data-chave="${k}">${Object.entries(op).map(([o, n]) => `<option value="${o}" ${o === v ? "selected" : ""}>${esc(n)}</option>`).join("")}</select></label>`).join("") +
          c.melhores.numeros.map(([k, t, v]) => numero(k, t, v)).join("") + c.melhores.liga.map(([k, t, v]) => caixa(k, t, v)).join(""))}
        ${secao("Qualidade", "Para saber se o vídeo que sai está ficando melhor: compare o mesmo material feito pela versão anterior e por esta, e marque quais dos seus Shorts são bons e quais são ruins.",
          b("comparar", "Comparar com a versão anterior…") + b("kit", "Marcar Shorts bons e ruins (kit ouro)…"))}
        ${secao("Placa da Intel", "Para PC sem placa NVIDIA. O Studio monta 20 segundos de um vídeo seu nos dois jeitos (processador e placa da Intel) e só passa a usar a placa se a imagem sair igual e for mais rápido. Leva alguns minutos.",
          `<div class="sub config-resultado">${esc(c.intel)}</div>` + b("intel", "Medir a placa da Intel"))}
        ${secao("Atualizações", `Você está na versão ${c.versao}.`, caixa("verificar_atualizacoes", "Procurar atualizações (ao abrir e de hora em hora)", c.verificar_atualizacoes) + b("atualizacao", "Procurar atualização agora") + `<div class="sub config-resultado" data-atualizacao></div>`)}
        ${secao("Ajuda", "", b("bug", "Reportar bug…") + b("novidades", "Novidades de cada versão") + b("guia:como_usar", "Guia: COMO USAR") + b("guia:publicar", "Guia: PUBLICAR no YouTube") + b("guia:obs", "Guia: gravar no OBS (voz separada e atalho para marcar momentos)") + b("guia:diretrizes", "Diretrizes do canal (o que o Claude segue)") + (c.instalado ? b("gpu", "Ativar placa de vídeo NVIDIA") : b("dependencias", "Atualizar dependências (modo desenvolvedor)")))}
      </div></div>`;
  }

  async _clicou(e) {
    const b = e.target.closest("button[data-c]");
    if (!b) return;
    const app = this.app;
    const [acao, qual] = b.dataset.c.split(":");
    if (acao === "abrir") api("config_abrir", { qual });
    else if (acao === "guia") api("config_guia", { qual });
    else if (acao === "mudar_pasta") { const r = await api("config_mudar_pasta"); if (r && r.texto) app.avisar(r.texto, "info"); }
    else if (acao === "pessoas") app.janelas.pessoas();
    else if (acao === "camera") app.janelas.camera();
    else if (acao === "regras") app.janelas.regrasDeCorte();
    else if (acao === "bug") app.janelas.reportarBug();
    else if (acao === "novidades") api("config_guia", { qual: "novidades" });
    else if (acao === "dependencias") { if (await api("config_dependencias")) app.avisar("Abri uma janela preta que baixa o que faltar. Quando ela terminar, feche e abra o Studio."); }
    else if (acao === "espaco") app.janelas.espaco();
    else if (acao === "canal") app.janelas.ligarCanal();
    else if (acao === "comparar") app.janelas.compararVersoes();
    else if (acao === "kit") app.janelas.kitOuro();
    else if (acao === "efeitos") app.janelas.efeitos();
    else if (acao === "sons") app.janelas.sons();
    else if (acao === "intel") { const r = await api("qualidade_intel"); if (r) app.avisar(`Medindo com o vídeo “${r.video}”. Acompanhe em Rodando agora; o resultado aparece aqui.`, "info"); }
    else if (acao === "gpu") { if (await api("config_gpu")) app.avisar("Ativando a placa de vídeo. Acompanhe em Rodando agora."); }
    else if (acao === "atualizacao") {
      const caixa = this.el.querySelector("[data-atualizacao]");
      caixa.innerHTML = '<span class="girando"></span> Procurando...';
      const r = await api("procurar_atualizacao", { manual: true });
      if (r && r.atualizacao) { app._mostrarAtualizacao(r.atualizacao); caixa.className = "config-resultado aviso"; caixa.textContent = `${r.atualizacao.texto} Clique em “Atualizar” na barra da esquerda.`; }
      else if (r && r.situacao === "igual") { caixa.className = "config-resultado ok"; caixa.textContent = "Você já está com a versão mais nova."; }
      else { caixa.className = "config-resultado aviso"; caixa.textContent = (r && r.motivo) || "Não consegui procurar. Tente de novo."; }
    } else if (acao === "maximo") {
      const atual = (b.textContent.match(/\((\d+)\)/) || [])[1] || "";
      const v = await app.dialogo.perguntar({ titulo: "Máximo de Shorts por vídeo", texto: "Teto de Shorts por vídeo (deixe vazio = sem limite).\nÉ só um teto, nunca uma meta: o Claude manda só os cortes que valem a pena.", valor: atual });
      if (v !== null && (await api("config_salvar", { chave: "maximo_shorts", valor: v }))) this.carregar();
    } else if (acao === "login") {
      entrarNoClaude(app);
    } else if (acao === "logado") {
      const caixa = this.el.querySelector("[data-resultado]");
      caixa.className = "config-resultado";
      caixa.innerHTML = '<span class="girando"></span> Perguntando ao Claude... (alguns segundos)';
      const r = await api("config_conferir_login");
      caixa.className = `config-resultado ${r && r.logado ? "ok" : "aviso"}`;
      caixa.textContent = r ? r.texto : "Não consegui conferir agora. Tente de novo.";
    } else if (acao === "testar") {
      const caixa = this.el.querySelector("[data-resultado]");
      caixa.innerHTML = '<span class="girando"></span> Procurando...';
      const r = await api("config_testar_claude");
      caixa.className = `config-resultado ${r && r.ok ? "ok" : "aviso"}`;
      caixa.innerHTML = r ? esc(r.texto).replace(/\n/g, "<br>") : "";
    }
  }

  async _mudou(e) {
    if (e.target.name === "envio") {
      if (await api("envio_escolher", { modo: e.target.value })) this.app.avisar("Salvo.", "ok");
      return this.carregar();
    }
    const c = e.target.dataset && e.target.dataset.chave;
    if (!c) return;
    const valor = e.target.type === "checkbox" ? e.target.checked : e.target.value;
    if (await api("config_salvar", { chave: c, valor })) this.app.avisar("Salvo.", "ok");
  }
}

window.TelaProjetos = TelaProjetos;
window.TelaTarefas = TelaTarefas;
window.TelaPublicacao = TelaPublicacao;
window.TelaRedes = TelaRedes;
window.TelaConfig = TelaConfig;
window.tarefaHtml = tarefaHtml;
window.etapasHtml = etapasHtml;
