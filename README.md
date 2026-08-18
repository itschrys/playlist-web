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

## Aviso

Use apenas com conteúdos que você tem direito de baixar.
