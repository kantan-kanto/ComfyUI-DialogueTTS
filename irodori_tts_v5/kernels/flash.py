"""Device checks for the FlashAttention backends."""

import torch

FLASH_DTYPES = (torch.float16, torch.bfloat16)


def prefer_flash_attention(device: torch.device) -> bool:
    """Use pre-compiled Flash-Attention on Hopper and datacenter Blackwell."""
    return (
        device.type == "cuda"
        and torch.version.cuda is not None
        and torch.cuda.get_device_capability(device)[0] in (9, 10)
    )


def is_blackwell(device: torch.device) -> bool:
    return (
        device.type == "cuda"
        and torch.version.cuda is not None
        and torch.cuda.get_device_capability(device)[0] in (10, 11, 12)
    )
