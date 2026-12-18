// Moldura ELECTRON do prototipo: liga o motor em Python (prototipos/motor/servidor.py), espera ele ficar pronto e
// abre a janela com a tela HTML que ele entrega. Ao fechar a janela, desliga o motor.
// O Electron traz o proprio navegador (Chromium) dentro dele: por isso e bem maior que o Tauri e o pywebview.
const { app, BrowserWindow, Menu } = require("electron");
const { spawn } = require("child_process");
const fs = require("fs");
const net = require("net");
const path = require("path");

const PORTA = 47615;
const RAIZ = process.env.FZ_RAIZ || path.resolve(__dirname, "..", "..");
let motor = null;

function python() {
  const opcoes = process.platform === "win32"
    ? [path.join(RAIZ, ".venv", "Scripts", "pythonw.exe"), path.join(RAIZ, ".venv", "Scripts", "python.exe")]
    : [path.join(RAIZ, ".venv", "bin", "python")];
  return opcoes.find((p) => fs.existsSync(p)) || (process.platform === "win32" ? "python" : "python3");
}

function motorNoAr() {
  return new Promise((ok) => {
    const s = net.connect(PORTA, "127.0.0.1");
    s.once("connect", () => { s.destroy(); ok(true); });
    s.once("error", () => ok(false));
  });
}

async function ligarMotor() {
  if (await motorNoAr()) return; // ja esta ligado (outra moldura aberta): usa o mesmo
  motor = spawn(python(), [path.join(RAIZ, "prototipos", "motor", "servidor.py"), "--porta", String(PORTA)], {
    cwd: RAIZ, windowsHide: true, stdio: "ignore",
  });
  const inicio = Date.now();
  while (!(await motorNoAr()) && Date.now() - inicio < 30000) await new Promise((r) => setTimeout(r, 100));
}

app.whenReady().then(async () => {
  Menu.setApplicationMenu(null);
  const janela = new BrowserWindow({
    width: 1440, height: 900, minWidth: 1100, minHeight: 700, backgroundColor: "#161616", show: false,
    title: "FamosoZora Studio — protótipo (Electron)",
    icon: path.join(__dirname, "..", "tauri", "src-tauri", "icons", "icon.png"),
  });
  janela.once("ready-to-show", () => janela.show());
  await ligarMotor();
  janela.loadURL(`http://127.0.0.1:${PORTA}/?moldura=electron`);
});

app.on("window-all-closed", () => app.quit());
app.on("quit", () => { if (motor) motor.kill(); });
