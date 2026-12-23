// PRONTO PARA PUBLICAR?: o quadro da revisao antes de publicar. Mostra o que esta errado, o que o dono tem que olhar e, fechado,
// o que ja esta certo. A conta e do Studio (publicacao/conferencia.py); daqui nada e publicado.
"use strict";

const GRUPOS_DA_CONFERENCIA = { tecnica: "Imagem e som", edicao: "Edição", politica: "Regras do YouTube" };

/** O quadro de um video da revisao. quem = {id, item}; mudouMotivo(texto) = o dono escreveu por que repetir. */
class ProntoParaPublicar {
  constructor(app, el, quem, mudouMotivo) {
    Object.assign(this, { app, el, quem, mudouMotivo, aberto: false });
    el.innerHTML = '<div class="conf-topo"><strong>Pronto para publicar?</strong><span class="sub"><span class="girando"></span> Conferindo...</span></div>';
    this.carregar();
  }

  async carregar() {
    const d = await api("conferir_ver", this.quem, { calado: true });
    if (!this.el.isConnected) return;
    if (!d || d.ok === false) { this.el.innerHTML = ""; return; }
    if (this.d && this.d.motivo && !d.motivo) d.motivo = this.d.motivo;  // o que o dono escreveu enquanto conferia
    this.d = d;
    this.desenhar();
    if (d.conferindo) this.app.tarefas.seguir(d.conferindo, () => { if (this.el.isConnected) this.carregar(); });
  }

  desenhar() {
    const { d } = this, ruins = d.itens.filter((i) => i.ok === false), olhar = d.itens.filter((i) => i.ok == null && !(d.conferindo && i.espera)), certos = d.itens.filter((i) => i.ok === true);
    const param = ruins.filter((i) => i.para).length;
    const estado = d.conferindo ? '<span class="girando"></span> Medindo o vídeo e olhando o começo...'
      : !d.medido ? "Falta conferir a imagem e o som."
      : param ? `${param} coisa${param > 1 ? "s" : ""} para arrumar antes` : ruins.length ? `${ruins.length} aviso${ruins.length > 1 ? "s" : ""}` : "Nada errado no que dá para medir.";
    const linha = (i) => `<li class="${i.ok ? "certo" : i.ok == null ? "olhar" : i.para ? "para" : "avisa"}">
      <span class="conf-marca" aria-hidden="true">${icone(i.ok ? "feito" : i.ok == null ? "olho" : "alerta")}</span>
      <div><span>${esc(i.texto)}</span>${i.detalhe ? `<small>${esc(i.detalhe)}</small>` : ""}</div><small class="conf-grupo">${GRUPOS_DA_CONFERENCIA[i.grupo]}</small></li>`;
    const bloco = (nome, itens) => itens.length ? `<h4>${nome}</h4><ul>${itens.map(linha).join("")}</ul>` : "";
    this.el.innerHTML = `<div class="conf-topo"><strong>Pronto para publicar?</strong><span class="sub ${param ? "aviso" : ""}">${estado}</span><span class="espaco"></span>
        ${d.conferindo ? "" : `<button class="botao" data-conf="medir">${d.medido ? "Conferir de novo" : "Conferir agora"}</button>`}</div>
      ${bloco("Arrume ou confirme", ruins)}
      ${d.pede_motivo ? `<label class="rotulo-campo" for="conf-motivo">Por que este vídeo é diferente do que já saiu?</label>
        <input class="campo" id="conf-motivo" data-motivo maxlength="200" value="${esc(d.motivo || "")}" placeholder="Ex.: conta a história da série inteira, com cartelas e contexto">
        ${d.motivo_de_antes && !d.motivo ? `<div class="linha" data-de-antes><span class="sub">Da outra vez você escreveu: “${esc(d.motivo_de_antes)}”</span><button class="botao" data-conf="motivo">Usar o mesmo</button></div>` : ""}` : ""}
      ${bloco("Só você pode conferir", olhar)}
      ${certos.length ? `<button class="botao conf-certos" data-conf="certos" aria-expanded="${this.aberto}">${this.aberto ? "Esconder" : "Ver"} ${certos.length === 1 ? "o que está certo" : `os ${certos.length} que estão certos`}</button>${this.aberto ? `<ul>${certos.map(linha).join("")}</ul>` : ""}` : ""}
      <p class="sub">O Studio confere o que dá para medir. Quem aprova ou monetiza é o YouTube.</p>`;
    const motivo = this.el.querySelector("[data-motivo]");
    if (motivo) { motivo.oninput = () => { d.motivo = motivo.value; this.mudouMotivo(motivo.value); }; }
    this.el.onclick = async (e) => {
      const b = e.target.closest("[data-conf]");
      if (!b) return;
      if (b.dataset.conf === "motivo") { d.motivo = d.motivo_de_antes; this.mudouMotivo(d.motivo); return this.desenhar(); }
      if (b.dataset.conf === "certos") { this.aberto = !this.aberto; return this.desenhar(); }
      const r = await api("conferir_medir", { id: this.quem.id, de_novo: d.medido });
      if (r) this.carregar();
    };
  }
}
