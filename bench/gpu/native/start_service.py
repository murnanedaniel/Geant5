"""Start only the leased GPU service while Python loads the production steering."""
import ctypes
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import runpy
import sys
import time


class Native(ctypes.Structure):
    # Layout of the three pointers returned by g5_graph_api in packet.hh.
    _fields_ = [('open', ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_char_p)),
                ('run', ctypes.c_void_p), ('error', ctypes.CFUNCTYPE(ctypes.c_char_p))]


def initialize(library):
    start = time.monotonic()
    library.g5_graph_api.argtypes = ()
    library.g5_graph_api.restype = ctypes.POINTER(Native)
    api = library.g5_graph_api().contents
    if api.open(os.fsencode(os.environ['G5_NATIVE_ROOT']), os.fsencode(os.environ['G5_ATOMIC'])):
        raise RuntimeError(api.error().decode())
    print(f'G5_SERVICE_START begin={start:.9f} ready={time.monotonic():.9f}', flush=True)


if __name__ == '__main__':
    driver = Path(sys.argv[1]).resolve()
    assert driver == Path(__file__).resolve().parents[3] / 'stack/ddsim_golden.py'
    sys.argv = sys.argv[1:]
    sys.path[0] = str(driver.parent)
    # Both callers open exactly this library. Its call_once also blocks
    # each tracking worker until the shared pool is ready.
    service = ctypes.CDLL(os.environ['G5_SHOWER_LIBRARY'], mode=ctypes.RTLD_LOCAL)
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(initialize, service)
        try:
            runpy.run_path(str(driver), run_name='__main__')
        finally:
            future.result()
