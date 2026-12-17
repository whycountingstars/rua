import cv2
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F


class DenseLocator(nn.Module):
    def __init__(self, classes, pretrained=None):
        super().__init__()
        from torchvision.models.segmentation import lraspp_mobilenet_v3_large

        base = lraspp_mobilenet_v3_large(weights=None, weights_backbone=None)
        if pretrained:
            base.load_state_dict(torch.load(pretrained, map_location="cpu", weights_only=True))
        self.backbone = base.backbone
        self.context = base.classifier.cbr
        self.scale = base.classifier.scale
        self.low = nn.Conv2d(40, 32, 1)
        self.coarse = nn.Sequential(nn.Conv2d(160, 64, 3, padding=1), nn.ReLU(inplace=True))
        self.rgb = nn.Sequential(nn.Conv2d(3, 12, 3, padding=1), nn.ReLU(inplace=True))
        self.refine = nn.Sequential(
            nn.Conv2d(76, 32, 3, padding=1), nn.ReLU(inplace=True), nn.Conv2d(32, classes + 1, 1)
        )
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406])[None, :, None, None])
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225])[None, :, None, None])

    def forward(self, rgb):
        normalized = (rgb - self.mean) / self.std
        features = self.backbone(normalized)
        high = self.context(features["high"]) * self.scale(features["high"])
        high = F.interpolate(
            high, size=features["low"].shape[-2:], mode="bilinear", align_corners=False
        )
        coarse = self.coarse(torch.cat((self.low(features["low"]), high), dim=1))
        coarse = F.interpolate(coarse, size=rgb.shape[-2:], mode="bilinear", align_corners=False)
        return self.refine(torch.cat((coarse, self.rgb(normalized)), dim=1))


def dense_targets(instance_map, instances):
    target = np.zeros(instance_map.shape, np.int64)
    weight = np.full(instance_map.shape, 0.15, np.float32)
    for item in instances:
        mask = instance_map == item["mask_id"]
        area = int(mask.sum())
        if not area:
            continue
        target[mask] = item["class_id"] + 1
        weight[mask] = min(1024.0, max(1.0, 4096.0 / area))
    return target, weight


def decode_dense(logits, classes, threshold):
    probabilities = torch.softmax(logits.float(), dim=0)
    confidence, labels = probabilities.max(dim=0)
    labels = labels.cpu().numpy()
    confidence = confidence.cpu().numpy()
    detections = []
    for category_id, category in enumerate(classes, 1):
        mask = (labels == category_id) & (confidence >= threshold)
        if not mask.any():
            continue
        count, components, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
        candidates = []
        for index in range(1, count):
            component = components == index
            ys, xs = np.nonzero(component)
            score = float(confidence[component].mean())
            candidates.append((score, int(stats[index, cv2.CC_STAT_AREA]), component, ys, xs))
        _, _, component, ys, xs = max(candidates, key=lambda c: (c[0], c[1]))
        distance = cv2.distanceTransform(np.pad(component.astype(np.uint8), 1), cv2.DIST_L2, 5)[
            1:-1, 1:-1
        ]
        y, x = np.unravel_index(distance.argmax(), distance.shape)
        detections.append(
            dict(
                category=category,
                confidence=float(confidence[component].mean()),
                bbox_xyxy=[int(xs.min()), int(ys.min()), int(xs.max() + 1), int(ys.max() + 1)],
                anchor_xy=[int(x), int(y)],
            )
        )
    return detections
