(() => {
  const video = document.getElementById('video');
  const canvas = document.getElementById('canvas');
  const cameraSelect = document.getElementById('cameraSelect');
  const startBtn = document.getElementById('startBtn');
  const stopBtn = document.getElementById('stopBtn');
  const statusEl = document.getElementById('status');
  const facesOnly = document.getElementById('facesOnly');
  const classGrid = document.getElementById('classGrid');
  const addClassForm = document.getElementById('addClassForm');
  const newClassName = document.getElementById('newClassName');
  const trainBtn = document.getElementById('trainBtn');
  const modelStatus = document.getElementById('modelStatus');
  const testBtn = document.getElementById('testBtn');
  const testResult = document.getElementById('testResult');
  const overlay = document.getElementById('overlay');
  const trainBar = document.getElementById('trainBar');
  const trainLogs = document.getElementById('trainLogs');
  const pRadius = document.getElementById('pRadius');
  const pNeighbors = document.getElementById('pNeighbors');
  const pGridX = document.getElementById('pGridX');
  const pGridY = document.getElementById('pGridY');
  const pFaceW = document.getElementById('pFaceW');
  const pFaceH = document.getElementById('pFaceH');
  const pThreshold = document.getElementById('pThreshold');
  const thrVal = document.getElementById('thrVal');
  const autoTest = document.getElementById('autoTest');

  let stream = null;
  let currentDeviceId = null;
  let recordTimers = new Map();
  let testHandle = null;

  function setStatus(msg) { statusEl.textContent = msg || ''; }

  async function listCameras() {
    const devices = await navigator.mediaDevices.enumerateDevices();
    const cams = devices.filter(d => d.kind === 'videoinput');
    cameraSelect.innerHTML = '';
    cams.forEach((d, idx) => {
      const opt = document.createElement('option');
      opt.value = d.deviceId;
      opt.textContent = d.label || `Kamera ${idx+1}`;
      cameraSelect.appendChild(opt);
    });
    if (!currentDeviceId && cams.length) currentDeviceId = cams[0].deviceId;
    if (currentDeviceId) cameraSelect.value = currentDeviceId;
  }

  async function startCamera() {
    try {
      if (stream) stopCamera();
      const constraints = { video: currentDeviceId ? { deviceId: { exact: currentDeviceId } } : true, audio: false };
      stream = await navigator.mediaDevices.getUserMedia(constraints);
      video.srcObject = stream;
      startBtn.disabled = true; stopBtn.disabled = false;
      setStatus('Kamera aktif');
      setTimeout(resizeOverlay, 0);
    } catch (e) {
      console.error(e); setStatus('Gagal membuka kamera: ' + e.message);
    }
  }

  function stopCamera() {
    if (stream) { stream.getTracks().forEach(t => t.stop()); stream = null; }
    startBtn.disabled = false; stopBtn.disabled = true;
    setStatus('Kamera berhenti');
    clearOverlay();
  }

  function snapshotDataUrl() {
    const w = video.videoWidth || 640; const h = video.videoHeight || 480;
    canvas.width = w; canvas.height = h;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, w, h);
    return canvas.toDataURL('image/jpeg', 0.92);
  }

  async function upload(className, dataUrl) {
    const res = await fetch('/dataset/upload', {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
      body: JSON.stringify({ image: dataUrl, class: className, faces_only: !!facesOnly.checked })
    });
    if (!res.ok) throw new Error('Upload gagal');
    return res.json();
  }

  async function refreshDetails() {
    const res = await fetch('/dataset/api/classes/details');
    const json = await res.json();
    renderGrid(json.classes || []);
  }

  function classCardTemplate(cls) {
    const el = document.createElement('div');
    el.className = 'card class-card';
    el.innerHTML = `
      <div class="card-head">
        <div class="name" title="${cls.name}">${cls.name}</div>
        <div class="actions">
          <button class="danger delete">Hapus</button>
        </div>
      </div>
      <div class="card-body">
        <div class="buttons">
          <button class="primary capture">Capture</button>
          <button class="secondary hold">Hold to Record</button>
          <label class="upload">Upload<input type="file" accept="image/*" hidden></label>
          <span class="count" title="Jumlah gambar">${cls.count} gambar</span>
        </div>
        <div class="thumbs"></div>
      </div>`;

    const btnCapture = el.querySelector('.capture');
    const btnHold = el.querySelector('.hold');
    const btnDelete = el.querySelector('.delete');
    const thumbs = el.querySelector('.thumbs');
    const countEl = el.querySelector('.count');
    const uploadInput = el.querySelector('input[type=file]');

    function pushThumb(url) {
      const img = new Image();
      img.src = url; img.loading = 'lazy';
      img.width = 96; img.height = 72; img.style.objectFit = 'cover';
      thumbs.prepend(img);
      // limit thumbs to 24
      while (thumbs.children.length > 24) thumbs.removeChild(thumbs.lastChild);
    }

    (cls.files || []).slice().reverse().forEach(f => {
      pushThumb(f.url);
    });

    btnCapture.addEventListener('click', async () => {
      if (!stream) { setStatus('Hidupkan kamera dulu'); return; }
      try {
        const dataUrl = snapshotDataUrl();
        const res = await upload(cls.name, dataUrl);
        // display latest uploaded (use local data url for immediate feedback)
        pushThumb(dataUrl);
        countEl.textContent = (parseInt((countEl.textContent||'0')) + res.files.length) + ' gambar';
      } catch (e) { console.error(e); setStatus('Gagal upload: ' + e.message); }
    });

    btnHold.addEventListener('mousedown', () => startRecording(cls.name, pushThumb, countEl));
    btnHold.addEventListener('touchstart', (e) => { e.preventDefault(); startRecording(cls.name, pushThumb, countEl); });
    const stopEv = () => stopRecording(cls.name);
    btnHold.addEventListener('mouseup', stopEv);
    btnHold.addEventListener('mouseleave', stopEv);
    btnHold.addEventListener('touchend', stopEv);

    btnDelete.addEventListener('click', async () => {
      if (!confirm(`Hapus kelas ${cls.name}?`)) return;
      const res = await fetch(`/dataset/classes/${encodeURIComponent(cls.name)}/delete`, { method: 'POST', headers: { 'Accept': 'application/json' } });
      if (res.ok) refreshDetails();
    });

    uploadInput.addEventListener('change', async (e) => {
      const file = e.target.files && e.target.files[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = async () => {
        try {
          setStatus('Mengunggah...');
          const dataUrl = reader.result;
          const res = await fetch('/dataset/upload', {
            method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
            body: JSON.stringify({ image: dataUrl, class: cls.name, faces_only: !!facesOnly.checked })
          });
          const json = await res.json();
          if (json.ok) {
            // show the uploaded image as thumb
            pushThumb(dataUrl);
            countEl.textContent = (parseInt((countEl.textContent||'0')) + json.files.length) + ' gambar';
            setStatus('Upload selesai');
          } else {
            setStatus('Upload gagal');
          }
        } catch (err) {
          console.error(err); setStatus('Upload gagal: ' + err.message);
        }
      };
      reader.readAsDataURL(file);
      // reset input value so selecting same file again triggers change
      e.target.value = '';
    });

    return el;
  }

  function renderGrid(classes) {
    classGrid.innerHTML = '';
    if (!classes.length) {
      classGrid.innerHTML = '<div class="muted">Belum ada kelas. Tambahkan di atas.</div>';
      return;
    }
    classes.forEach(cls => {
      classGrid.appendChild(classCardTemplate(cls));
    });
  }

  function startRecording(className, pushThumb, countEl) {
    if (!stream) { setStatus('Hidupkan kamera dulu'); return; }
    if (recordTimers.has(className)) return;
    const tick = async () => {
      try {
        const dataUrl = snapshotDataUrl();
        upload(className, dataUrl).then(res => {
          pushThumb(dataUrl);
          countEl.textContent = (parseInt((countEl.textContent||'0')) + res.files.length) + ' gambar';
        }).catch(e => console.error(e));
      } catch (e) { console.error(e); }
    };
    tick();
    const handle = setInterval(tick, 250);
    recordTimers.set(className, handle);
  }

  function stopRecording(className) {
    const handle = recordTimers.get(className);
    if (handle) {
      clearInterval(handle);
      recordTimers.delete(className);
    }
  }

  cameraSelect.addEventListener('change', () => {
    currentDeviceId = cameraSelect.value; if (stream) startCamera();
  });
  startBtn.addEventListener('click', (e) => { e.preventDefault(); startCamera(); });
  stopBtn.addEventListener('click', (e) => { e.preventDefault(); stopCamera(); });

  addClassForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = (newClassName.value || '').trim(); if (!name) return;
    const res = await fetch('/dataset/classes', { method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' }, body: JSON.stringify({ name }) });
    if (res.ok) { newClassName.value = ''; refreshDetails(); }
  });

  // Training with live progress (SSE)
  trainBtn?.addEventListener('click', async () => {
    if (!EventSource) { modelStatus.textContent = 'Browser tidak mendukung SSE'; return; }
    trainBtn.disabled = true; modelStatus.textContent = 'Training...';
    trainLogs && (trainLogs.textContent = '');
    trainBar && (trainBar.style.width = '0%');
    const params = new URLSearchParams({
      lbph_radius: String(pRadius?.value || 1),
      lbph_neighbors: String(pNeighbors?.value || 8),
      lbph_grid_x: String(pGridX?.value || 8),
      lbph_grid_y: String(pGridY?.value || 8),
      face_w: String(pFaceW?.value || 200),
      face_h: String(pFaceH?.value || 200),
      threshold: String(pThreshold?.value || 70)
    });
    const es = new EventSource('/dataset/api/train_stream?' + params.toString());
    let total = 0, prepared = 0;
    const log = (msg) => { if (trainLogs) { trainLogs.textContent += msg + '\n'; trainLogs.scrollTop = trainLogs.scrollHeight; } };
    es.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data);
        if (data.stage === 'init') { log(`Kelas: ${data.classes.join(', ')}`); }
        else if (data.stage === 'scan') { total = data.total||0; log(`Memindai ${total} gambar...`); }
        else if (data.stage === 'prepare') { prepared = data.idx||prepared; const pct = total? Math.round((prepared/total)*100):0; if (trainBar) trainBar.style.width = pct+'%'; }
        else if (data.stage === 'train') { log(`Melatih (${data.samples} sampel, ${data.classes} kelas)...`); }
        else if (data.stage === 'load_error') { log(`Lewati (gagal baca): ${data.file}`); }
        else if (data.stage === 'skip') { log(`Lewati (tidak valid): ${data.file}`); }
        else if (data.stage === 'done') { log('Selesai. Model: ' + data.model_path); if (trainBar) trainBar.style.width = '100%'; modelStatus.textContent = 'Training selesai'; es.close(); trainBtn.disabled = false; if (autoTest?.checked) { startCamera(); startTest(); } }
        else if (data.stage === 'error') { log('Error: ' + data.message); modelStatus.textContent = 'Gagal train'; es.close(); trainBtn.disabled = false; }
      } catch {}
    };
    es.onerror = () => { log('SSE error'); es.close(); trainBtn.disabled = false; };
  });

  function startTest() {
    if (testHandle) return;
    testBtn.textContent = 'Stop Test';
    const tick = async () => {
      if (!stream) return;
      const dataUrl = snapshotDataUrl();
      try {
        const res = await fetch('/dataset/api/predict', { method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' }, body: JSON.stringify({ image: dataUrl, threshold: pThreshold?.value ? Number(pThreshold.value) : undefined }) });
        const json = await res.json();
        if (json.ok) {
          const faces = json.faces || [];
          drawOverlay(faces);
          if (faces.length) {
            const best = faces.reduce((a,b)=> (b.confidence||0) > (a.confidence||0) ? b : a, faces[0]);
            testResult.textContent = `${best.label} ${Math.round(best.confidence||0)}% (${faces.length} wajah)`;
          } else {
            testResult.textContent = 'Tidak ada wajah terdeteksi';
          }
        } else { testResult.textContent = 'Model belum di-train'; clearOverlay(); }
      } catch (e) {
        testResult.textContent = 'Gagal prediksi'; clearOverlay();
      }
    };
    tick();
    testHandle = setInterval(tick, 500);
  }

  function stopTest() {
    if (testHandle) { clearInterval(testHandle); testHandle = null; }
    testBtn.textContent = 'Start Test';
  }

  testBtn?.addEventListener('click', () => { if (testHandle) stopTest(); else startTest(); });

  // Overlay helpers
  function clearOverlay(){ if (!overlay) return; const ctx = overlay.getContext('2d'); ctx.clearRect(0,0,overlay.width, overlay.height); }
  function drawOverlay(faces){
    if (!overlay || !video.videoWidth) return;
    const ctx = overlay.getContext('2d');
    const w = video.videoWidth||640, h=video.videoHeight||480;
    overlay.width = w; overlay.height = h;
    ctx.clearRect(0,0,w,h);
    ctx.lineWidth = 2; ctx.font = '14px ui-sans-serif, system-ui';
    faces.forEach(f => {
      const [x,y,ww,hh] = f.bbox;
      ctx.strokeStyle = f.label==='unknown' ? '#ef4444' : '#22c55e';
      ctx.strokeRect(x,y,ww,hh);
      const label = `${f.label} ${Math.round(f.confidence||0)}%`;
      const pad = 4; const tw = ctx.measureText(label).width + 8; const th = 20;
      const ty = Math.max(0, y - th);
      ctx.fillStyle = 'rgba(0,0,0,0.6)';
      ctx.fillRect(x, ty, tw, th);
      ctx.fillStyle = '#fff'; ctx.fillText(label, x + pad, ty + 14);
    });
  }

  function resizeOverlay(){ if (!overlay || !video.videoWidth) return; overlay.style.width = video.clientWidth+'px'; overlay.style.height = video.clientHeight+'px'; }
  window.addEventListener('resize', resizeOverlay);
  pThreshold && pThreshold.addEventListener('input', ()=> { if (thrVal) thrVal.textContent = String(pThreshold.value); });

  // init
  (async () => {
    try { await navigator.mediaDevices.getUserMedia({ video: true, audio: false }); } catch (_) {}
    await listCameras();
    await refreshDetails();
    resizeOverlay();
  })();
})();
