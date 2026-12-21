"""CPU implementations of SAM3's small postprocessing kernels for Windows."""
import numpy as np
import torch
from scipy.ndimage import distance_transform_edt


def configure_sam3():
    from sam3.perflib import nms, connected_components as components
    from sam3.model import sam3_tracker_utils, edt
    from sam3.model.utils import sam1_utils

    def cpu_components(values):
        if values.ndim == 3:
            values = values.unsqueeze(1)
        if values.shape[0] == 0:
            empty = torch.zeros_like(values, dtype=torch.int64)
            return empty, empty.clone()
        return components.connected_components_cpu(values)

    def cpu_edt(values):
        masks = values.detach().cpu().numpy()
        distances = np.stack([distance_transform_edt(mask) for mask in masks]).astype(np.float32)
        return torch.from_numpy(distances).to(values.device)

    nms.generic_nms = nms.generic_nms_cpu
    components.connected_components = cpu_components
    sam3_tracker_utils.connected_components = cpu_components
    sam1_utils.connected_components = cpu_components
    edt.edt_triton = cpu_edt
    sam3_tracker_utils.edt_triton = cpu_edt

