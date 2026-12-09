# Anita 🎙️🎬

> **Autonomous Neural Instruction & Tele-Avatar**  
> Gerador autónomo de vídeo-aulas, apresentações Slidev e conteúdos multimédia em Português de Portugal com síntese neural de voz, avatar circular Picture-in-Picture (PiP), aceleração por hardware NVIDIA NVENC e sincronização de legendas.

---

## 🚀 Principais Capacidades

- **Pipeline Slidev Direto**: Converte ficheiros `slides.md` com notas de orador (`<!-- GUIÃO ... -->`) em vídeo Full HD (1920x1080) num único comando.
- **Voz Neural PT-PT de Alta Fidelidade**: Vozes naturais `pt-PT-DuarteNeural` (masculina) e `pt-PT-RaquelNeural` (feminina) via Edge-TTS (sem necessidade de chaves de API nem custos de nuvem), com suporte a F5-TTS para clonagem de voz local.
- **Avatar Inteligente (PiP)**:
  - **Fast-Static**: Avatar circular com aro branco elegante de 4px antialiased gerado por Pillow sobreposto via FFmpeg.
  - **Lip-Sync**: Suporte a SadTalker e MuseTalk em ambiente Conda dedicado com GPU.
  - **Diretivas por Slide**: Ocultação automática em tabelas densas (`[sem-avatar]`), posicionamento dinâmico (`[avatar-esq]` ou `[pos:left]` vs canto direito), seleção de voz por slide (`[voz:raquel]`, `[voz:duarte]`) e slides animados (`[clip:animacoes/valor_p.mp4]`).
- **Aceleração por Hardware GPU**: Codificação em tempo real via NVIDIA NVENC (`h264_nvenc`) com fallback transparente para CPU (`libx264`).
- **Multi-Formato e Rácio de Aspeto**:
  - `16:9` (1920x1080) para YouTube, Moodle, streaming de secretária.
  - `9:16` (1080x1920) com fundo desfocado estilizado para Instagram Reels, YouTube Shorts e TikTok.
  - `1:1` (1080x1080) para LinkedIn e publicações em redes sociais.
- **Integração com Pastas de Cursos**: Utilitário `anita courses` que localiza e compila automaticamente as aulas Slidev organizadas em `<pasta de cursos>/<UC>/<ano>/slidev/` (pasta definida por `ANITA_COURSES_DIR`).
- **Legendas Automáticas**: Sincronização temporal nativa e transcrição com Whisper local (`whisper`).

---

## 📦 Instalação

O projeto utiliza `uv` para uma gestão ultra-rápida de dependências:

```bash
# Instalação com uv
git clone https://github.com/pesobreiro/anita-video.git
cd anita-video
uv venv
uv pip install -e ".[dev]"
```

Em alternativa, pode ser invocado de forma descartável sem instalação:

```bash
uv run --with edge-tts build_lecture.py --md slides.md --photo professor.png
```

---

## 🛠️ Modos de Utilização

### 1. `build_lecture.py` / `anita lecture` (Apresentações Slidev)

Compilação direta de uma aula Slidev para vídeo MP4:

```bash
# Execução simples (Fast-Static)
uv run --with edge-tts build_lecture.py \
    --md examples/demo_aula/slides.md \
    --photo examples/demo_aula/professor.png \
    --slides-dir examples/demo_aula/slides_png \
    --output aula_final.mp4

# Versão vertical para Shorts / TikTok (9:16)
uv run --with edge-tts build_lecture.py \
    --md slides.md \
    --photo professor.png \
    --aspect 9:16 \
    --output short.mp4

# Compilar apenas os primeiros 2 slides (modo teste rápido)
uv run --with edge-tts build_lecture.py \
    --md slides.md \
    --photo professor.png \
    --max-slides 2
```

### 2. `anita text` (Narração de Texto Livre)

Converte texto ou guião em áudio MP3 narrado em português com alta qualidade:

```bash
# Narração de texto direto
anita text --text "Bem-vindos ao arranque do novo semestre letivo." --output boas_vindas.mp3

# A partir de um ficheiro com legendas geradas
anita text --file guiao.md --voice pt-PT-RaquelNeural --subtitles
```

### 3. `anita dub-video` (Re-narração e Dobragem de Vídeos)

Substitui ou mistura o áudio de um vídeo existente com nova voz em PT-PT e sobreposição de avatar:

```bash
# Dobragem completa substituindo a faixa de áudio
anita dub-video --video gravacao_zoom.mp4 --script-file guiao_pt.txt --photo professor.png --output gravacao_dobrada.mp4

# Modo ducking (áudio original a 15% de fundo)
anita dub-video --video demo.mp4 --script "Vejamos a demonstração da plataforma." --mode duck
```

### 4. `anita courses` (Radar de Cursos do Docente)

Inspeciona e compila aulas disponíveis na pasta de cursos (`ANITA_COURSES_DIR`, por omissão `~/cursos`):

```bash
# Listar todas as aulas Slidev disponíveis com contagem de slides e guião
anita courses list

# Compilar diretamente uma semana de uma UC
anita courses compile --uc MINHA_UC --semana 1 --photo examples/demo_aula/professor.png --max-slides 3
```

