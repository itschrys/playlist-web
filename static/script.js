const urlInput = document.getElementById('url-input');
const btnLoad = document.getElementById('btn-load');
const btnAll = document.getElementById('btn-all');
const btnNone = document.getElementById('btn-none');
const btnDownload = document.getElementById('btn-download');
const itemsBody = document.getElementById('items-body');
const emptyState = document.getElementById('empty-state');
const selLabel = document.getElementById('sel-label');
const statusBar = document.getElementById('status-bar');
const progressFill = document.getElementById('progress-bar-fill');
const progressLabel = document.getElementById('progress-label');
const resultRow = document.getElementById('result-row');
const downloadLink = document.getElementById('download-link');
const fmtSelect = document.getElementById('fmt-select');
const chkSubfolder = document.getElementById('chk-subfolder');

let items = [];
let playlistTitle = 'playlist';
let pollTimer = null;

function fmtDuration(secs) {
  if (!secs) return '—';
  secs = Math.floor(secs);
  const h = Math.floor(secs / 3600);
  const m = Math.floor((secs % 3600) / 60);
  const s = secs % 60;
  const pad = (n) => String(n).padStart(2, '0');
  return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
}

function setStatus(msg) {
  statusBar.textContent = msg;
}

function renderItems() {
  itemsBody.innerHTML = '';
  emptyState.style.display = items.length ? 'none' : 'flex';

  items.forEach((item) => {
    const tr = document.createElement('tr');
    tr.dataset.id = item.id;
    tr.innerHTML = `
      <td class="cell-center"><input type="checkbox" class="row-check" checked></td>
      <td class="cell-center dim-cell">${item.index}</td>
      <td>${escapeHtml(item.title)}</td>
      <td class="dim-cell">${escapeHtml(item.uploader)}</td>
      <td class="cell-center dim-cell">${fmtDuration(item.duration)}</td>
      <td class="cell-center"><span class="status-pill status-pendente" data-status>Pendente</span></td>
    `;
    tr.querySelector('.row-check').addEventListener('change', updateSelCount);
    itemsBody.appendChild(tr);
  });
  updateSelCount();
}

function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str ?? '';
  return div.innerHTML;
}

function getSelectedRows() {
  return [...itemsBody.querySelectorAll('tr')].filter(
    (tr) => tr.querySelector('.row-check').checked
  );
}

function updateSelCount() {
  const total = items.length;
  const n = getSelectedRows().length;
  selLabel.textContent = total ? `${n} de ${total} selecionados` : 'Nenhuma playlist carregada';
  btnDownload.disabled = n === 0;
}

btnAll.addEventListener('click', () => {
  itemsBody.querySelectorAll('.row-check').forEach((c) => (c.checked = true));
  updateSelCount();
});
btnNone.addEventListener('click', () => {
  itemsBody.querySelectorAll('.row-check').forEach((c) => (c.checked = false));
  updateSelCount();
});

async function loadPlaylist() {
  const url = urlInput.value.trim();
  if (!url) {
    alert('Cole uma URL válida.');
    return;
  }

  btnLoad.disabled = true;
  btnDownload.disabled = true;
  items = [];
  renderItems();
  selLabel.textContent = 'Carregando...';
  setStatus('Carregando playlist...');
  resultRow.style.display = 'none';

  try {
    const res = await fetch('/api/playlist', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Erro desconhecido.');

    items = data.items;
    playlistTitle = data.playlist_title;
    renderItems();
    setStatus(`✅ '${playlistTitle}' — ${items.length} itens carregados`);
  } catch (err) {
    selLabel.textContent = 'Erro ao carregar.';
    setStatus(`❌ ${err.message}`);
    alert(`Erro ao carregar: ${err.message}`);
  } finally {
    btnLoad.disabled = false;
  }
}

btnLoad.addEventListener('click', loadPlaylist);
urlInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') loadPlaylist();
});

function setRowStatus(id, status, errorMsg) {
  const tr = itemsBody.querySelector(`tr[data-id="${CSS.escape(id)}"]`);
  if (!tr) return;
  const pill = tr.querySelector('[data-status]');
  const map = {
    pendente: ['Pendente', 'status-pendente'],
    baixando: ['⏳ Baixando', 'status-baixando'],
    concluido: ['✓ Concluído', 'status-concluido'],
    erro: ['✗ Erro', 'status-erro'],
  };
  const [label, cls] = map[status] || map.pendente;
  pill.textContent = label;
  pill.className = `status-pill ${cls}`;
  if (errorMsg) pill.title = errorMsg;
}

async function startDownload() {
  const selected = getSelectedRows().map((tr) => {
    const id = tr.dataset.id;
    return items.find((it) => it.id === id);
  });
  if (!selected.length) return;

  btnDownload.disabled = true;
  btnLoad.disabled = true;
  resultRow.style.display = 'none';
  progressFill.style.width = '0%';
  progressLabel.textContent = `0 / ${selected.length} concluídos`;

  try {
    const res = await fetch('/api/download', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        items: selected,
        format: fmtSelect.value,
        playlist_title: playlistTitle,
        use_subfolder: chkSubfolder.checked,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Erro ao iniciar download.');

    setStatus('Baixando itens...');
    pollStatus(data.job_id, selected.length);
  } catch (err) {
    setStatus(`❌ ${err.message}`);
    alert(`Erro: ${err.message}`);
    btnDownload.disabled = false;
    btnLoad.disabled = false;
  }
}

btnDownload.addEventListener('click', startDownload);

function pollStatus(jobId, total) {
  if (pollTimer) clearInterval(pollTimer);

  pollTimer = setInterval(async () => {
    try {
      const res = await fetch(`/api/status/${jobId}`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.error);

      Object.entries(data.status).forEach(([id, status]) => {
        setRowStatus(id, status, data.errors[id]);
      });

      progressFill.style.width = `${(data.done / data.total) * 100}%`;
      progressLabel.textContent = `${data.done} / ${data.total} concluídos`;

      if (data.finished) {
        clearInterval(pollTimer);
        setStatus(`Concluído! ${data.done}/${data.total} itens baixados.`);
        btnDownload.disabled = false;
        btnLoad.disabled = false;
        if (data.zip_ready) {
          downloadLink.href = `/api/result/${jobId}`;
          resultRow.style.display = 'flex';
        }
      }
    } catch (err) {
      clearInterval(pollTimer);
      setStatus(`❌ Erro ao verificar progresso: ${err.message}`);
      btnDownload.disabled = false;
      btnLoad.disabled = false;
    }
  }, 1200);
}
