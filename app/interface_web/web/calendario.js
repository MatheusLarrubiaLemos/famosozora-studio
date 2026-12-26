// O CALENDARIO dos campos de data e hora (1.31.3). Todo campo de texto com data-calendario ("26/12/2026 18:00") abre ele ao
// clicar: escolher o dia (os que ja passaram ficam apagados) e a hora. Escrever a mao no campo continua valendo.
// O campo recebe "input" e "change" como se a pessoa tivesse digitado, entao a tela dona dele nao precisa saber do calendario.
"use strict";

const Calendario = {
  el: null,
  campo: null,
  mes: null, // o dia 1 do mes que aparece

  /** {dia: Date, hora: "18:00"} do texto do campo; sem ano = o ano de agora. dia null = nao da para ler. */
  ler(texto) {
    const m = /^\s*(\d{1,2})\/(\d{1,2})(?:\/(\d{2,4}))?(?:\D+(\d{1,2})[:h](\d{2})?)?/.exec(texto);
    const hora = m && m[4] ? `${m[4].padStart(2, "0")}:${m[5] || "00"}` : "12:00";
    if (!m) return { dia: null, hora };
    const ano = m[3] ? Number(m[3]) + (m[3].length === 2 ? 2000 : 0) : new Date().getFullYear();
    const dia = new Date(ano, Number(m[2]) - 1, Number(m[1]));
    return { dia: dia.getMonth() === Number(m[2]) - 1 ? dia : null, hora };
  },

  /** Hoje em Brasilia (o PC pode estar em outro fuso). */
  hoje() {
    const [a, m, d] = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(new Date()).split("-").map(Number);
    return new Date(a, m - 1, d);
  },

  abrir(campo) {
    if (this.campo === campo) return;
    this.fechar();
    this.campo = campo;
    const { dia, hora } = this.ler(campo.value);
    const base = dia || this.hoje();
    this.mes = new Date(base.getFullYear(), base.getMonth(), 1);
    this.el = document.createElement("div");
    this.el.className = "calendario";
    this.el.setAttribute("role", "dialog");
    this.el.setAttribute("aria-label", "Escolher a data");
    this.el.innerHTML = `<div class="cal-topo"><button type="button" data-mes="-1" aria-label="Mês anterior">‹</button><strong data-nome></strong>
      <button type="button" data-mes="1" aria-label="Próximo mês">›</button></div><div class="cal-dias" data-dias></div>
      <label class="cal-hora">Hora <input type="time" class="campo" value="${esc(hora)}" aria-label="Hora"></label>`;
    document.body.appendChild(this.el);
    this.desenhar();
    this.el.onclick = (e) => {
      const m = e.target.closest("[data-mes]"), d = e.target.closest("[data-dia]");
      if (m) { this.mes = new Date(this.mes.getFullYear(), this.mes.getMonth() + Number(m.dataset.mes), 1); this.desenhar(); }
      if (d) { this.gravar(new Date(this.mes.getFullYear(), this.mes.getMonth(), Number(d.dataset.dia))); this.fechar(); }
    };
    this.el.querySelector("input").onchange = () => this.gravar(this.ler(campo.value).dia || this.hoje());
    this.posicionar();
  },

  /** Embaixo do campo (ou em cima, se nao couber). O campo saiu da tela: fecha. */
  posicionar() {
    const c = this.campo.getBoundingClientRect(), a = this.el.getBoundingClientRect();
    if (!this.campo.isConnected || c.bottom < 0 || c.top > innerHeight) return this.fechar();
    const embaixo = c.bottom + 6 + a.height <= innerHeight - 8;
    this.el.style.left = `${Math.max(8, Math.min(c.left, innerWidth - a.width - 8))}px`;
    this.el.style.top = `${embaixo ? c.bottom + 6 : Math.max(8, c.top - a.height - 6)}px`;
  },

  desenhar() {
    const [ano, mes] = [this.mes.getFullYear(), this.mes.getMonth()];
    const { dia } = this.ler(this.campo.value), hoje = this.hoje();
    const nome = this.mes.toLocaleDateString("pt-BR", { month: "long", year: "numeric" });
    this.el.querySelector("[data-nome]").textContent = nome[0].toUpperCase() + nome.slice(1);
    this.el.querySelector('[data-mes="-1"]').disabled = this.mes <= hoje;
    let html = ["D", "S", "T", "Q", "Q", "S", "S"].map((x) => `<small>${x}</small>`).join("") + "<span></span>".repeat(this.mes.getDay());
    for (let k = 1; k <= new Date(ano, mes + 1, 0).getDate(); k++) {
      const este = new Date(ano, mes, k);
      const classes = [dia && +este === +dia ? "escolhido" : "", +este === +hoje ? "hoje" : ""].join(" ");
      html += `<button type="button" data-dia="${k}" class="${classes}" ${este < hoje ? "disabled" : ""}>${k}</button>`;
    }
    this.el.querySelector("[data-dias]").innerHTML = html;
  },

  gravar(dia) {
    const dois = (n) => String(n).padStart(2, "0");
    this.campo.value = `${dois(dia.getDate())}/${dois(dia.getMonth() + 1)}/${dia.getFullYear()} ${this.el.querySelector("input").value || "12:00"}`;
    for (const tipo of ["input", "change"]) this.campo.dispatchEvent(new Event(tipo, { bubbles: true }));
  },

  fechar() {
    if (this.el) this.el.remove();
    this.el = this.campo = null;
  },
};

document.addEventListener("click", (e) => { const c = e.target.closest("input[data-calendario]"); if (c) Calendario.abrir(c); });
document.addEventListener("pointerdown", (e) => { if (Calendario.el && !Calendario.el.contains(e.target) && e.target !== Calendario.campo) Calendario.fechar(); }, true);
document.addEventListener("scroll", (e) => { if (Calendario.el && !Calendario.el.contains(e.target)) Calendario.posicionar(); }, true);
document.addEventListener("input", (e) => { if (e.isTrusted && e.target === Calendario.campo) Calendario.fechar(); }, true); // digitou a mao
window.addEventListener("resize", () => Calendario.fechar());
window.addEventListener("keydown", (e) => { // (na frente do Esc e do Enter da janela que esta embaixo)
  if (!Calendario.el || !["Escape", "Enter", "Tab"].includes(e.key)) return;
  const dentro = Calendario.el.contains(document.activeElement);
  if (e.key === "Escape" || (e.key === "Enter" && dentro && document.activeElement.tagName === "INPUT")) {
    e.preventDefault(); e.stopImmediatePropagation();
    if (e.key === "Enter") Calendario.el.querySelector("input").blur(); // guarda a hora escrita
    Calendario.fechar();
  } else if (e.key === "Enter") { if (dentro) e.stopImmediatePropagation(); else Calendario.fechar(); }
  else if (!dentro) { // Tab entra no calendario
    e.preventDefault(); e.stopImmediatePropagation();
    (Calendario.el.querySelector(".escolhido:not(:disabled)") || Calendario.el.querySelector("button:not(:disabled)")).focus();
  }
}, true);
