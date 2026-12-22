// NOVA RETROSPECTIVA DO ANO (1.21.0): a janela que mostra todas as lives que estao no PC, com a data e o jogo de cada uma
// para o dono conferir (os blocos e os selos "Jogo · mes" do video saem daqui), quanto a analise demora, e cria o
// projeto. O motor e interface_web/retrospectiva.py. Depois de analisada, a revisao e a mesma da serie (serie.js).
"use strict";

const MES_NOME = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const SITUACAO_LIVE = { pronta: "momentos já marcados", transcrita: "já transcrita", nova: "" };

Object.assign(Janelas.prototype, {
  async novaRetrospectiva() {
    const app = this.app, hoje = new Date();
    const ano = hoje.getFullYear() - (hoje.getMonth() < 3 ? 1 : 0); // de janeiro a marco: a do ano que acabou
    const el = this.abrir({ titulo: "Retrospectiva do ano", sub: "Os melhores momentos de todas as lives do ano num vídeo só, em blocos por jogo. Confira a data e o jogo de cada live: é o que aparece na tela.", tamanho: "g" });
    el.innerHTML = '<div class="nada"><span class="girando"></span> Procurando as lives neste PC…</div>';
    const r = await api("retro_lives", { ano });
    if (!document.contains(el)) return; // fechou enquanto procurava
    if (!r) return this._fecharJa();
    let lives = [], pastas = [], vez = 0, esperando = null;
    const receber = (x) => { // guarda o que o dono ja mexeu quando procura de novo em outra pasta
      const antes = new Map(lives.map((l) => [l.arquivo, l]));
      lives = x.lives.map((l) => antes.get(l.arquivo) || { ...l, marcada: true });
      pastas = x.pastas;
    };
    receber(r);
    el.innerHTML = `<div class="retro-nova">
      <div class="linha"><label class="rotulo-campo">De</label><input class="campo medio" type="date" data-de value="${ano}-01-01"><label class="rotulo-campo">até</label><input class="campo medio" type="date" data-ate value="${ano}-12-31">
        <span class="espaco"></span><span class="sub" data-achou></span><button class="botao" data-b="pasta">${icone("pasta")} Procurar em outra pasta…</button></div>
      <div data-avisos></div>
      <details class="retro-lote"><summary>Preencher o jogo de várias lives de uma vez</summary>
        <div class="linha"><input class="campo medio" data-lote-jogo list="jogos-do-ano" placeholder="Jogo"><span class="sub">em todas as lives de</span><input class="campo medio" type="date" data-lote-de value="${ano}-01-01"><span class="sub">até</span><input class="campo medio" type="date" data-lote-ate value="${ano}-12-31"><button class="botao" data-b="lote">Preencher</button><span class="sub" data-preenchidas></span></div></details>
      <label class="opcao"><input type="checkbox" data-todas><span>Usar todas as lives da lista</span></label>
      <div class="retro-tabela" data-tabela></div>
      <datalist id="jogos-do-ano">${r.jogos.map((j) => `<option value="${esc(j)}">`).join("")}</datalist>
      <div class="retro-opcoes"><div><label class="rotulo-campo">Duração (minutos)</label><input class="campo" data-minutos inputmode="numeric" placeholder="vazio = o Studio decide (30 a 60)"></div>
        <div><label class="rotulo-campo">Frase no fim do vídeo</label><input class="campo" data-frase maxlength="60" value="Obrigado por ${ano}!" placeholder="vazio = sem frase"></div>
        <div><label class="rotulo-campo">Nome do projeto</label><input class="campo" data-nome placeholder="Retrospectiva ${ano}"></div>
        <label class="opcao"><input type="checkbox" data-top checked><span>Fazer também o Top 10 do ano</span></label></div></div>
      <footer class="janela-pe"><span class="sub" data-resumo></span><span class="espaco"></span><button class="botao" data-b="cancelar">Cancelar</button><button class="botao principal" data-b="criar">${icone("estrela")} Criar e analisar</button></footer>`;
    const campo = (nome) => el.querySelector(`[data-${nome}]`);
    const noPeriodo = (l) => { const de = campo("de").value, ate = campo("ate").value; return !l.data || ((!de || l.data >= de) && (!ate || l.data <= ate)); };
    const visiveis = () => lives.filter(noPeriodo);
    const escolhidas = () => visiveis().filter((l) => l.marcada);

    const avisos = () => {
      const m = escolhidas(), incertas = m.filter((l) => !l.data_certa).length, semJogo = m.filter((l) => !l.jogo.trim()).length;
      const out = [];
      if (incertas) out.push(`<div class="aviso-amarelo"><span>${incertas} live(s) com a data em destaque: é a data do arquivo no Windows, que pode ser só o dia em que ele foi copiado. Arrume as erradas; as que ficarem assim aparecem sem o mês.</span><button class="botao pequeno" data-b="certas">Estão todas certas</button></div>`);
      if (semJogo) out.push(`<div class="aviso-amarelo">${semJogo} live(s) sem o jogo. Cada jogo vira um bloco do vídeo; as sem jogo ficam juntas num bloco “Outras lives”.</div>`);
      if (r.sem_video.length) out.push(`<div class="sub">${r.sem_video.length} live(s) sem o vídeo neste PC, não dá para usar: ${esc(r.sem_video.slice(0, 6).join(", "))}${r.sem_video.length > 6 ? "…" : ""}. Para entrar, baixe de novo do YouTube e use “Procurar em outra pasta”.</div>`);
      campo("avisos").innerHTML = out.join("");
    };
    const resumo = () => {
      const m = escolhidas(), horas = m.reduce((s, l) => s + l.duracao, 0) / 3600;
      const jogos = new Set(m.map((l) => l.jogo.trim().toLowerCase()).filter(Boolean)).size;
      const base = `${m.length} live(s) de ${jogos} jogo(s) · ${horas.toFixed(horas < 10 ? 1 : 0).replace(".", ",")} h de vídeo`;
      const todas = campo("todas"), v = visiveis();
      todas.checked = v.length > 0 && m.length === v.length;
      todas.indeterminate = m.length > 0 && m.length < v.length;
      el.querySelector('[data-b="criar"]').disabled = !m.length;
      campo("resumo").textContent = base;
      clearTimeout(esperando);
      if (!m.length) return;
      const minha = ++vez;
      esperando = setTimeout(async () => { // espera parar de clicar: a conta le o que cada live ja tem pronto
        const x = await api("retro_estimar", { ano, lives: m.map(({ arquivo, jogo, data, duracao }) => ({ arquivo, jogo, data, duracao })) }, { calado: true });
        if (x && minha === vez && document.contains(el)) campo("resumo").textContent = `${base}. ${x.estimativa.texto}`;
      }, 500);
    };
    const linha = (l, k) => `<div class="retro-linha ${l.marcada ? "" : "fora"}" data-k="${k}"><input type="checkbox" data-marca ${l.marcada ? "checked" : ""} aria-label="Usar ${esc(l.nome)}">
        <input class="campo ${l.data_certa ? "" : "incerta"}" type="date" data-data value="${esc(l.data)}" aria-label="Data de ${esc(l.nome)}" ${l.data_certa ? "" : 'title="Data do arquivo no Windows: confira"'}>
        <div class="retro-textos"><strong title="${esc(l.arquivo)}">${esc(l.nome)}</strong><small>${esc([l.duracao_txt, SITUACAO_LIVE[l.situacao]].filter(Boolean).join(" · "))}</small></div>
        <input class="campo" data-jogo list="jogos-do-ano" value="${esc(l.jogo)}" placeholder="Que jogo é?" aria-label="Jogo de ${esc(l.nome)}"></div>`;
    const desenhar = () => {
      lives.sort((a, b) => (a.data || "9999").localeCompare(b.data || "9999") || a.nome.localeCompare(b.nome));
      let html = "", mes = null;
      lives.forEach((l, k) => {
        if (!noPeriodo(l)) return;
        const deste = l.data ? l.data.slice(0, 7) : "";
        if (deste !== mes) {
          mes = deste;
          html += `<div class="retro-mes">${deste ? `${MES_NOME[Number(deste.slice(5)) - 1]} de ${deste.slice(0, 4)}` : "Sem data"}</div>`;
        }
        html += linha(l, k);
      });
      campo("tabela").innerHTML = html || `<div class="nada">Nenhuma live deste período neste PC. Se elas estão em outra pasta ou num HD externo, use “Procurar em outra pasta”. Se já foram apagadas, dá para baixar as playlists do YouTube de novo.</div>`;
      avisos();
      resumo();
    };

    el.onchange = (e) => {
      const alvo = e.target, dono = alvo.closest("[data-k]"), l = dono && lives[Number(dono.dataset.k)];
      if (alvo.dataset.de !== undefined || alvo.dataset.ate !== undefined) return desenhar();
      if (alvo.dataset.todas !== undefined) { visiveis().forEach((x) => { x.marcada = alvo.checked; }); return desenhar(); }
      if (!l) return;
      if (alvo.dataset.marca !== undefined) { l.marcada = alvo.checked; dono.classList.toggle("fora", !l.marcada); }
      if (alvo.dataset.data !== undefined) { l.data = alvo.value; l.data_certa = !!alvo.value; alvo.classList.toggle("incerta", !l.data_certa); }
      if (alvo.dataset.jogo !== undefined) l.jogo = alvo.value;
      avisos(); // sem desenhar a lista de novo: a linha nao foge de baixo do mouse
      resumo();
    };
    el.onclick = async (e) => {
      const b = e.target.closest("[data-b]");
      if (!b) return;
      const acao = b.dataset.b;
      if (acao === "cancelar") return this.fechar();
      if (acao === "certas") { escolhidas().forEach((l) => { l.data_certa = !!l.data; }); return desenhar(); }
      if (acao === "lote") {
        const jogo = campo("lote-jogo").value.trim(), de = campo("lote-de").value, ate = campo("lote-ate").value;
        if (!jogo) return app.avisar("Escreva o nome do jogo.", "aviso");
        const alvo = visiveis().filter((l) => l.data && (!de || l.data >= de) && (!ate || l.data <= ate));
        alvo.forEach((l) => { l.jogo = jogo; });
        campo("preenchidas").textContent = `${jogo} em ${alvo.length} live(s).`; // aqui, e nao no canto: o aviso do canto cobre o botao
        return desenhar();
      }
      if (acao === "pasta") {
        const x = await api("retro_pasta");
        if (!x || !x.pasta) return;
        b.disabled = true;
        const novo = await api("retro_lives", { ano, pastas: [...new Set([...pastas, x.pasta])] });
        b.disabled = false;
        if (!novo) return;
        const antes = lives.length;
        receber(novo);
        campo("achou").textContent = lives.length > antes ? `Achei mais ${lives.length - antes} live(s).` : "Não achei nenhuma live nova nessa pasta.";
        return desenhar();
      }
      const m = escolhidas(), incertas = m.filter((l) => !l.data_certa), semJogo = m.filter((l) => !l.jogo.trim());
      if (incertas.length || semJogo.length) {
        const lista = [...semJogo.map((l) => `Sem o jogo: ${l.nome}`), ...incertas.map((l) => `Data para conferir: ${l.nome}`)];
        if (!(await app.dialogo.confirmar({ titulo: "Continuar assim?", texto: "Dá para continuar: as sem jogo vão para o bloco “Outras lives”, e as de data incerta aparecem sem o mês.", lista: lista.slice(0, 10), nao: "Voltar e arrumar", sim: "Continuar assim" }))) return;
      }
      b.disabled = true;
      const x = await api("retro_nova", { ano, lives: m.map(({ arquivo, jogo, data, data_certa }) => ({ arquivo, jogo, data, data_certa })), nome: campo("nome").value,
        duracao_min: campo("minutos").value, agradecimento: campo("frase").value, top10: campo("top").checked });
      b.disabled = false;
      if (x) { this._fecharJa(); app.avisar("Analisando as lives do ano. Pode demorar horas: acompanhe em Rodando agora. Se parar no meio, é só analisar de novo que ele continua.", "info"); }
    };
    desenhar();
  },
});
