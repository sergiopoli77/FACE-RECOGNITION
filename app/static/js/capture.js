(() => {
  const video = document.getElementById('video');
  const canvas = document.getElementById('canvas');
  const cameraSelect = document.getElementById('cameraSelect');
  const startBtn = document.getElementById('startBtn');
  const stopBtn = document.getElementById('stopBtn');
  const captureBtn = document.getElementById('captureBtn');
  const statusEl = document.getElementById('status');
  const thumbs = document.getElementById('thumbs');
  const facesOnly = document.getElementById('facesOnly');

  let stream = null;
  let currentDeviceId = null;

  function setStatus(msg) {
    statusEl.textContent = msg || '';
  }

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
    if (cams.length) currentDeviceId = cams[0].deviceId;
  }

  async function start() {
    try {
      if (stream) stop();
      const constraints = { video: currentDeviceId ? { deviceId: { exact: currentDeviceId } } : true, audio: false };
      stream = await navigator.mediaDevices.getUserMedia(constraints);
      video.srcObject = stream;
      startBtn.disabled = true;
      stopBtn.disabled = false;
      captureBtn.disabled = false;
      setStatus('Kamera aktif');
    } catch (e) {
      console.error(e);
      setStatus('Gagal membuka kamera: ' + e.message);
    }
  }

  function stop() {
    if (stream) {
      stream.getTracks().forEach(t => t.stop());
      stream = null;
    }
    startBtn.disabled = false;
    stopBtn.disabled = true;
    captureBtn.disabled = true;
    setStatus('Kamera berhenti');
  }

  async function capture() {
    const w = video.videoWidth || 480;
    const h = video.videoHeight || 360;
    canvas.width = w; canvas.height = h;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, w, h);
    const dataUrl = canvas.toDataURL('image/jpeg', 0.92);

    try {
      setStatus('Mengunggah...');
      const res = await fetch(window.CAPTURE_CONFIG.uploadUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
        body: JSON.stringify({ image: dataUrl, class: window.CAPTURE_CONFIG.className, faces_only: !!facesOnly.checked })
      });
      const json = await res.json();
      if (!json.ok) throw new Error('Upload gagal');
      setStatus('Tersimpan: ' + json.files.join(', '));
      // show thumbnail locally
      const img = new Image();
      img.src = dataUrl;
      img.style.width = '120px';
      img.style.height = 'auto';
      img.style.border = '1px solid #ddd';
      thumbs.prepend(img);
    } catch (e) {
      console.error(e);
      setStatus('Gagal upload: ' + e.message);
    }
  }

  cameraSelect.addEventListener('change', () => {
    currentDeviceId = cameraSelect.value;
    if (stream) start();
  });
  startBtn.addEventListener('click', start);
  stopBtn.addEventListener('click', stop);
  captureBtn.addEventListener('click', capture);

  // Need permission first to get labels for devices
  (async () => {
    try {
      await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
    } catch (_) {}
    await listCameras();
  })();
})();

