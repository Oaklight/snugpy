#!/usr/bin/env python3
"""Verify PyTorch CUDA import, matmul, autograd, and an optimizer step."""

from __future__ import annotations

import json
import time

import torch


def main() -> None:
    assert torch.__version__.startswith("2.11.0"), torch.__version__
    assert torch.version.cuda == "12.8", torch.version.cuda
    assert torch.cuda.is_available(), "CUDA not available"
    device = torch.device("cuda:0")
    result = {
        "torch": torch.__version__,
        "torch_cuda": torch.version.cuda,
        "device": torch.cuda.get_device_name(0),
        "capability": torch.cuda.get_device_capability(0),
    }
    left = torch.randn(8192, 8192, device=device, dtype=torch.float32)
    right = torch.randn(8192, 8192, device=device, dtype=torch.float32)
    torch.cuda.synchronize()
    started = time.perf_counter()
    product = left @ right
    torch.cuda.synchronize()
    result["matmul_seconds"] = time.perf_counter() - started
    result["matmul_shape"] = list(product.shape)
    result["matmul_finite"] = bool(torch.isfinite(product).all().item())

    x_value = torch.randn(2048, 2048, device=device, requires_grad=True)
    weight = torch.randn(2048, 2048, device=device, requires_grad=True)
    optimizer = torch.optim.SGD([x_value, weight], lr=1e-3)
    before = x_value.detach().clone()
    optimizer.zero_grad()
    prediction = x_value @ weight
    loss = (prediction - 1.0).pow(2).mean()
    loss.backward()
    result["loss"] = loss.item()
    result["x_grad_norm"] = x_value.grad.norm().item()
    result["weight_grad_norm"] = weight.grad.norm().item()
    optimizer.step()
    torch.cuda.synchronize()
    result["x_update_norm"] = (x_value.detach() - before).norm().item()
    result["optimizer_step_ok"] = bool(result["x_update_norm"] > 0)

    assert result["matmul_finite"]
    assert result["x_grad_norm"] > 0
    assert result["weight_grad_norm"] > 0
    assert result["optimizer_step_ok"]
    print(json.dumps(result, indent=2, sort_keys=True), flush=True)
    # Keep the process alive long enough for external GPU sampling.
    time.sleep(5)


if __name__ == "__main__":
    main()
