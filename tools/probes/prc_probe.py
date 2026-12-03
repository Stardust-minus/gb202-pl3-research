import sys, logging
sys.path.insert(0, "/mnt/hostnv/gpu-admin-tools")
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

from nvidia_gpu_tools import Gpu
from gpu.prc import PrcKnob
from gpu import FspRpcError

gpu = Gpu("/sys/bus/pci/devices/0000:00:02.0")
print("DEV", gpu, flush=True)
gpu._init_fsp_rpc()
print("FSP_RPC", gpu.fsp_rpc, flush=True)

knobs = [int(x, 0) for x in sys.argv[1:]] or [10, 41]
for knob_id in knobs:
    name = PrcKnob.str_from_knob_id(knob_id)
    try:
        v = gpu.fsp_rpc.prc_knob_read(knob_id)
        print(f"KNOB {knob_id:2d} {name}: 0x{v:x}", flush=True)
    except FspRpcError as e:
        print(f"KNOB {knob_id:2d} {name}: FspRpcError invalid={getattr(e, 'is_invalid_knob_error', None)} {e}", flush=True)
    except Exception as e:
        print(f"KNOB {knob_id:2d} {name}: {type(e).__name__}: {e}", flush=True)
