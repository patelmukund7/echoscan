# EchoScan Edge — Backend

> AI-Powered Acoustic Structural Inspection API  
> Phase 1 MVP — Hackathon Build

---

## Overview

EchoScan Edge detects hidden structural defects by analyzing the sound produced when a user taps a material. The backend accepts a WAV recording, runs a full acoustic signal processing pipeline, and returns an AI structural health prediction.

```
POST /analyze  →  WAV + material + grid  →  { status, confidence, risk, ... }
```

---

## Architecture

```
backend/
├── app/
│   ├── main.py                    ← FastAPI app, CORS, lifespan hooks
│   ├── config.py                  ← Pydantic Settings (all tuneable params)
│   │
│   ├── api/routes/
│   │   ├── analyze.py             ← POST /analyze
│   │   ├── inspection.py          ← POST /start-inspection
│   │   └── health.py              ← GET  /health
│   │
│   ├── services/
│   │   ├── analysis_service.py    ← Pipeline orchestrator
│   │   └── inspection_service.py  ← Session management
│   │
│   ├── ml/
│   │   ├── predictor.py           ← Unified classifier interface (DI)
│   │   ├── mock_model.py          ← Signal-aware mock (Phase 1)
│   │   └── model.py               ← TensorFlow stub (Phase 2)
│   │
│   ├── preprocessing/
│   │   └── audio_processor.py     ← Mono → Resample → Normalize → Trim
│   │
│   ├── feature_extraction/
│   │   └── feature_extractor.py   ← Waveform / FFT / Mel Spec / MFCC
│   │
│   ├── models/
│   │   ├── request_models.py      ← Pydantic input schemas
│   │   └── response_models.py     ← Pydantic output schemas
│   │
│   └── utils/
│       ├── file_utils.py          ← Upload I/O + cleanup
│       └── logger.py              ← Structured logging
│
├── uploads/                       ← Temp WAV files (auto-cleaned)
├── requirements.txt
└── README.md
```

---

## Pipeline

```
1. POST /analyze  (multipart/form-data)
         ↓
2. AudioProcessor.process()
   • to_mono()          — average channels
   • resample(16 kHz)   — librosa resampler
   • normalize()        — peak normalization → [-1, 1]
   • trim_silence()     — librosa top_db=30
         ↓
3. FeatureExtractor.extract()
   • Waveform stats     — RMS energy, ZCR, peak amplitude
   • FFT                — dominant frequency, spectral centroid/bandwidth
   • Mel Spectrogram    — log-Mel mean + std
   • MFCC               — 13 coefficients (mean + std per coeff)
         ↓
4. Predictor.predict()
   → MockClassifier     (Phase 1, signal-aware heuristic)
   → TFClassifier       (Phase 2, Keras SavedModel)
         ↓
5. AnalysisResponse JSON
```

---

## Quick Start

### 1. Create virtual environment

```bash
cd backend
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. (Optional) Create .env file

```env
# .env — override any default from config.py
MODEL_BACKEND=mock
TARGET_SAMPLE_RATE=16000
DEBUG=false
```

### 4. Run the server

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Server runs at: **http://localhost:8000**  
Interactive docs: **http://localhost:8000/docs**  
OpenAPI schema: **http://localhost:8000/openapi.json**

---

## API Reference

### `GET /health`

Returns API status, version, and active model backend.

**Response:**
```json
{
  "status": "ok",
  "app_name": "EchoScan Edge API",
  "version": "1.0.0",
  "model_backend": "mock",
  "timestamp": "2025-01-01T12:00:00Z",
  "details": {
    "target_sample_rate": 16000,
    "n_mfcc": 13,
    "upload_dir": "uploads"
  }
}
```

---

### `POST /start-inspection`

Creates a new inspection session.

**Request body (JSON):**
```json
{
  "material": "carbon-fiber",
  "grid_location": "B2",
  "inspector_id": "ENG-001",
  "notes": "Wing panel section 4"
}
```

**Material options:** `carbon-fiber` | `fiberglass` | `composite-panel` | `acrylic` | `wood`  
**Grid options:** `A1` `A2` `A3` `B1` `B2` `B3` `C1` `C2` `C3`

**Response:**
```json
{
  "session_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "material": "carbon-fiber",
  "grid_location": "B2",
  "status": "ready",
  "created_at": "2025-01-01T12:00:00Z"
}
```

---

### `POST /analyze`

Runs the full acoustic inspection pipeline.

**Request:** `multipart/form-data`

| Field          | Type   | Required | Description                          |
|----------------|--------|----------|--------------------------------------|
| `audio_file`   | File   | ✅       | WAV recording (max 10 MB)            |
| `material`     | String | ✅       | Material type enum                   |
| `grid_location`| String | ✅       | Grid cell (e.g. `B2`)                |
| `session_id`   | String | ❌       | UUID from `/start-inspection`        |

**cURL Example:**
```bash
curl -X POST http://localhost:8000/analyze \
  -F "audio_file=@tap_sound.wav" \
  -F "material=carbon-fiber" \
  -F "grid_location=B2" \
  -F "session_id=3fa85f64-5717-4562-b3fc-2c963f66afa6"
