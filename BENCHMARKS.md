# Benchmarks e Métricas de Desempenho de Hardware — Anita

Este documento regista as medições de desempenho reais efetuadas no ambiente de execução do Anita com aceleração local por hardware (GPU e CPU), acompanhadas das projeções de tempo de processamento para durações típicas de conteúdos letivos (**1 minuto**, **10 minutos** e **60 minutos**).

---

## 1. Especificações do Hardware de Teste

| Componente | Especificação |
|---|---|
| **GPU** | NVIDIA GeForce RTX 5060 (8 GB GDDR7 VRAM, Blackwell sm_120) |
| **Aceleração de Vídeo** | NVIDIA NVENC (`h264_nvenc`, `hevc_nvenc`, `av1_nvenc`) |
| **CPU** | Host x86_64 Multi-core |
| **Ambientes de IA** | PyTorch 2.10.0+cu130 (ambiente Conda dedicado), Whisper OpenAI (ambiente Conda dedicado) |
| **Sistema Operativo** | Linux x86_64 |

---

## 2. Resumo Executivo das Projeções (1 min, 10 min, 60 min)

A tabela abaixo resume o tempo estimado de processamento de hardware para cada subsistema do Anita em função da duração do conteúdo final:

| Subsistema / Operação | Modo / Motor de Execução | Tempo para 1 min de Conteúdo | Tempo para 10 min de Conteúdo | Tempo para 60 min de Conteúdo (1 Aula) | Rácio de Velocidade (vs Tempo Real) |
|---|---|---|---|---|---|
| **Síntese de Áudio (TTS)** | Edge-TTS Neural PT-PT (`pt-PT-RaquelNeural` / `Duarte`) | ~60 s (1.0 min) | ~600 s (10 min) | ~3600 s (60 min) | ~1.0x (streaming assíncrono) |
| **Transcrição (Áudio $\to$ Texto)** | Whisper `base` na **GPU RTX 5060 (CUDA)** | **7.5 s** | **1 min 15 s** | **7.5 min** | **8.0x tempo real** |
| **Transcrição (Áudio $\to$ Texto)** | Whisper `small` na **GPU RTX 5060 (CUDA)** | **11.1 s** | **1 min 51 s** | **11.1 min** | **5.4x tempo real** |
| **Transcrição (Áudio $\to$ Texto)** | Whisper `base` no CPU (Host) | **15.8 s** | **2 min 38 s** | **15.8 min** | **3.8x tempo real** |
| **Transcrição (Áudio $\to$ Texto)** | Whisper `small` no CPU (Host) | **30.0 s** | **5.0 min** | **30.0 min** | **2.0x tempo real** |
| **Vídeo Full HD PiP** | Fast-Static via **NVIDIA NVENC (`h264_nvenc`)** | **0.86 s** | **8.6 s** | **51.4 s (< 1 min)** | **~70.0x tempo real** |
| **Vídeo Full HD PiP** | Lip-Sync Neural **SadTalker na RTX 5060 (Batch VRAM)** | **2.5 min** | **25.0 min** | **2.5 horas** | **0.40x (~2.5x tempo real)** |
| **Vídeo Full HD PiP** | Lip-Sync Neural **SadTalker na RTX 5060 (Slide-a-Slide)** | **3.48 min** | **34.8 min** | **3.48 horas** | **0.29x (~3.48x tempo real)** |
| **Pipeline Completo Slidev** | Modo Rápido (`--fast-static` + TTS + NVENC) | **~1.0 min** | **~10.1 min** | **~60.9 min** | **~1.0x tempo de aula** |
| **Pipeline Completo Slidev** | Modo Lip-Sync Real (`--lipsync` SadTalker + NVENC) | **~3.5 min** | **~35 min** | **~3.5 horas** | **~3.5x tempo de aula** |

---

## 3. Metodologia e Medições Reais

