// Moldura TAURI do prototipo: liga o motor em Python (prototipos/motor/servidor.py), espera ele ficar pronto e
// abre a janela com a tela HTML que ele entrega. Ao fechar a janela, desliga o motor.
// A pasta do GitHub e achada subindo a partir do programa (ou pela variavel FZ_RAIZ).
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::net::TcpStream;
use std::path::{Path, PathBuf};
use std::process::{Child, Command};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use tauri::{RunEvent, WebviewUrl, WebviewWindowBuilder};

const PORTA: u16 = 47615;

/// A pasta do GitHub (a que tem prototipos/motor/servidor.py).
fn achar_raiz() -> Option<PathBuf> {
    if let Ok(r) = std::env::var("FZ_RAIZ") {
        return Some(PathBuf::from(r));
    }
    let comecos = [
        std::env::current_exe().ok().and_then(|p| p.parent().map(Path::to_path_buf)),
        std::env::current_dir().ok(),
    ];
    for comeco in comecos.into_iter().flatten() {
        let mut pasta = comeco;
        loop {
            if pasta.join("prototipos").join("motor").join("servidor.py").exists() {
                return Some(pasta);
            }
            if !pasta.pop() {
                break;
            }
        }
    }
    None
}

/// O Python do modo desenvolvedor (.venv); se nao tiver, o do sistema.
fn python(raiz: &Path) -> PathBuf {
    let opcoes = if cfg!(windows) {
        vec![raiz.join(".venv/Scripts/pythonw.exe"), raiz.join(".venv/Scripts/python.exe")]
    } else {
        vec![raiz.join(".venv/bin/python")]
    };
    opcoes
        .into_iter()
        .find(|p| p.exists())
        .unwrap_or_else(|| PathBuf::from(if cfg!(windows) { "python" } else { "python3" }))
}

fn motor_no_ar() -> bool {
    TcpStream::connect_timeout(&([127, 0, 0, 1], PORTA).into(), Duration::from_millis(200)).is_ok()
}

fn ligar_motor() -> Option<Child> {
    if motor_no_ar() {
        return None; // ja esta ligado (outra moldura aberta): usa o mesmo
    }
    let raiz = achar_raiz()?;
    let mut cmd = Command::new(python(&raiz));
    cmd.arg(raiz.join("prototipos/motor/servidor.py"))
        .args(["--porta", &PORTA.to_string()])
        .current_dir(&raiz);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // sem janela preta do terminal
    }
    let filho = cmd.spawn().ok()?;
    let inicio = Instant::now();
    while !motor_no_ar() && inicio.elapsed() < Duration::from_secs(30) {
        std::thread::sleep(Duration::from_millis(100));
    }
    Some(filho)
}

fn main() {
    let motor = Arc::new(Mutex::new(ligar_motor()));
    let motor_fim = motor.clone();
    tauri::Builder::default()
        .setup(|app| {
            let url = format!("http://127.0.0.1:{PORTA}/?moldura=tauri");
            WebviewWindowBuilder::new(app, "principal", WebviewUrl::External(url.parse().unwrap()))
                .title("FamosoZora Studio — protótipo (Tauri)")
                .inner_size(1440.0, 900.0)
                .min_inner_size(1100.0, 700.0)
                .center()
                .build()?;
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("não consegui abrir a janela do Tauri")
        .run(move |_, evento| {
            if let RunEvent::Exit = evento {
                if let Some(mut filho) = motor_fim.lock().unwrap().take() {
                    let _ = filho.kill();
                }
            }
        });
    drop(motor);
}
