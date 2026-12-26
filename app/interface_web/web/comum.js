// PECAS COMUNS das telas novas (1.19.0): falar com o motor (api), as perguntas (Dialogo: Sim/Nao, escolher, escrever),
// os avisos do canto com botoes (Avisos) e o acompanhamento das tarefas que rodam (Tarefas: o "Rodando agora").
// Tudo no desenho "Grafite + Foco" (cartoes arredondados, laranja so no botao principal).
"use strict";

const ICONES = {
  mais: '<path d="M12 5v14M5 12h14"/>',
  pasta: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  lixo: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  copiar: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
  tocar: '<path d="M7 4.5v15l12-7.5z"/>',
  enviar: '<path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/>',
  feito: '<path d="m5 12 5 5L20 7"/>',
  calendario: '<path d="M5 5h14a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zM4 10h16M8 3v4M16 3v4"/>',
  fechar: '<path d="M6 6l12 12M18 6 6 18"/>',
  editar: '<path d="M4 20h4L19 9l-4-4L4 16z"/>',
  de_novo: '<path d="M4 4v6h6"/><path d="M20 12a8 8 0 0 0-14.9-4L4 10"/><path d="M20 20v-6h-6"/><path d="M4 12a8 8 0 0 0 14.9 4l1.1-2"/>',
  subir: '<path d="m6 15 6-6 6 6"/>',
  descer: '<path d="m6 9 6 6 6-6"/>',
  cortes: '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M20 4 8.1 15.9M14.5 14.5 20 20M8.1 8.1 12 12"/>',
  legenda: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 15h4M14 15h3M7 11h2M12 11h5"/>',
  juntar: '<path d="M8 3v6a4 4 0 0 0 4 4 4 4 0 0 1 4 4v4M16 3v6a4 4 0 0 1-4 4"/>',
  estrela: '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
  alerta: '<path d="M12 3.5 2.5 20h19L12 3.5zM12 10v4.5M12 17.4v.1"/>',
  olho: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  parar: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  comparar: '<rect x="3" y="5" width="8" height="14" rx="1.5"/><rect x="13" y="5" width="8" height="14" rx="1.5"/>',
  pessoa: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  ideia: '<path d="M9.5 18h5M10.5 21h3"/><path d="M12 3a6 6 0 0 0-3.7 10.7c.8.7 1.2 1.4 1.2 2.3h5c0-.9.4-1.6 1.2-2.3A6 6 0 0 0 12 3z"/>',
  disco: '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6"/>',
};
const icone = (nome) => `<svg viewBox="0 0 24 24">${ICONES[nome] || ""}</svg>`;

// ---------------------------------------------------------- falar com o motor
async function api(acao, dados = {}, opcoes = {}) {
  let r;
  try {
    const resp = await fetch("/api/acao", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ acao, ...dados }) });
    r = await resp.json();
  } catch (e) {
    window.app.avisar("O Studio não respondeu. Tente de novo.", "erro");
    return null;
  }
  if (r.aviso) { if (!opcoes.calado) window.app.avisar(r.aviso, "aviso"); return opcoes.comAviso ? r : null; }
  if (r.erro) { window.app.avisar(`Deu erro: ${r.erro}`, "erro"); return null; }
  if (r.copiar) await copiarTexto(r.copiar);
  if (r.tarefa && window.app.tarefas) window.app.tarefas.comecou(r.tarefa);
  return r;
}

async function copiarTexto(texto) {
  const r = await fetch("/api/acao", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ acao: "copiar", texto }) }).then((x) => x.json()).catch(() => ({}));
  if (r.ok) return true;
  try { await navigator.clipboard.writeText(texto); return true; } catch (e) { return false; }
}

const mini = (caminho, l, a, s) => `/midia/mini?c=${encodeURIComponent(caminho)}&l=${l}&a=${a}${s != null ? `&s=${s}` : ""}`;
const arq = (caminho) => `/midia/arq?c=${encodeURIComponent(caminho)}`;

// ---------------------------------------------------------- perguntas (no lugar das caixinhas do Windows)
class Dialogo {
  constructor() { this.fundo = $("dialogo"); this.fila = Promise.resolve(); }