### 3.1. Síntese Vocal PT-PT (Edge-TTS)
- **Amostra de Teste**: Texto com 102 palavras em Português de Portugal com a voz neural `pt-PT-RaquelNeural`.
- **Duração do Áudio Gerado**: 33.65 segundos.
- **Tempo de Execução Real**: 33.14 segundos.
- **Taxa Efetiva**: 1.02x tempo real (streaming via WebSocket).

### 3.2. Transcrição Automática com Whisper
Medições realizadas sobre o áudio real da aula (slide 001 de uma aula real, 27.12 segundos de fala em PT-PT):

- **Whisper `base` na GPU (CUDA RTX 5060)**:
  - Tempo: 3.40 segundos.
  - Velocidade: **8.0x tempo real** (transcreve 1 hora de áudio em apenas 7 minutos e meio).
- **Whisper `small` na GPU (CUDA RTX 5060)**:
  - Tempo: 5.06 segundos.
  - Velocidade: **5.4x tempo real** (transcreve 1 hora de áudio em 11 minutos com maior precisão terminológica).
- **Whisper `base` no CPU**:
  - Tempo: 7.12 segundos.
  - Velocidade: **3.8x tempo real**.
- **Whisper `small` no CPU**:
  - Tempo: 13.47 segundos.
  - Velocidade: **2.0x tempo real**.

### 3.3. Composição e Renderização de Vídeo Full HD (1920x1080 @ 25 fps)

#### A. Modo Fast-Static com Hardware NVENC
- **Mecanismo**: Composição de frame de slide 1920x1080 com recorte circular antialiased do avatar e anel branco de 4px sobreposto na GPU via encoder `h264_nvenc`.
- **Medição na Aula Real (28 slides, 285.58s = 4.76 min)**:
  - Tempo de renderização de todos os 28 segmentos e concatenação com legendas: **~4.2 segundos**.
  - Taxa de processamento: **~68x a 70x tempo real**.

#### B. Modo Lip-Sync Neural com SadTalker na RTX 5060
- **Mecanismo**: Modelo neural 3DMM e sintetizador de vídeo facial com deformação de lábios, piscar de olhos e micro-movimentos de cabeça sincronizados com o sinal de áudio.
- **Medição numa Aula Real (28 slides, 285.58s de fala integral)**:
  - Duração total de processamento na GPU RTX 5060: **16 minutos e 32 segundos (992 segundos)**.
  - Rácio de GPU por tempo de fala: **3.48x tempo real** (ou 35 segundos de GPU por cada slide de 10 segundos).
  - VRAM alocada: ~3.8 GB na RTX 5060 (permanecendo 4.2 GB livres).
- **Otimização em Batch VRAM (`sadtalker_batch.py`)**:
  - Carrega os pesos de rede e extrai coeficientes 3DMM da foto de entrada uma única vez.
  - Débito do Face Renderer na RTX 5060: **1.26 iterações/s com `batch_size=8`** (~10.1 frames/s).
  - Tempo por minuto de fala projetado: **~2.5 minutos de GPU**.

---

## 4. Recomendações de Utilização

1. **Para Aulas Semanais Completas (60 a 90 minutos de apresentação)**:
   - **Modo `--fast-static`**: Recomendado para geração instantânea (uma aula de 60 minutos é compilada em cerca de **1 minuto de GPU** após a geração dos áudios).
   - **Modo `--lipsync`**: Recomendado para aulas ou módulos chave de 10 a 20 minutos (compilação em ~30 a 50 minutos) ou em tarefas batch noturnas para aulas de 60 minutos (~2.5 horas).
2. **Para Revisão e Dublagem (`anita dub-video`)**:
   - O Whisper com aceleração CUDA na RTX 5060 transcreve vídeos inteiros de 1 hora em **7 a 11 minutos**, permitindo fluxos rápidos de legendagem automática e re-narração.

---

## 5. Salvaguardas de VRAM e Limitações Conhecidas na RTX 5060 (8 GB GDDR7, Blackwell `sm_120`)

Testes empíricos em produção com `--size 512` e `--preprocess extfull` na **RTX 5060 (7,52–8,0 GiB utilizáveis)** identificaram restrições críticas de memória e compatibilidade, já integradas como proteções em [`scripts/sadtalker_batch.py`](scripts/sadtalker_batch.py):