### 5. `anita subtitles` (Legendas com Whisper Local)

Transcreve e gera legendas `.srt` ou `.vtt` usando o modelo Whisper local:

```bash
anita subtitles aula_final.mp4 --format srt --model base --lang pt
```

---

## 🏷️ Sintaxe de Slides e Diretivas de Controlo

Nos ficheiros Slidev (`.md`), cada slide pode conter um comentário de guião no final. O parser do Anita remove automaticamente prefixos de minutagem e suporta diretivas:

```markdown
---
layout: default
---

# Validação com TimeSeriesSplit

Conteúdo do slide em markdown ou HTML...

<!-- GUIÃO (0–2 min): [avatar-esq] [voz:raquel] Bem-vindos a esta sessão de demonstração. -->
```

| Diretiva | Descrição |
|---|---|
| `[sem-avatar]` | Oculta o avatar circular neste slide (ideal para tabelas ou gráficos cheios). |
| `[avatar-esq]` ou `[pos:left]` | Reposiciona o avatar no canto inferior esquerdo (`44:H-h-44`). |
| `[avatar-dir]` ou `[pos:right]` | Posiciona no canto inferior direito (`W-w-44:H-h-44`, padrão). |
| `[voz:raquel]` | Alterna a narração deste slide para `pt-PT-RaquelNeural`. |
| `[voz:duarte]` | Utiliza a voz `pt-PT-DuarteNeural`. |
| `[clip:caminho/video.mp4]` | Substitui a imagem do slide por um clip animado (Manim, HyperFrames…), com caminho relativo ao `.md`. O segmento dura o máximo entre a fala e o clip: se a fala for mais longa, a última imagem fica congelada; se o clip for mais longo, a narração é completada com silêncio. O áudio do clip é ignorado. Se o ficheiro não existir, usa a imagem do slide (com aviso). |

### Slides animados com `[clip:...]` (Manim)

```markdown
# O valor-p

<!-- GUIÃO: [clip:animacoes/valor_p.mp4] [sem-avatar] O valor-p é a área nas duas caudas... -->
```

- Exemplo pronto: [`examples/manim/valor_p.py`](examples/manim/valor_p.py) (teste bilateral, α = 0,05, z = 2,3, valor-p ≈ 0,021), sem LaTeX.
- Render compatível com os segmentos do Anita: `manim -r 1920,1080 --fps 25 valor_p.py ValorP -o valor_p.mp4` (o compositor normaliza de qualquer forma para 25 fps).
- Recomendação: usar `[sem-avatar]` nos slides com clip, ou deixar livre o canto inferior (≈ 320×320 px) onde fica o avatar.

---

## 🤖 Configuração de Lip-Sync (SadTalker / MuseTalk)

Para ativar `--lipsync` com animação facial realista com o **SadTalker** na GPU NVIDIA GeForce RTX 5060 (8 GB VRAM), o sistema utiliza um ambiente Python com PyTorch e SadTalker (definido por `ANITA_LIPSYNC_PYTHON`) e os checkpoints em `$SADTALKER_ROOT/checkpoints` (ver a secção de variáveis de ambiente):

```bash
uv run python3 build_lecture.py \
    --md /caminho/para/slides.md \
    --photo examples/demo_aula/professora.png \
    --voice pt-PT-RaquelNeural \
    --lipsync \
    --output aula_final.mp4
```

