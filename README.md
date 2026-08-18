# Playlist Downloader (Web)

Versão web do seu Playlist Downloader — mesma lógica (yt-dlp + ffmpeg),
agora rodando no navegador via Flask, sem precisar do PySide6.

## O que mudou em relação ao app desktop

- A interface agora é HTML/CSS/JS, servida pelo Flask (`templates/index.html`, `static/`).
- `downloader.py` virou parte do `app.py`: as `QThread` viraram `threading.Thread` comuns,
  e o progresso é reportado via **polling** (o navegador consulta `/api/status/<job_id>` a
  cada ~1.2s) em vez de sinais Qt.
- Como o navegador não pode escolher uma pasta arbitrária no disco (por segurança), os
  arquivos são baixados para uma pasta temporária no servidor (`downloads/<job_id>/`) e, ao
  final, compactados num `.zip` que aparece como botão de download na página.
- Pastas de jobs com mais de 2h são limpas automaticamente.

## Requisitos

- Python 3.10+
- FFmpeg instalado e no PATH (mesma exigência do app original)

```bash
pip install -r requirements.txt
```

## Como rodar

```bash
python app.py
```

Depois abra **http://localhost:5000** no navegador.

## Estrutura

```
playlist-web/
├── app.py                 # Backend Flask (rotas + lógica de download)
├── requirements.txt
├── templates/
│   └── index.html         # Interface
└── static/
    ├── style.css           # Mesma paleta escura/azul do app original
    └── script.js           # Fetch + polling de progresso
```

## Fluxo

1. Cola a URL da playlist/vídeo → `Carregar` → `POST /api/playlist` lista os itens.
2. Marca os itens desejados, escolhe formato (MP3/WAV) → `Baixar selecionados` →
   `POST /api/download` inicia um job em background e retorna um `job_id`.
3. O frontend faz polling em `GET /api/status/<job_id>` até `finished: true`.
4. Aparece o botão para baixar o `.zip` via `GET /api/result/<job_id>`.

## Deploy no Render (grátis)

Este repo já vem com `Dockerfile` e `render.yaml` prontos.

1. Crie uma conta em [render.com](https://render.com) (dá pra logar com GitHub).
2. No dashboard, clique **New +** → **Blueprint**.
3. Selecione este repositório (`playlist-web`). O Render vai detectar o `render.yaml`
   automaticamente e configurar o serviço (plano free, build via Docker).
4. Clique em **Apply** / **Deploy**. O primeiro build demora alguns minutos (instala
   ffmpeg + dependências dentro da imagem Docker).
5. Quando terminar, o Render te dá uma URL pública tipo `https://playlist-web-xxxx.onrender.com`.

**Importante sobre o plano free:**
- O serviço "dorme" após ~15 min sem acesso e demora ~30-50s pra acordar na próxima
  requisição (cold start) — normal, não é bug.
- Os jobs de download ficam em memória (`JOBS` no `app.py`), por isso o serviço roda
  com **1 worker apenas** (configurado no `Dockerfile`) — não escale para múltiplas
  instâncias sem mudar essa lógica para um storage compartilhado (Redis, etc.).
- Servidores de nuvem às vezes tomam bloqueio/429 do YouTube com mais frequência que
  uma máquina doméstica; se acontecer, é limitação do YouTube, não do app.

## Aviso

Use apenas com conteúdos que você tem direito de baixar.
