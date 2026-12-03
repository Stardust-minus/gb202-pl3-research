import sys, logging, traceback
sys.path.insert(0, "/mnt/hostnv/gpu-admin-tools")
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

from nvidia_gpu_tools import Gpu, OfaFalcon

gpu = Gpu("/sys/bus/pci/devices/0000:00:02.0")
print("DEV", gpu, flush=True)
gpu._init_fsp_rpc()
print("FSP_RPC", gpu.fsp_rpc, flush=True)

for k in (10, 41):
    try:
        print(f"KNOB {k} = 0x{gpu.fsp_rpc.prc_knob_read(k):x}", flush=True)
    except Exception as e:
        print(f"KNOB {k} ERR {type(e).__name__}: {e}", flush=True)

try:
    gpu.fsp_rpc.fbdma_enable()
    print("FBDMA enable sent", flush=True)
except Exception as e:
    print(f"FBDMA enable ERR {type(e).__name__}: {e}", flush=True)

print(f"REG 0x8443c0 = 0x{gpu.read_bad_ok(0x8443c0):x}", flush=True)

try:
    falcon = OfaFalcon(gpu)
    print("FALCON", falcon, f"base=0x{falcon.base_page:x}", flush=True)
    gpu.set_bus_master(True)
    gpu._falcon_dma(falcon, 0, 4, write=False, sysmem=False)
    print("DMA0 DMEM", [hex(x) for x in falcon.read_dmem(phys_base=0, size=4)], flush=True)
except Exception as e:
    print(f"DMA ERR {type(e).__name__}: {e}", flush=True)
    traceback.print_exc()

try:
    gpu.fsp_rpc.fbdma_disable()
    print("FBDMA disabled", flush=True)
except Exception as e:
    print(f"FBDMA disable ERR {type(e).__name__}: {e}", flush=True)
