#!/usr/bin/env bash
# ==============================================================================
# Anita - Setup de Ambiente Lip-Sync (SadTalker / MuseTalk)
# Target: Ubuntu Linux / RTX 5060 (8 GB VRAM) / CUDA 12.4+ / Conda 'avatar'
# ==============================================================================

set -euo pipefail

echo "=========================================================="
echo "    Anita - Configuração de SadTalker no ambiente 'avatar'"
echo "=========================================================="

INSTALL_DIR="$HOME/ai_tools"
SADTALKER_DIR="$INSTALL_DIR/SadTalker"
CONDA_ENV_NAME="avatar"

mkdir -p "$INSTALL_DIR"

# 1. Criação do ambiente conda se ainda não existir
if conda info --envs | grep -q "^$CONDA_ENV_NAME\s"; then
    echo "[✓] Ambiente conda '$CONDA_ENV_NAME' já existe."
else
    echo "[+] A criar ambiente conda '$CONDA_ENV_NAME' com Python 3.10..."
    conda create -y -n "$CONDA_ENV_NAME" python=3.10
fi

# 2. Clonagem do repositório SadTalker
if [ -d "$SADTALKER_DIR" ]; then
    echo "[✓] Repositório SadTalker já existe em $SADTALKER_DIR."
else
    echo "[+] A clonar repositório SadTalker..."
    git clone https://github.com/OpenTalker/SadTalker.git "$SADTALKER_DIR"
fi

cd "$SADTALKER_DIR"

# 3. Instalação de dependências PyTorch com suporte CUDA
echo "[+] A instalar PyTorch e dependências no ambiente '$CONDA_ENV_NAME'..."
conda run -n "$CONDA_ENV_NAME" pip install --upgrade pip
conda run -n "$CONDA_ENV_NAME" pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124
conda run -n "$CONDA_ENV_NAME" pip install -r requirements.txt

# 4. Descarregamento dos checkpoints pré-treinados
echo "[+] A preparar checkpoints..."
mkdir -p "$SADTALKER_DIR/checkpoints"
if [ -f "$SADTALKER_DIR/scripts/download_models.sh" ]; then
    bash "$SADTALKER_DIR/scripts/download_models.sh" || echo "[!] Descarrega manual dos pesos pode ser necessária se a rede falhar."
fi

echo "=========================================================="
echo "[✓] Configuração concluída!"
echo "SadTalker disponível em: $SADTALKER_DIR"
echo "Para testar manualmente:"
echo "conda run -n $CONDA_ENV_NAME python $SADTALKER_DIR/inference.py --help"
echo "=========================================================="
