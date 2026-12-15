"""Check accelerator placement and arithmetic only. This probe measures no latency."""

import argparse
import json
import os


def main() -> None:
    """Run a small matrix product on the requested device or fail without fallback."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device", choices=("cuda:0", "mps"))  # First accelerator only.
    target = parser.parse_args().device

    # MPS checks this flag during torch import. Unsupported kernels must fail loudly.
    os.environ["PYTORCH_ENABLE_MPS_FALLBACK"] = "0"
    import torch

    # Select the matching synchronization barrier before allocating any tensors.
    if target == "cuda:0":
        if not torch.cuda.is_available():
            raise SystemExit("CUDA unavailable")
        synchronize = torch.cuda.synchronize
        hardware = torch.cuda.get_device_name(0)  # Same ordinal as the requested tensor.
    else:
        if not torch.backends.mps.is_available():
            raise SystemExit("Metal unavailable")
        synchronize = torch.mps.synchronize
        hardware = "Apple MPS"  # Backend label, no assumption about the chip model.

    # Each float32 dot product sums eight ones, an exactly representable result.
    tensor = torch.ones((8, 8), dtype=torch.float32, device=target)
    result = tensor @ tensor
    synchronize()  # Surface asynchronous device errors before reporting success.
    if result.device != torch.device("mps:0" if target == "mps" else target):
        raise RuntimeError("Unexpected effective accelerator")
    if result[0, 0].item() != 8:
        raise RuntimeError("Probe arithmetic failed")

    # Include placement and build identity without suggesting detector support.
    print(json.dumps({"probe_only": True, "requested": target, "effective": str(result.device),
                      "hardware": hardware, "torch": str(torch.__version__)}))


if __name__ == "__main__":
    # Preserve unavailable and broken device failures for shell callers.
    main()
