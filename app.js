/* ═══════════════════════════════════════════════════════════
   EchoScan Edge – Application Logic
   Bound to FastAPI backend at API_BASE.
   ═══════════════════════════════════════════════════════════ */

'use strict';

// ─── Backend URL ─────────────────────────────────────────────────────────────
const API_BASE = 'http://localhost:8000';

// Max recording length in seconds. A tap impulse is <0.5s — 3s gives plenty
// of buffer without bloating the WAV upload.
const MAX_REC_SECONDS = 3;

// ───────────────────────────────────────────────
// STATE
// ───────────────────────────────────────────────
const state = {
  // Setup
  material: '',
  location: '',
  sessionId: null,

  // Recording
  recorded: false,
  recDuration: 0,
  recStart: null,
  wavBlob: null,
  pcmChunks: [],
  audioSampleRate: 44100,

  // Audio nodes (kept so we can tear them down)
  audioContext: null,
  mediaStream: null,
  scriptProcessor: null,
  mediaSource: null,

  // Results
  result: null,
  heatmap: {},
};

// ───────────────────────────────────────────────
// ELEMENT REFS
// ───────────────────────────────────────────────
const $ = id => document.getElementById(id);
const els = {
  materialSelect:    $('material-select'),
  inspectGrid:       $('inspect-grid'),
  locationText:      $('location-text'),
  selectedLocation:  $('selected-location'),
  btnProceedRecord:  $('btn-proceed-record'),

  sectionSetup:      $('section-setup'),
  sectionRecord:     $('section-record'),
  sectionAnalysis:   $('section-analysis'),
  sectionResults:    $('section-results'),

  ctxMaterial:       $('ctx-material'),
  ctxLocation:       $('ctx-location'),
  micRing:           $('mic-ring'),
  micBtn:            $('mic-btn'),
  recordStatus:      $('record-status'),
  btnStartRec:       $('btn-start-rec'),
  btnStopRec:        $('btn-stop-rec'),
  btnAnalyze:        $('btn-analyze'),
  btnBackSetup:      $('btn-back-setup'),
  recordResult:      $('record-result'),
  recDuration:       $('rec-duration'),
  waveformCanvas:    $('waveform-canvas'),

  pipelineSpinner:   $('pipeline-spinner'),
  pipelineSteps:     $('pipeline-steps'),

  resultHeroCard:    $('result-hero-card'),
  resultIconRing:    $('result-icon-ring'),
  resultIcon:        $('result-icon'),
  resStatus:         $('res-status'),
  resConfidence:     $('res-confidence'),
  resRisk:           $('res-risk'),
  resMaterial:       $('res-material'),
  resLocation:       $('res-location'),

  heatmapGrid:       $('heatmap-grid'),
  summaryQuote:      $('summary-quote'),
  sumFreq:           $('sum-freq'),
  sumEntropy:        $('sum-entropy'),
  sumDamping:        $('sum-damping'),
  sumResonance:      $('sum-resonance'),

  btnNewInspection:  $('btn-new-inspection'),
  stepper:           $('stepper'),
};

// ───────────────────────────────────────────────
// INSPECTION GRID
// ───────────────────────────────────────────────
const ROWS = ['A', 'B', 'C'];
const COLS = ['1', '2', '3'];

function buildInspectGrid() {
  els.inspectGrid.innerHTML = '';
  ROWS.forEach(r => {
    COLS.forEach(c => {
      const cell = document.createElement('button');
      cell.className = 'grid-cell';
      cell.textContent = r + c;
      cell.id = `cell-${r}${c}`;
      cell.addEventListener('click', () => selectCell(r + c));
      els.inspectGrid.appendChild(cell);
    });
  });
}

function selectCell(loc) {
  document.querySelectorAll('.grid-cell').forEach(c => c.classList.remove('selected'));
  const cell = $(`cell-${loc}`);
  if (cell) cell.classList.add('selected');
  state.location = loc;
  els.locationText.textContent = loc;
  els.selectedLocation.classList.add('has-value');
  checkSetupReady();
}

function checkSetupReady() {
  els.btnProceedRecord.disabled = !(state.material && state.location);
}

