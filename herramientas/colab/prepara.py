# Deja una máquina de Colab lista para compilar y ejecutar Retina. Se puede repetir: lo que ya está no se vuelve a bajar.
#   colab exec -s <sesion> -f prepara.py
import os, subprocess, time

def sh(o, t=600):
    t0 = time.time(); r = subprocess.run(["bash", "-c", "set -o pipefail; " + o], capture_output=True, text=True, timeout=t)
    s = (r.stdout + r.stderr).strip()
    print(f"[{time.time() - t0:.0f} s, {r.returncode}] {o[:70]}", s[-600:] if r.returncode or len(s) < 300 else "", flush=True)
    return r.returncode

os.makedirs("/content/t", exist_ok=True); os.chdir("/content/t")
if not os.path.exists("/usr/bin/clang"): sh("apt-get -qq update >/dev/null 2>&1; apt-get -qq install -y clang lld >/dev/null 2>&1; clang --version | head -1")
if not os.path.exists("oidn"):
    sh("curl -sfL https://github.com/RenderKit/oidn/releases/download/v2.5.1/oidn-2.5.1.x86_64.linux.tar.gz | tar xz && mv oidn-2.5.1* oidn && ls oidn/lib | grep -E 'cuda|so.2$' | tr '\\n' ' '")
if not os.path.exists(os.path.expanduser("~/.blood")) and subprocess.run("command -v blood", shell=True).returncode:
    sh("curl -fsSLO https://github.com/anomalyco/blood/raw/HEAD/tools/install/install.sh && sh install.sh --version 0.0.23")
sh("ls -d ~/.blood ~/.local/bin/blood /usr/local/bin/blood 2>/dev/null; export PATH=$HOME/.blood/bin:$HOME/.local/bin:$PATH; blood -V")