> **Limites de VRAM e velocidade na RTX 5060 (8 GB):**
> - Preferir `--size 256` (inclusive com `--preprocess extfull`) para PiP circular (260–280 px): o rosto ocupa ~140×150 px no slide final e corre **~4× mais rápido** (~3,8 GB VRAM) do que `size=512`.
> - Se usar `--size 512`, limitar `--batch-size` a **1–2** (`scripts/sadtalker_batch.py` impõe este limite automaticamente em GPUs ≤ 8,5 GiB) e **nunca ativar `autocast(float16/bfloat16)`** no `SadTalker`, pois provoca um erro de alocação de *workspace* cuDNN de `18,76 GiB` no `F.conv3d` em Blackwell (`sm_120`). Detalhes completos em [`BENCHMARKS.md`](BENCHMARKS.md#5-salvaguardas-de-vram-e-limitações-conhecidas-na-rtx-5060-8-gb-gddr7-blackwell-sm_120).

---

## ⚡ Desempenho e Benchmarks de Hardware (RTX 5060 + Host)

Medições de desempenho reais cronometradas no hardware de desenvolvimento (**NVIDIA GeForce RTX 5060 8 GB GDDR7 VRAM, Blackwell sm_120** + CPU Host Multi-core). Para análise técnica adicional, consulta [`BENCHMARKS.md`](BENCHMARKS.md).

### 1. Projeções para 1 min, 10 min e 60 min de Conteúdo

| Subsistema / Operação | Modo / Motor de Execução | 1 min de Conteúdo | 10 min de Conteúdo | 60 min de Conteúdo (1 Aula) | Rácio vs Tempo Real |
|---|---|---|---|---|---|
| **Síntese Vocal (TTS)** | Edge-TTS PT-PT (`pt-PT-RaquelNeural` / `Duarte`) | ~60 s (1.0 min) | ~600 s (10 min) | ~3600 s (60 min) | ~1.0x (streaming WebSocket) |
| **Transcrição (Áudio $\to$ Texto)** | Whisper `base` na **GPU RTX 5060 (CUDA)** | **7.5 s** | **1 min 15 s** | **7.5 min** | **8.0x tempo real** |
| **Transcrição (Áudio $\to$ Texto)** | Whisper `small` na **GPU RTX 5060 (CUDA)** | **11.1 s** | **1 min 51 s** | **11.1 min** | **5.4x tempo real** |
| **Transcrição (Áudio $\to$ Texto)** | Whisper `base` no CPU (Host) | **15.8 s** | **2 min 38 s** | **15.8 min** | **3.8x tempo real** |
| **Transcrição (Áudio $\to$ Texto)** | Whisper `small` no CPU (Host) | **30.0 s** | **5.0 min** | **30.0 min** | **2.0x tempo real** |
| **Vídeo Full HD PiP** | Fast-Static via **NVIDIA NVENC (`h264_nvenc`)** | **0.86 s** | **8.6 s** | **51.4 s (< 1 min)** | **~70.0x tempo real** |
| **Vídeo Full HD PiP** | Lip-Sync Neural **SadTalker na RTX 5060 (Batch VRAM)** | **2.5 min** | **25.0 min** | **2.5 horas** | **~2.5x tempo real** |
| **Vídeo Full HD PiP** | Lip-Sync Neural **SadTalker na RTX 5060 (Slide-a-Slide)** | **3.48 min** | **34.8 min** | **3.48 horas** | **~3.48x tempo real** |
| **Pipeline Completo Slidev** | Modo Rápido (`--fast-static` + TTS + NVENC) | **~1.0 min** | **~10.1 min** | **~60.9 min** | **~1.0x tempo de aula** |
| **Pipeline Completo Slidev** | Modo Lip-Sync Real (`--lipsync` SadTalker + NVENC) | **~3.5 min** | **~35 min** | **~3.5 horas** | **~3.5x tempo de aula** |

### 2. Medições Empíricas Reais (aula de 28 slides, 4m45s)

- **Síntese Vocal PT-PT (`pt-PT-RaquelNeural`)**: Amostra de 102 palavras (33.65 s de áudio) gerada em **33.14 s** (~1.02x tempo real).
- **Transcrição Automática com Whisper** (sobre 27.12 s de fala em PT-PT):
  - **GPU CUDA (`base` / `small`)**: **3.40 s** (`8.0x` tempo real) / **5.06 s** (`5.4x` tempo real).
  - **CPU Host (`base` / `small`)**: **7.12 s** (`3.8x` tempo real) / **13.47 s** (`2.0x` tempo real).
- **Composição de Vídeo Full HD (1920x1080 @ 25 fps)**:
  - **Modo `--fast-static` (`h264_nvenc`)**: 28 slides (285.58 s de vídeo) renderizados e concatenados em **4.2 segundos** (~68x tempo real).
  - **Modo `--lipsync` (SadTalker 3D Neural na RTX 5060)**: 28 slides (7139 frames) renderizados em **16 min 32 s** (~35 s por slide, consumindo **3.8 GB VRAM** de 8 GB disponíveis). Com otimização batch em VRAM (`scripts/sadtalker_batch.py`), o débito do Face Renderer atinge ~10.1 frames/s (`2.5 min` de GPU por minuto de vídeo).

---

## ⚙️ Configuração por Variáveis de Ambiente

| Variável | Função | Omissão |
|---|---|---|
| `ANITA_COURSES_DIR` | Pasta raiz dos cursos usada por `anita courses` | `~/cursos` |
| `ANITA_WHISPER_BIN` | Executável do Whisper | `whisper` no `PATH` |
| `ANITA_LIPSYNC_PYTHON` | Python do ambiente com PyTorch + SadTalker | interpretador atual |
| `SADTALKER_ROOT` | Repositório e checkpoints do SadTalker | `~/ai_tools/SadTalker` |
| `ANITA_SYNCED_MARKERS` | Marcadores extra (separados por vírgula) de pastas sincronizadas na cloud, onde não se criam ficheiros temporários | — |

---

## 🖼️ Exemplo Incluído

`examples/demo_aula/` contém uma aula de demonstração genérica (validação temporal com `TimeSeriesSplit`): slides, guião, imagens dos slides e o vídeo final `aula_final.mp4`, narrado com a voz `pt-PT-RaquelNeural` e o avatar `professora.png`. A imagem `professora.png` é um retrato **gerado por IA** e `professor.png` é uma ilustração; nenhuma corresponde a uma pessoa real.

---

## 🧪 Testes

Executar a suite de testes unitários:

```bash
uv run pytest
```

---

## 📄 Licença

MIT License. Desenvolvido por Pedro Sobreiro.