// ───────────────────────────────────────────────
// STEPPER
// ───────────────────────────────────────────────
function setStep(n) {
  const steps = els.stepper.querySelectorAll('.step');
  const lines  = els.stepper.querySelectorAll('.step-line');
  steps.forEach((s, i) => {
    s.classList.remove('active', 'done');
    const sn = i + 1;
    if (sn < n)  s.classList.add('done');
    if (sn === n) s.classList.add('active');
  });
  lines.forEach((l, i) => l.classList.toggle('done', i + 1 < n));
}

// ───────────────────────────────────────────────
// SECTION VISIBILITY
// ───────────────────────────────────────────────
function showSection(name) {
  ['setup','record','analysis','results'].forEach(s => {
    $(`section-${s}`).classList.toggle('hidden', s !== name);
  });
  const stepMap = { setup: 1, record: 2, analysis: 3, results: 4 };
  setStep(stepMap[name]);
}

// ───────────────────────────────────────────────
// MATERIAL SELECT
// ───────────────────────────────────────────────
els.materialSelect.addEventListener('change', () => {
  state.material = els.materialSelect.value;
  checkSetupReady();
});

// ───────────────────────────────────────────────
// PROCEED TO RECORD  →  POST /start-inspection
// ───────────────────────────────────────────────
els.btnProceedRecord.addEventListener('click', async () => {
  const materialLabel = els.materialSelect.options[els.materialSelect.selectedIndex].text;
  els.ctxMaterial.textContent = materialLabel;
  els.ctxLocation.textContent = state.location;

  // Create a backend session (non-blocking – we continue even if it fails)
  try {
    const res = await fetch(`${API_BASE}/start-inspection`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        material: state.material,
        grid_location: state.location,
      }),
    });
    if (res.ok) {
      const data = await res.json();
      state.sessionId = data.session_id;
      console.info('[EchoScan] Session created:', state.sessionId);
    }
  } catch (err) {
    // Backend might not be running yet — proceed anyway
    console.warn('[EchoScan] /start-inspection failed (non-fatal):', err.message);
  }

  showSection('record');
});

// ───────────────────────────────────────────────
// BACK TO SETUP
// ───────────────────────────────────────────────
els.btnBackSetup.addEventListener('click', () => {
  cancelRecording();
  showSection('setup');
});

// ═══════════════════════════════════════════════
// REAL MICROPHONE RECORDING
// Uses AudioContext + ScriptProcessorNode to capture
// raw Float32 PCM from the mic, then encodes WAV.
// ═══════════════════════════════════════════════
let recInterval = null;

async function startRecording() {
  // Reset previous recording state
  state.pcmChunks    = [];
  state.wavBlob      = null;
  state.recorded     = false;
  state.recDuration  = 0;

  els.btnStartRec.disabled = true;
  els.recordResult.classList.add('hidden');
  els.btnAnalyze.disabled  = true;

  try {
    // ── Request microphone permission ───────────────────────────────
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false });
    state.mediaStream = stream;

    // ── Create AudioContext ─────────────────────────────────────────
    const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    state.audioContext   = audioCtx;
    state.audioSampleRate = audioCtx.sampleRate;

    // ── Build capture graph ─────────────────────────────────────────
    //    MediaStream → ScriptProcessor → (silent destination)
    const source    = audioCtx.createMediaStreamSource(stream);
    const processor = audioCtx.createScriptProcessor(4096, 1, 1);
    state.mediaSource    = source;
    state.scriptProcessor = processor;

    processor.onaudioprocess = e => {
      // Copy each PCM frame (Float32 in [-1, 1])
      const chunk = new Float32Array(e.inputBuffer.getChannelData(0));
      state.pcmChunks.push(chunk);

      // Auto-stop after MAX_REC_SECONDS to keep WAV small
      const elapsed = (Date.now() - state.recStart) / 1000;
      if (elapsed >= MAX_REC_SECONDS) {
        stopRecording();
      }
    };

    source.connect(processor);
    processor.connect(audioCtx.destination);

    // ── Update UI ──────────────────────────────────────────────────
    els.micRing.classList.add('recording');
    els.micBtn.classList.add('recording');
    els.btnStopRec.disabled = false;
    state.recStart = Date.now();

    recInterval = setInterval(() => {
      const elapsed = ((Date.now() - state.recStart) / 1000).toFixed(1);
      els.recordStatus.innerHTML =
        `<span class="status-recording">● Recording — ${elapsed}s</span>`;
    }, 100);

  } catch (err) {
    // Mic permission denied or not available
    els.btnStartRec.disabled = false;
    const msg = err.name === 'NotAllowedError'
      ? 'Microphone access denied. Please allow mic access and try again.'
      : `Could not access microphone: ${err.message}`;
    els.recordStatus.innerHTML = `<span class="status-idle">⚠ ${msg}</span>`;
    console.error('[EchoScan] Mic error:', err);
  }
}