  _abrir(html, montar) {
    // uma pergunta de cada vez: a segunda espera a primeira fechar
    const proxima = this.fila.then(() => new Promise((fim) => {
      this.fundo.innerHTML = `<div class="dialogo-caixa" role="dialog">${html}</div>`;
      this.fundo.classList.remove("escondida");
      const caixa = this.fundo.firstElementChild;
      const fechar = (valor) => {
        this.fundo.classList.add("escondida");
        this.fundo.innerHTML = "";
        window.removeEventListener("keydown", tecla, true);
        fim(valor);
      };
      const tecla = (e) => {
        if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); fechar(null); }
        else if (e.key === "Enter" && e.target.tagName !== "TEXTAREA") {
          const b = caixa.querySelector(".botao.principal, .botao.perigo");
          if (b) { e.preventDefault(); e.stopPropagation(); b.click(); }
        }
      };
      window.addEventListener("keydown", tecla, true);
      this.fundo.onclick = (e) => { if (e.target === this.fundo) fechar(null); };
      montar(caixa, fechar);
      const foco = caixa.querySelector("input, textarea") || caixa.querySelector(".botao.principal, .botao.perigo");
      if (foco) setTimeout(() => foco.focus(), 30);
    }));
    this.fila = proxima.catch(() => {});
    return proxima;
  }

  /** opcoes: [{valor, texto, tipo: "principal" | "perigo" | ""}] (a ultima e a da direita). Devolve o valor ou null. */
  escolher({ titulo, texto = "", opcoes, lista = null }) {
    const corpo = texto ? `<div class="dialogo-texto">${esc(texto).replace(/\n/g, "<br>")}</div>` : "";
    const itens = lista ? `<ul class="dialogo-lista">${lista.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : "";
    const html = `<h2>${esc(titulo)}</h2>${corpo}${itens}<div class="dialogo-botoes">
      ${opcoes.map((o, k) => `<button class="botao ${o.tipo || ""}" data-k="${k}">${esc(o.texto)}</button>`).join("")}</div>`;
    return this._abrir(html, (caixa, fechar) => {
      caixa.querySelectorAll("button[data-k]").forEach((b) => (b.onclick = () => fechar(opcoes[Number(b.dataset.k)].valor)));
    });
  }

  async confirmar({ titulo, texto = "", sim = "Sim", nao = "Cancelar", perigo = false, lista = null }) {
    const r = await this.escolher({ titulo, texto, lista, opcoes: [{ valor: false, texto: nao }, { valor: true, texto: sim, tipo: perigo ? "perigo" : "principal" }] });
    return r === true;
  }

  mostrar({ titulo, texto = "", lista = null, botao = "Entendi" }) {
    return this.escolher({ titulo, texto, lista, opcoes: [{ valor: true, texto: botao, tipo: "principal" }] });
  }

  /** Uma caixa para escrever. Devolve o texto (pode ser "") ou null se cancelou. */
  perguntar({ titulo, texto = "", valor = "", sim = "Salvar", multilinha = false, dica = "", calendario = false }) {
    const campo = multilinha
      ? `<textarea class="campo" rows="8">${esc(valor)}</textarea>`
      : `<input class="campo" type="text" value="${esc(valor)}" placeholder="${esc(dica)}" ${calendario ? "data-calendario" : ""}>`;
    const html = `<h2>${esc(titulo)}</h2>${texto ? `<div class="dialogo-texto">${esc(texto).replace(/\n/g, "<br>")}</div>` : ""}
      ${campo}<div class="dialogo-botoes"><button class="botao" data-nao>Cancelar</button>
      <button class="botao principal" data-sim>${esc(sim)}</button></div>`;
    return this._abrir(html, (caixa, fechar) => {
      const c = caixa.querySelector(".campo");
      caixa.querySelector("[data-nao]").onclick = () => fechar(null);
      caixa.querySelector("[data-sim]").onclick = () => fechar(c.value);
    });
  }

  /** Mostra um texto grande (o pedido para o Claude) com o botao Copiar. */
  texto({ titulo, texto, explicacao = "" }) {
    const html = `<h2>${esc(titulo)}</h2>${explicacao ? `<div class="dialogo-texto">${esc(explicacao)}</div>` : ""}
      <textarea class="campo" rows="12" readonly>${esc(texto)}</textarea>
      <div class="dialogo-botoes"><button class="botao" data-nao>Fechar</button>
      <button class="botao principal" data-sim>${icone("copiar")} Copiar</button></div>`;
    return this._abrir(html, (caixa, fechar) => {
      caixa.querySelector("[data-nao]").onclick = () => fechar(null);
      caixa.querySelector("[data-sim]").onclick = async () => {
        await copiarTexto(texto);
        window.app.avisar("Copiado. Cole (Ctrl+V) na conversa com o Claude.", "ok");
        fechar(true);
      };
    });
  }
}

// ---------------------------------------------------------- avisos do canto (com botoes)
class Avisos {
  constructor() { this.caixa = $("avisos"); }

  /** tipo: info | ok | aviso | erro. botoes: [{texto, fazer}]. segundos: some sozinho (0 = so fechando). */
  mostrar(texto, tipo = "info", botoes = [], segundos = 6) {
    const el = document.createElement("div");
    el.className = `aviso-canto ${tipo}`;
    el.innerHTML = `<div class="aviso-texto">${esc(texto).replace(/\n/g, "<br>")}</div>
      <button class="aviso-x" title="Fechar">${icone("fechar")}</button>
      ${botoes.length ? `<div class="aviso-botoes">${botoes.map((b, k) => `<button class="botao ${k ? "" : "principal"}" data-k="${k}">${esc(b.texto)}</button>`).join("")}</div>` : ""}`;
    const fechar = () => { el.classList.add("saindo"); setTimeout(() => el.remove(), 200); };
    el.querySelector(".aviso-x").onclick = fechar;
    el.querySelectorAll("button[data-k]").forEach((b) => (b.onclick = () => { fechar(); botoes[Number(b.dataset.k)].fazer(); }));
    this.caixa.appendChild(el);
    while (this.caixa.children.length > 4) this.caixa.firstElementChild.remove();
    if (segundos) setTimeout(fechar, segundos * 1000);
  }
}

// ---------------------------------------------------------- tarefas (o que esta rodando)
class Tarefas {
  constructor(app) {
    this.app = app;
    this.lista = [];
    this.situacao = {}; // id -> situacao da ultima vez (para saber quando terminou)
    this.depois = {}; // id -> funcao chamada quando terminar (deu certo ou nao)
    this.atualizar();
    setInterval(() => this.atualizar(), 1500);
  }

  comecou(id) {
    this.situacao[id] = "rodando";
    this.atualizar();
  }

  /** Chama fazer(tarefa) quando a tarefa terminar. Se ela devolver true, quem pediu ja mostrou o resultado (sem aviso). */
  seguir(id, fazer) { this.depois[id] = fazer; }

  rodando() { return this.lista.filter((t) => t.situacao === "rodando"); }

  async atualizar() {
    let r;
    try { r = await (await fetch("/api/tarefas")).json(); } catch (e) { return; }
    this.lista = r.tarefas || [];
    let terminou = false;
    for (const t of this.lista) {
      const antes = this.situacao[t.id];
      this.situacao[t.id] = t.situacao;
      if (antes === "rodando" && t.situacao !== "rodando") { terminou = true; this._terminou(t); }
    }
    const n = this.rodando().length;
    $("menu-conta").textContent = n;
    $("menu-conta").classList.toggle("escondida", !n);
    if (this.app.tela === "tarefas") this.app.telas.tarefas.desenhar();
    if (terminou) this.app.recarregar();
  }

  _terminou(t) {
    const fazer = this.depois[t.id];
    delete this.depois[t.id];
    if (fazer && fazer(t) === true) return;
    if (t.automatico) return; // passo da edicao automatica: o aviso e um por gravacao, na tela Prontos
    if (t.situacao === "ok") {
      if (t.aviso) this.app.dialogo.mostrar({ titulo: t.nome, texto: t.aviso });
      else this.app.avisos.mostrar(`${t.nome}${t.projeto ? `: ${t.projeto}` : ""} terminou.`, "ok", acoesDepois(this.app, t), 12);
    } else if (t.situacao === "erro") {
      this.app.avisos.mostrar(`${t.nome} parou com erro: ${t.erro}`, "erro", [...(/login do Claude/.test(t.erro || "") ? [{ texto: "Entrar na conta do Claude", fazer: () => entrarNoClaude(this.app) }] : []), { texto: "Ver detalhes", fazer: () => this.app.mostrarTela("tarefas") }], 0);
    }
  }
}

/** Login do Claude vencido: abre a janela do proprio Claude Code, que leva ao navegador (sem digitar comando). */
async function entrarNoClaude(app) {
  if (await api("config_login_claude")) app.avisar("Abri a janela do Claude. Entre na sua conta no navegador e autorize. Depois, confira em Configurações > Claude > Ver se o Claude está logado.", "info");
}

/** O que oferecer quando uma tarefa termina. */
function acoesDepois(app, t) {
  const p = t.projeto;
  const m = t.modulo;
  const lista = [];
  if (t.id === "lote") lista.push({ texto: "Ver o lote", fazer: async () => { const e = await api("lote_estado"); if (e && e.lote) app.janelas.acompanharLote(e.lote); } });
  if (m === "shorts.gerar_shorts" && p) {
    lista.push({ texto: "Revisar os Shorts", fazer: () => app.janelas.revisarShorts(p) });
    lista.push({ texto: "Abrir a pasta", fazer: () => api("pasta", { p, sub: "prontos" }) });
  } else if (m === "videos_longos.editar_episodio" && p) {
    lista.push({ texto: "Publicar o episódio", fazer: () => app.telas.longos.fazer("publicar_episodio", p) });
    lista.push({ texto: "Abrir a pasta", fazer: () => api("pasta", { p, sub: "episodio" }) });
  } else if (m === "videos_longos.compilacao" && p) {
    lista.push({ texto: "Revisar a retrospectiva", fazer: () => app.janelas.retrospectiva(p) });
  } else if (m === "videos_longos.gerar_compilacao" && p) {
    lista.push({ texto: "Publicar", fazer: () => app.telas.longos.fazer("publicar_episodio", p) });
  } else if ((m === "videos_longos.serie_melhores" || m === "videos_longos.retrospectiva") && p) {
    lista.push({ texto: "Revisar os momentos", fazer: () => app.janelas.revisarSerie(p) });
  } else if (m === "videos_longos.render_melhores" && p) { // publicar, ou escolher entre as duas duracoes
    lista.push({ texto: "Próximo passo", fazer: async () => { await app.telas.longos.carregar(); app.fazer({ tipo: "longo", projeto: p }); } });
    lista.push({ texto: "Abrir a pasta", fazer: () => api("pasta", { p, sub: "episodio" }) });
  } else if (m === "autoedit.analisar" && p) {
    lista.push({ texto: "Abrir no editor", fazer: () => app.abrirEditor(p) });
  } else if (t.nome === "Escolher os cortes" && p) {
    lista.push({ texto: "Gerar os Shorts", fazer: () => app.telas.shorts.fazer("gerar", p) });
  } else if (m === "nucleo.transcrever") {
    lista.push({ texto: "Ver em Shorts", fazer: () => app.mostrarTela("shorts") });
  }
  return lista;
}

window.api = api;
window.entrarNoClaude = entrarNoClaude;
window.Dialogo = Dialogo;
window.Avisos = Avisos;
window.Tarefas = Tarefas;

// ---------------------------------------------------------- nomes acessiveis (1.19.1)
// Botao so com icone ganha o mesmo nome do "title" como aria-label: o leitor de tela e a automacao do Claude (que
// acha os botoes pelo nome) passam a enxergar "Fechar", "Subir", "Descer"... em todas as telas, ate nas novas.
function nomearBotoes(raiz) {
  for (const b of raiz.querySelectorAll ? raiz.querySelectorAll("button[title]:not([aria-label])") : []) {
    if (!b.textContent.trim()) b.setAttribute("aria-label", b.title);
  }
}
new MutationObserver((mudancas) => {
  for (const m of mudancas) for (const n of m.addedNodes) {
    if (n.nodeType !== 1) continue;
    if (n.matches("button[title]:not([aria-label])") && !n.textContent.trim()) n.setAttribute("aria-label", n.title);
    nomearBotoes(n);
  }
}).observe(document.documentElement, { childList: true, subtree: true });
document.addEventListener("DOMContentLoaded", () => nomearBotoes(document));
