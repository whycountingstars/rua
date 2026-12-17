import torch
from torch import nn
from torch.nn import functional as F


class SpatialQueryHead(nn.Module):
    def __init__(self, feature_dim=2560, query_dim=2560, width=128):
        super().__init__()
        self.visual = nn.Sequential(
            nn.LayerNorm(feature_dim),
            nn.Linear(feature_dim, width),
            nn.GELU(),
            nn.Linear(width, width),
        )
        self.query = nn.Sequential(nn.LayerNorm(query_dim), nn.Linear(query_dim, width))
        self.null = nn.Sequential(nn.Linear(width * 2, width), nn.GELU(), nn.Linear(width, 2))
        self.offset = nn.Sequential(nn.Linear(width * 2, width), nn.GELU(), nn.Linear(width, 2))

    def forward(self, features, query):
        visual = self.visual(features.float())
        text = self.query(query.float())
        scores = (visual * text.unsqueeze(-2)).sum(-1) / visual.shape[-1] ** 0.5
        pooled = torch.cat((visual.mean(-2), text), dim=-1)
        logits = torch.cat((scores, self.null(pooled)), dim=-1)
        return logits, visual, text

    def locate(self, visual, text, index):
        return torch.sigmoid(self.offset(torch.cat((visual[index], text), dim=-1)))


def point_target(answer, grid_height, grid_width):
    if answer["visibility"] != "visible":
        return grid_height * grid_width + (answer["visibility"] == "absent"), None
    x, y = answer["anchor_xy_norm"]
    col = min(grid_width - 1, int(x * grid_width))
    row = min(grid_height - 1, int(y * grid_height))
    return row * grid_width + col, [x * grid_width - col, y * grid_height - row]


def training_loss(model, features, query, answer, grid_height, grid_width):
    logits, visual, text = model(features, query)
    index, offset = point_target(answer, grid_height, grid_width)
    loss = F.cross_entropy(logits.unsqueeze(0), torch.tensor([index], device=logits.device))
    if offset is not None:
        predicted = model.locate(visual, text, index)
        loss = loss + F.smooth_l1_loss(predicted, torch.tensor(offset, device=logits.device))
    return loss


def decode(model, features, query, grid_height, grid_width, target_id):
    logits, visual, text = model(features, query)
    index = int(logits.argmax())
    count = grid_height * grid_width
    if index >= count:
        return dict(
            target_id=target_id,
            visibility="unknown" if index == count else "absent",
            anchor_xy_norm=None,
            identity_verified=False,
        )
    offset = model.locate(visual, text, index)
    row, col = divmod(index, grid_width)
    return dict(
        target_id=target_id,
        visibility="visible",
        anchor_xy_norm=[
            (col + float(offset[0])) / grid_width,
            (row + float(offset[1])) / grid_height,
        ],
        identity_verified=False,
    )