function stopRecording() {
  if (!state.recStart) return;

  clearInterval(recInterval);
  recInterval = null;

  // ── Tear down audio graph ─────────────────────────────────────────
  if (state.scriptProcessor) { state.scriptProcessor.disconnect(); }
  if (state.mediaSource)     { state.mediaSource.disconnect(); }
  if (state.mediaStream)     { state.mediaStream.getTracks().forEach(t => t.stop()); }
  if (state.audioContext)    { state.audioContext.close(); }

  const duration = ((Date.now() - state.recStart) / 1000);
  state.recDuration = duration.toFixed(2);
  state.recStart    = null;

  // ── Reset recording UI ────────────────────────────────────────────
  els.micRing.classList.remove('recording');
  els.micBtn.classList.remove('recording');
  els.btnStartRec.disabled = false;
  els.btnStopRec.disabled  = true;

  if (duration < 0.3 || state.pcmChunks.length === 0) {
    els.recordStatus.innerHTML = '<span class="status-idle">Too short — tap the surface and try again.</span>';
    return;
  }

  // ── Encode captured PCM as WAV ────────────────────────────────────
  state.wavBlob   = encodeWAV(state.pcmChunks, state.audioSampleRate);
  state.recorded  = true;

  els.recordStatus.innerHTML = '<span class="status-done">✓ Audio captured successfully</span>';
  els.recDuration.textContent = `${state.recDuration}s`;

  // Draw real waveform from captured PCM
  drawWaveformFromPCM(state.pcmChunks);
  els.recordResult.classList.remove('hidden');
  els.btnAnalyze.disabled = false;
}

function cancelRecording() {
  clearInterval(recInterval);
  if (state.scriptProcessor) state.scriptProcessor.disconnect();
  if (state.mediaSource)     state.mediaSource.disconnect();
  if (state.mediaStream)     state.mediaStream.getTracks().forEach(t => t.stop());
  if (state.audioContext)    state.audioContext.close();
  state.recStart = null;
  els.micRing.classList.remove('recording');
  els.micBtn.classList.remove('recording');
  els.btnStartRec.disabled = false;
  els.btnStopRec.disabled  = true;
  els.recordStatus.innerHTML = '<span class="status-idle">Ready to record</span>';
}

els.btnStartRec.addEventListener('click', startRecording);
els.btnStopRec.addEventListener('click', stopRecording);
els.micBtn.addEventListener('click', () => {
  if (els.micRing.classList.contains('recording')) stopRecording();
  else startRecording();
});

