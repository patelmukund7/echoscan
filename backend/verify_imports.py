"""Quick import verification script run during install."""
import numpy as np
import scipy
import librosa
import soundfile
import fastapi
import pydantic

print("  numpy       :", np.__version__)
print("  scipy       :", scipy.__version__)
print("  librosa     :", librosa.__version__)
print("  soundfile   :", soundfile.__version__)
print("  fastapi     :", fastapi.__version__)
print("  pydantic    :", pydantic.__version__)
print("  All imports OK.")
