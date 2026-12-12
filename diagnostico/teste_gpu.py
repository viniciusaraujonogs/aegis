import os, glob, site

# registra as DLLs instaladas via pip (mesma lógica do aegis_gui.py)
for base in site.getsitepackages() + [site.getusersitepackages()]:
    for pasta in glob.glob(os.path.join(base, "nvidia", "*", "bin")):
        os.add_dll_directory(pasta)
        os.environ["PATH"] = pasta + os.pathsep + os.environ["PATH"]

import numpy as np
from faster_whisper import WhisperModel

m = WhisperModel("small", device="cuda", compute_type="float16")
list(m.transcribe(np.zeros(16000, dtype=np.float32), language="pt")[0])
print("GPU OK")