"""
aegis_volume.py — Volume geral do Windows (v3.4, modos de contexto)

Lê e muda o volume do dispositivo de saída padrão pela API de áudio do Windows
(IAudioEndpointVolume), via ctypes: nenhuma dependência nova.
Só volume (0 a 100). Não troca o dispositivo padrão nem mexe no "mudo".
"""
import ctypes
import ctypes.wintypes as w
import uuid

_CLSCTX_ALL = 0x17
_E_RENDER, _E_MULTIMEDIA = 0, 1
_RPC_E_CHANGED_MODE = -2147417850


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", w.DWORD), ("Data2", w.WORD), ("Data3", w.WORD), ("Data4", ctypes.c_ubyte * 8)]

    def __init__(self, texto):
        super().__init__()
        u = uuid.UUID(texto)
        self.Data1, self.Data2, self.Data3 = u.fields[0], u.fields[1], u.fields[2]
        for i, b in enumerate(u.bytes[8:]):
            self.Data4[i] = b


_CLSID_ENUMERADOR = _GUID("BCDE0395-E52F-467C-8E3D-C4579291692E")
_IID_ENUMERADOR = _GUID("A95664D2-9614-4F35-A746-DE8DB63617E6")
_IID_VOLUME = _GUID("5CDF2C82-841E-4546-9722-0CF74078229A")


def _metodo(obj, indice, *argtypes, restype=ctypes.HRESULT):
    """Método `indice` da vtable do objeto COM (HRESULT de erro vira OSError)."""
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    fn = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtbl[indice])
    return lambda *a: fn(obj, *a)


def _liberar(obj):
    if obj:
        _metodo(obj, 2, restype=ctypes.c_ulong)()  # IUnknown::Release


class _Endpoint:
    """with _Endpoint() as vol: ... (abre e fecha os objetos COM a cada uso)."""

    def __enter__(self):
        ole32 = ctypes.windll.ole32
        hr = ole32.CoInitializeEx(None, 2)  # STA; S_FALSE (já iniciado) também serve
        self._desinit = hr in (0, 1)
        if hr not in (0, 1, _RPC_E_CHANGED_MODE):
            raise OSError(f"CoInitializeEx falhou ({hr})")
        self._enum, self._dev, self.vol = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
        try:
            r = ole32.CoCreateInstance(ctypes.byref(_CLSID_ENUMERADOR), None, _CLSCTX_ALL,
                                       ctypes.byref(_IID_ENUMERADOR), ctypes.byref(self._enum))
            if r != 0:
                raise OSError(f"sem enumerador de áudio ({r})")
            _metodo(self._enum, 4, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(
                _E_RENDER, _E_MULTIMEDIA, ctypes.byref(self._dev))
            _metodo(self._dev, 3, ctypes.POINTER(_GUID), w.DWORD, ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_void_p))(ctypes.byref(_IID_VOLUME), _CLSCTX_ALL, None,
                                                    ctypes.byref(self.vol))
        except Exception:
            self.__exit__()
            raise
        return self.vol

    def __exit__(self, *_):
        for obj in (self.vol, self._dev, self._enum):
            try:
                _liberar(obj)
            except Exception:
                pass
        if self._desinit:
            ctypes.windll.ole32.CoUninitialize()
        return False


def obter():
    """Volume geral do Windows, 0 a 100."""
    with _Endpoint() as vol:
        nivel = ctypes.c_float()
        _metodo(vol, 9, ctypes.POINTER(ctypes.c_float))(ctypes.byref(nivel))  # GetMasterVolumeLevelScalar
        return round(nivel.value * 100)


def definir(porcento):
    """Muda o volume geral do Windows (0 a 100). Devolve o valor aplicado."""
    p = max(0, min(100, int(porcento)))
    with _Endpoint() as vol:
        _metodo(vol, 7, ctypes.c_float, ctypes.c_void_p)(ctypes.c_float(p / 100), None)  # SetMasterVolumeLevelScalar
    return p


if __name__ == "__main__":
    print(f"Volume do Windows: {obter()}%")