```

**Response:**
```json
{
  "status": "Healthy",
  "confidence": 94.2,
  "risk": "Low",
  "selectedGrid": "B2",
  "session_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "material": "carbon-fiber",
  "timestamp": "2025-01-01T12:00:05Z",
  "model_backend": "mock",
  "audio_metadata": {
    "original_sample_rate": 44100,
    "processed_sample_rate": 16000,
    "duration_seconds": 1.234,
    "num_channels_original": 2,
    "num_samples": 19744
  },
  "features": {
    "rms_energy": 0.1823,
    "zero_crossing_rate": 0.0821,
    "peak_amplitude": 0.9741,
    "dominant_frequency_hz": 1250.0,
    "spectral_centroid_hz": 1834.6,
    "spectral_bandwidth_hz": 1124.3,
    "mfcc_mean": [-182.3, 112.4, 34.1, -12.5, 8.3, -4.1, 2.7, -1.8, 1.2, -0.9, 0.6, -0.4, 0.3],
    "mfcc_std": [18.2, 14.3, 9.1, 6.5, 5.2, 4.1, 3.3, 2.8, 2.4, 2.1, 1.9, 1.7, 1.5],
    "mel_mean": -28.4,
    "mel_std": 21.7
  }
}
```

---

## Switching to TensorFlow (Phase 2)

1. Train a Keras model and save it:
   ```python
   model.save("app/ml/saved_model/")
   ```
2. Update `.env`:
   ```env
   MODEL_BACKEND=tensorflow
   ```
3. Uncomment TensorFlow in `requirements.txt` and reinstall:
   ```bash
   pip install tensorflow==2.17.0
   ```
4. Restart the server. **No API changes required.**

The `Predictor` class automatically routes to `TensorFlowClassifier` — the API surface, response schema, and frontend integration remain identical.

---

## Configuration Reference

All settings live in `app/config.py` and can be overridden via `.env`:

| Setting                | Default      | Description                         |
|------------------------|--------------|-------------------------------------|
| `MODEL_BACKEND`        | `mock`       | `mock` or `tensorflow`              |
| `TARGET_SAMPLE_RATE`   | `16000`      | Audio resample target (Hz)          |
| `TOP_DB`               | `30.0`       | Silence trim threshold (dB)         |
| `N_MFCC`               | `13`         | MFCC coefficient count              |
| `N_FFT`                | `2048`       | FFT window size                     |
| `HOP_LENGTH`           | `512`        | STFT hop length                     |
| `N_MELS`               | `128`        | Mel filterbank bands                |
| `MAX_UPLOAD_SIZE_MB`   | `10`         | Max WAV file size                   |
| `SESSION_TTL_SECONDS`  | `3600`       | Session expiry (1 hour)             |
| `DEBUG`                | `false`      | Show full tracebacks in errors      |

---

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=app --cov-report=term-missing
```

---

## Notes for Hackathon Judges

- **Mock classifier is signal-aware** — it uses real extracted acoustic features (dominant frequency, RMS energy, ZCR, mel std, MFCC energy) compared against per-material healthy baselines. Results are deterministic and physically plausible.
- **Zero randomness** — the same WAV + material always returns the same prediction.
- **Drop-in replacement** — swapping to a trained TensorFlow model requires only a config change.
- **Full OpenAPI docs** available at `/docs` for live testing.