### 5.1. Limites Seguros de `batch_size` por Resolução (FP32)

| Resolução (`--size`) | Modo | `batch_size` seguro | Pico de VRAM típico | Débito observado | Recomendação |
|---|---|---|---|---|---|
| **`256`** (padrão) | `crop` / `extfull` | `8` (4 com offloading) | **~3,8 GB / 8 GB** | **~10,1 frames/s** | **Recomendado para produção em série** de múltiplos vídeos |
| **`512`** | `extfull` / `crop` | **`1`–`2` máx.** (`4` causa OOM) | **~4,4–5,5 GB / 8 GB** | **~2,4 frames/s** | Usar apenas para vídeos curtos ou *close-ups* grandes |

- **Auto-limite em código:** `_clamp_batch_size_for_vram()` reduz automaticamente `--batch-size > 2` para `2` quando `--size 512` corre numa GPU com `<= 8.5 GiB` VRAM.
- **Offload imediato para CPU (`_make_animation_low_vram`):** cada frame predito é movido para RAM via `.detach().cpu()`, evitando acumular centenas de tensores na VRAM em slides longos (>45 s).

### 5.2. Armadilha `torch.amp.autocast` (`float16` / `bfloat16`) em `Conv3d` (`18,76 GiB` OOM)

- **Sintoma:** ao ativar `torch.amp.autocast("cuda", dtype=torch.float16)` ou `torch.bfloat16` no `SadTalker` a `size=512`, ocorre `torch.OutOfMemoryError: CUDA out of memory. Tried to allocate 18.76 GiB` logo no primeiro passo de `F.conv3d` dentro de `self.mask(prediction)` (`dense_motion.py`), mesmo com `batch_size=1` e menos de `1,6 GiB` alocados pelo modelo.
- **Causa raiz:** no PyTorch 2.10.0.dev+cu130 sobre a arquitetura **Blackwell (`sm_120`)**, o seletor de algoritmos cuDNN para convoluções 3D em meia precisão solicita um *workspace* temporário de `18,76 GiB`, inviável em placas de 8 GB.
- **Regra obrigatória:** manter o `SadTalker` em **FP32 estrito** (sem `autocast`), onde o kernel `Conv3d` padrão cabe confortavelmente nos 8 GB com `batch_size=1` ou `batch_size=2`.

### 5.3. Otimização de CPU (`seamlessClone` Multi-thread) e Pipe Python 3.13

- No modo `extfull`/`full`, o `paste_pic.py` original do SadTalker executa `cv2.seamlessClone` num único núcleo CPU (~1,5–2 min por slide). O substituto `_paste_pic_multithreaded()` em `scripts/sadtalker_batch.py` paraleliza em até 12 *threads* (`~36 frames/s`, ~3,5 s por 127 frames) e escreve diretamente por pipe para FFmpeg (`h264_nvenc`).
- **Armadilha Python 3.13 + deadlock 64 KB em `stderr=PIPE`:** nunca chamar `proc.communicate()` após `proc.stdin.close()` (em Python 3.13 lança `ValueError: flush of closed file`), e em clipes longos (>45 s / >1 000 frames) **nunca passar `stderr=subprocess.PIPE` sem drenar** durante a escrita no `stdin` — os logs de progresso enchem o buffer de 64 KB do pipe e bloqueiam o FFmpeg em deadlock. Usar `-nostats -loglevel error` com `stdout=subprocess.DEVNULL` e `stderr=tempfile.TemporaryFile()`.

### 5.4. Escolha Prática para PiP (`--size 256 --preprocess extfull` vs `--size 512`)

Num avatar circular Picture-in-Picture de **260–280 px** em slides 1080p, o rosto propriamente dito ocupa apenas **~140×150 px**. Assim, correr **`--size 256 --preprocess extfull`** mantém uma resolução facial superior à dimensão final exibida no slide, preservando ombros/fundo sem corte ao queixo e sendo **~4× mais rápido** na RTX 5060 do que `size=512`.
