# Deja una máquina de Colab lista para ejecutar Retina (con «taller», también para compilarlo). Se puede repetir.
cd /content && mkdir -p t retina
paquetes="libvulkan1"; [ "$1" = taller ] && paquetes="$paquetes clang lld"
dpkg -s $paquetes >/dev/null 2>&1 || { apt-get -qq update && apt-get -qq install -y $paquetes; } >/dev/null 2>&1
[ -d t/oidn ] || { curl -sfL https://github.com/RenderKit/oidn/releases/download/v2.5.1/oidn-2.5.1.x86_64.linux.tar.gz | tar xz -C t && mv t/oidn-2.5.1* t/oidn; }
# La versión de Blood que pide package.lock: es pre-alfa y cambia de una a otra
[ "$1" != taller ] || ~/.blood/bin/blood --version 2>/dev/null | grep -q '0\.0\.23 ' || { curl -fsSL -o t/install.sh https://github.com/anomalyco/blood/raw/HEAD/tools/install/install.sh && sh t/install.sh --version 0.0.23 >/dev/null; }
# Colab trae el controlador de NVIDIA pero no le dice a Vulkan dónde está
echo '{"file_format_version":"1.0.1","ICD":{"library_path":"/usr/lib64-nvidia/libEGL_nvidia.so.0","api_version":"1.4.312"}}' > t/icd.json
cat > t/entorno.sh <<'F'
export VK_ICD_FILENAMES=/content/t/icd.json LD_LIBRARY_PATH=/usr/lib64-nvidia:/content/t/oidn/lib PATH=$HOME/.blood/bin:$PATH BLOOD_CC=/usr/bin/clang
cd /content/retina
F
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader 2>/dev/null; echo listo