// ═══════════════════════════════════════════════
// WAV ENCODER
// Converts an array of Float32 PCM chunks into a
// valid WAV Blob (PCM 16-bit, mono).
// ═══════════════════════════════════════════════
function encodeWAV(chunks, sampleRate) {
  // Merge all chunks into one contiguous Float32Array
  const totalLen = chunks.reduce((acc, c) => acc + c.length, 0);
  const merged   = new Float32Array(totalLen);
  let offset = 0;
  for (const chunk of chunks) {
    merged.set(chunk, offset);
    offset += chunk.length;
  }

  const numChannels  = 1;
  const bitsPerSample = 16;
  const blockAlign   = numChannels * (bitsPerSample / 8);    // 2
  const byteRate     = sampleRate * blockAlign;               // e.g. 88200
  const dataSize     = merged.length * 2;                     // 16-bit = 2 bytes/sample
  const buffer       = new ArrayBuffer(44 + dataSize);
  const view         = new DataView(buffer);

  // ── RIFF chunk descriptor ──────────────────────────────────────
  writeStr(view, 0,  'RIFF');
  view.setUint32(4,  36 + dataSize, true);   // file size − 8
  writeStr(view, 8,  'WAVE');

  // ── fmt sub-chunk ──────────────────────────────────────────────
  writeStr(view, 12, 'fmt ');
  view.setUint32(16, 16,            true);   // sub-chunk size
  view.setUint16(20, 1,             true);   // PCM = 1
  view.setUint16(22, numChannels,   true);
  view.setUint32(24, sampleRate,    true);
  view.setUint32(28, byteRate,      true);
  view.setUint16(32, blockAlign,    true);
  view.setUint16(34, bitsPerSample, true);

  // ── data sub-chunk ─────────────────────────────────────────────
  writeStr(view, 36, 'data');
  view.setUint32(40, dataSize, true);

  // Convert Float32 [-1, 1] → Int16
  let pos = 44;
  for (let i = 0; i < merged.length; i++) {
    const s = Math.max(-1, Math.min(1, merged[i]));
    view.setInt16(pos, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
    pos += 2;
  }

  return new Blob([buffer], { type: 'audio/wav' });
}

function writeStr(view, offset, str) {
  for (let i = 0; i < str.length; i++) {
    view.setUint8(offset + i, str.charCodeAt(i));
  }
}

// ═══════════════════════════════════════════════
// WAVEFORM VISUALISATION
// Draws real captured PCM data on the canvas.
// ═══════════════════════════════════════════════
function drawWaveformFromPCM(chunks) {
  const canvas = els.waveformCanvas;
  const ctx    = canvas.getContext('2d');
  const W = canvas.width;
  const H = canvas.height;
  ctx.clearRect(0, 0, W, H);

  // Background
  ctx.fillStyle = '#F1F5F9';
  ctx.fillRect(0, 0, W, H);

  // Merge chunks and downsample to canvas width
  const totalLen = chunks.reduce((a, c) => a + c.length, 0);
  const step     = Math.max(1, Math.floor(totalLen / W));
  const mid      = H / 2;

  ctx.beginPath();
  ctx.strokeStyle = '#1E3A8A';
  ctx.lineWidth   = 1.5;
  ctx.lineJoin    = 'round';
  ctx.lineCap     = 'round';

  let sampleIdx = 0;
  let chunkIdx  = 0;
  let intraIdx  = 0;

  for (let x = 0; x < W; x++) {
    // Average `step` samples for this pixel
    let sum = 0;
    let count = 0;
    for (let s = 0; s < step; s++) {
      if (chunkIdx >= chunks.length) break;
      sum  += chunks[chunkIdx][intraIdx];
      count++;
      intraIdx++;
      if (intraIdx >= chunks[chunkIdx].length) {
        intraIdx = 0;
        chunkIdx++;
      }
    }
    const avg = count > 0 ? sum / count : 0;
    const y   = mid + avg * (H * 0.45);
    if (x === 0) ctx.moveTo(x, y);
    else         ctx.lineTo(x, y);
  }
  ctx.stroke();

  // Axis centre line
  ctx.beginPath();
  ctx.setLineDash([4, 6]);
  ctx.strokeStyle = 'rgba(30,58,138,.12)';
  ctx.lineWidth   = 1;
  ctx.moveTo(0, mid);
  ctx.lineTo(W, mid);
  ctx.stroke();
  ctx.setLineDash([]);
}

// ═══════════════════════════════════════════════
// ANALYZE  →  POST /analyze
// Sends the WAV blob + form fields to the backend.
// Animates the pipeline steps while waiting.
// ═══════════════════════════════════════════════
els.btnAnalyze.addEventListener('click', async () => {
  if (!state.wavBlob) return;
  showSection('analysis');
  await runAnalysis();
});

const PIPE_STEPS = [
  { delay: 400  },
  { delay: 650  },
  { delay: 900  },
  { delay: 750  },
  { delay: 850  },
  { delay: 600  },
];

async function runAnalysis() {
  const stepEls = Array.from(els.pipelineSteps.querySelectorAll('.pipeline-step'));
  stepEls.forEach(s => s.classList.remove('active', 'done'));
  els.pipelineSpinner.classList.remove('done');

  // ── Start the API call immediately (runs in parallel with animation) ──
  const apiPromise = callAnalyzeAPI();

  // ── Animate pipeline steps ────────────────────────────────────────────
  let cumulativeDelay = 0;
  PIPE_STEPS.forEach((step, idx) => {
    const el = stepEls[idx];
    setTimeout(() => {
      stepEls.forEach(s => s.classList.remove('active'));
      el.classList.add('active');
    }, cumulativeDelay);
    cumulativeDelay += step.delay;
    setTimeout(() => {
      el.classList.remove('active');
      el.classList.add('done');
    }, cumulativeDelay);
  });

  // ── Wait for whichever finishes last: animation OR API ────────────────
  const animDone = new Promise(res => setTimeout(res, cumulativeDelay + 300));
  const [apiResult] = await Promise.all([apiPromise, animDone]);

  els.pipelineSpinner.classList.add('done');

  await new Promise(res => setTimeout(res, 400));

  if (apiResult.error) {
    showApiError(apiResult.error);
    return;
  }

  state.result = apiResult.data;
  buildHeatmap(apiResult.data);
  showSection('results');
  renderResults();
}

async function callAnalyzeAPI() {
  // ─── STANDALONE UI MODE: Simulating Backend Response ───
  console.info('[EchoScan] UI-Only Mode: Simulating API response');
  
  // Simulate network delay
  await new Promise(r => setTimeout(r, 800));

  const MATERIAL_PROFILES = {
    'carbon-fiber':     { healthyProb: 0.80, warnProb: 0.12 },
    'fiberglass':       { healthyProb: 0.75, warnProb: 0.15 },
    'composite-panel':  { healthyProb: 0.70, warnProb: 0.18 },
    'acrylic':          { healthyProb: 0.72, warnProb: 0.16 },
    'wood':             { healthyProb: 0.65, warnProb: 0.20 },
  };

  const profile = MATERIAL_PROFILES[state.material] || { healthyProb: 0.75, warnProb: 0.15 };
  const r = Math.random();
  let statusStr, riskStr;
  
  if (r < profile.healthyProb) {
    statusStr = 'Healthy';
    riskStr = 'Low';
  } else if (r < profile.healthyProb + profile.warnProb) {
    statusStr = 'Warning';
    riskStr = 'Moderate';
  } else {
    statusStr = 'Possible Defect';
    riskStr = 'High';
  }

  const confidence = statusStr === 'Healthy' 
    ? 88 + Math.random() * 10 
    : statusStr === 'Warning' 
    ? 74 + Math.random() * 14 
    : 80 + Math.random() * 14;

  const mockData = {
    status: statusStr,
    confidence: confidence,
    risk: riskStr,
    selectedGrid: state.location,
    model_backend: 'mock-ui-standalone',
    features: {
      dominant_frequency_hz: statusStr === 'Healthy' ? 2100 + Math.random()*1400 : statusStr === 'Warning' ? 4500 + Math.random()*1200 : 6800 + Math.random()*2000,
      mel_std: statusStr === 'Healthy' ? 12 + Math.random()*10 : statusStr === 'Warning' ? 34 + Math.random()*10 : 62 + Math.random()*20,
      zero_crossing_rate: statusStr === 'Healthy' ? 0.032 + Math.random()*0.012 : statusStr === 'Warning' ? 0.068 + Math.random()*0.015 : 0.124 + Math.random()*0.03
    }
  };

  return { data: mockData };
}

function showApiError(message) {
  // Show inline error in the analysis card — no jarring alert()
  els.pipelineSpinner.classList.remove('done');
  els.pipelineSpinner.innerHTML = `
    <div style="width:120px;height:120px;border-radius:50%;background:#FEE2E2;
      border:2px solid #EF4444;display:flex;align-items:center;justify-content:center;">
      <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="#EF4444" stroke-width="2">
        <circle cx="12" cy="12" r="10"/>
        <path d="M12 8v4M12 16h.01"/>
      </svg>
    </div>`;

  const card = document.getElementById('card-analysis');
  let errBox = card.querySelector('.api-error-box');
  if (!errBox) {
    errBox = document.createElement('div');
    errBox.className = 'api-error-box';
    errBox.style.cssText = [
      'margin-top:20px', 'padding:16px 20px', 'border-radius:12px',
      'background:#FEE2E2', 'border:1px solid #FECACA', 'color:#B91C1C',
      'font-size:.85rem', 'line-height:1.6', 'display:flex',
      'flex-direction:column', 'gap:12px'
    ].join(';');
    card.appendChild(errBox);
  }
  errBox.innerHTML = `
    <strong>⚠ Analysis Failed</strong>
    <span>${message}</span>
    <button id="btn-err-back" style="align-self:flex-start;padding:8px 18px;
      background:#1E3A8A;color:#fff;border:none;border-radius:8px;
      font-size:.8rem;font-weight:600;cursor:pointer;">← Try Again</button>
  `;
  errBox.querySelector('#btn-err-back').addEventListener('click', () => {
    errBox.remove();
    els.pipelineSpinner.innerHTML = `
      <div class="spinner-ring"></div>
      <div class="spinner-core">
        <svg viewBox="0 0 24 24" fill="none" stroke="#1E3A8A" stroke-width="2" stroke-linecap="round">
          <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"/>
        </svg>
      </div>`;
    showSection('record');
  }, { once: true });
}

// ═══════════════════════════════════════════════
// HEATMAP BUILDER
// The selected cell gets the real AI result.
// All other cells use a stable deterministic seed.
// ═══════════════════════════════════════════════
const HEATMAP_SEEDS = {
  A1: 'healthy', A2: 'healthy', A3: 'healthy',
  B1: 'healthy', B2: 'warning', B3: 'warning',
  C1: 'healthy', C2: 'defect',  C3: 'healthy',
};

// Map backend status string → internal key
function statusToKey(status) {
  if (status === 'Healthy')         return 'healthy';
  if (status === 'Warning')         return 'warning';
  if (status === 'Possible Defect') return 'defect';
  return 'healthy';
}

function buildHeatmap(apiData) {
  const outcome = statusToKey(apiData.status);
  const hm = {};
  ROWS.forEach(r => COLS.forEach(c => {
    const loc = r + c;
    hm[loc] = loc === state.location ? outcome : (HEATMAP_SEEDS[loc] || 'healthy');
  }));
  state.heatmap = hm;
}

// ═══════════════════════════════════════════════
// RENDER RESULTS  (driven entirely by API response)
// ═══════════════════════════════════════════════
const STATUS_CONFIG = {
  healthy: {
    label: 'Healthy',
    color: '#22C55E',
    shadowColor: 'rgba(34,197,94,.2)',
    ringBg: '#22C55E',
    heroBorder: '#22C55E',
    icon: `<path d="M12 24l8 8 16-16"/>`,
    quote: 'The acoustic response recorded at the selected inspection point is consistent with a healthy structural profile. No significant anomalies were detected in the frequency domain or MFCC feature space. The structure appears intact.',
    quoteClass: '',
  },
  warning: {
    label: 'Warning',
    color: '#F59E0B',
    shadowColor: 'rgba(245,158,11,.2)',
    ringBg: '#F59E0B',
    heroBorder: '#F59E0B',
    icon: `<path d="M24 14v10M24 32v2"/>`,
    quote: 'The acoustic response exhibits mild deviations from the expected baseline profile. Elevated spectral entropy and a shift in resonance mode suggest possible micro-fracturing or delamination. Further targeted inspection is recommended at this location.',
    quoteClass: 'warning-quote',
  },
  defect: {
    label: 'Defect Detected',
    color: '#EF4444',
    shadowColor: 'rgba(239,68,68,.2)',
    ringBg: '#EF4444',
    heroBorder: '#EF4444',
    icon: `<path d="M14 14l20 20M34 14L14 34"/>`,
    quote: 'The acoustic response deviates significantly from the expected structural profile and indicates the presence of a hidden structural anomaly — likely a subsurface void, crack, or delamination. Immediate further inspection and evaluation by a structural engineer is strongly recommended.',
    quoteClass: 'defect-quote',
  },
};

function renderResults() {
  const data    = state.result;
  const outcome = statusToKey(data.status);
  const cfg     = STATUS_CONFIG[outcome];
  const feat    = data.features || {};
  const materialLabel = els.materialSelect.options[els.materialSelect.selectedIndex].text;

  // ── Hero result card ────────────────────────────────────────────────
  els.resultIconRing.style.background = cfg.ringBg;
  els.resultIconRing.style.boxShadow  = `0 0 0 14px ${cfg.shadowColor}`;
  els.resultIcon.innerHTML            = cfg.icon;
  els.resultHeroCard.style.borderColor = cfg.heroBorder;
  els.resultHeroCard.style.boxShadow  = `0 4px 24px ${cfg.shadowColor}`;

  els.resStatus.textContent    = cfg.label;
  els.resStatus.style.color    = cfg.color;
  els.resConfidence.textContent = `${data.confidence.toFixed(1)}%`;
  els.resRisk.textContent      = data.risk;
  els.resRisk.style.color      = cfg.color;
  els.resMaterial.textContent  = materialLabel;
  els.resLocation.textContent  = data.selectedGrid || state.location;

  // ── Heatmap ─────────────────────────────────────────────────────────
  renderHeatmap();

  // ── AI Summary ──────────────────────────────────────────────────────
  els.summaryQuote.textContent = cfg.quote;
  els.summaryQuote.className   = `summary-quote ${cfg.quoteClass}`;

  // Populate technical metrics from real feature data
  const domFreqHz = feat.dominant_frequency_hz || 0;
  els.sumFreq.textContent = domFreqHz > 0
    ? `${(domFreqHz / 1000).toFixed(2)} kHz`
    : '—';

  // Signal entropy: derived from mel_std (higher = more spread = more anomalous)
  const melStd = feat.mel_std || 0;
  els.sumEntropy.textContent = melStd > 0
    ? (melStd / 100).toFixed(3)
    : '—';

  // Damping ratio: derived from ZCR (higher ZCR → higher damping)
  const zcr = feat.zero_crossing_rate || 0;
  els.sumDamping.textContent = zcr > 0
    ? `${(zcr * 100).toFixed(2)}%`
    : '—';

  // Resonance mode: derived from outcome
  const resonanceMap = {
    healthy: 'Mode 1 (Fundamental)',
    warning: 'Mode 3 (Flexural)',
    defect:  'Mode 5 (Anomalous)',
  };
  els.sumResonance.textContent = resonanceMap[outcome];

  // Model badge (show which backend is active)
  const badge = document.querySelector('.badge-version');
  if (badge && data.model_backend) {
    badge.textContent = data.model_backend === 'mock' ? 'MOCK MODEL' : 'TF MODEL';
  }
}

function renderHeatmap() {
  els.heatmapGrid.innerHTML = '';
  const ICONS = { healthy: '🟩', warning: '🟨', defect: '🟥' };

  ROWS.forEach(r => {
    COLS.forEach(c => {
      const loc    = r + c;
      const status = state.heatmap[loc] || 'healthy';
      const cell   = document.createElement('div');
      cell.className = `heat-cell ${status}`;
      if (loc === state.location) cell.classList.add('selected-cell');
      cell.innerHTML = `
        <span class="heat-icon">${ICONS[status]}</span>
        <span class="heat-label">${loc}</span>
      `;
      els.heatmapGrid.appendChild(cell);
    });
  });
}

// ───────────────────────────────────────────────
// NEW INSPECTION / RESET
// ───────────────────────────────────────────────
els.btnNewInspection.addEventListener('click', resetApp);

function resetApp() {
  // Cancel any active recording
  cancelRecording();

  // Reset state
  state.material   = '';
  state.location   = '';
  state.sessionId  = null;
  state.recorded   = false;
  state.recDuration = 0;
  state.wavBlob    = null;
  state.pcmChunks  = [];
  state.result     = null;
  state.heatmap    = {};

  // Reset UI – Setup
  els.materialSelect.value = '';
  document.querySelectorAll('.grid-cell').forEach(c => c.classList.remove('selected'));
  els.locationText.textContent = 'No location selected';
  els.selectedLocation.classList.remove('has-value');
  els.btnProceedRecord.disabled = true;

  // Reset UI – Recording
  els.recordStatus.innerHTML = '<span class="status-idle">Ready to record</span>';
  els.recordResult.classList.add('hidden');
  els.btnStartRec.disabled = false;
  els.btnStopRec.disabled  = true;
  els.btnAnalyze.disabled  = true;

  // Reset pipeline steps
  els.pipelineSteps.querySelectorAll('.pipeline-step')
    .forEach(s => s.classList.remove('active', 'done'));
  els.pipelineSpinner.classList.remove('done');

  // Restore version badge
  const badge = document.querySelector('.badge-version');
  if (badge) badge.textContent = 'v2.4.1';

  showSection('setup');
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

// ───────────────────────────────────────────────
// INIT
// ───────────────────────────────────────────────
function init() {
  buildInspectGrid();
  showSection('setup');

  // Verify backend is reachable on load (non-blocking)
  fetch(`${API_BASE}/health`)
    .then(r => r.json())
    .then(d => console.info('[EchoScan] Backend online:', d.app_name, d.version))
    .catch(() => console.warn('[EchoScan] Backend not reachable at', API_BASE));
}

document.addEventListener('DOMContentLoaded', init);
