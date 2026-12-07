"""PyTorch Fully Connected Neural Network (FNN) for PathDSP drug sensitivity regression."""

from typing import Sequence
import torch
import torch.nn as nn


class PathDSPFNN(nn.Module):
    """Multi-layer Fully Connected Neural Network with ReLU and Dropout for continuous IC50 prediction."""

    def __init__(
        self,
        input_dim: int,
        hidden_dims: Sequence[int] = (512, 256, 128),
        dropout_rate: float = 0.25,
        use_layer_norm: bool = True,
    ):
        super().__init__()
        self.input_dim = int(input_dim)
        self.hidden_dims = list(hidden_dims)
        self.dropout_rate = float(dropout_rate)
        self.use_layer_norm = bool(use_layer_norm)

        layers = []
        in_features = self.input_dim
        for h_dim in self.hidden_dims:
            linear = nn.Linear(in_features, h_dim)
            nn.init.kaiming_uniform_(linear.weight, nonlinearity="relu")
            nn.init.zeros_(linear.bias)
            layers.append(linear)
            if self.use_layer_norm:
                layers.append(nn.LayerNorm(h_dim))
            layers.append(nn.ReLU())
            if self.dropout_rate > 0:
                layers.append(nn.Dropout(p=self.dropout_rate))
            in_features = h_dim

        out_layer = nn.Linear(in_features, 1)
        nn.init.xavier_uniform_(out_layer.weight)
        nn.init.zeros_(out_layer.bias)
        layers.append(out_layer)

        self.network = nn.Sequential(*layers)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.network(x)

    def predict_mc_dropout(self, x: torch.Tensor, n_samples: int = 20) -> tuple[float, float]:
        """Estimate predictive mean and epistemic std via Monte Carlo Dropout."""
        was_training = self.training
        self.eval()
        for m in self.modules():
            if isinstance(m, nn.Dropout):
                m.train()

        preds = []
        with torch.no_grad():
            for _ in range(n_samples):
                preds.append(float(self.forward(x).squeeze().item()))

        if was_training:
            self.train()
        else:
            self.eval()

        mean_val = sum(preds) / len(preds)
        var = sum((p - mean_val) ** 2 for p in preds) / max(len(preds) - 1, 1)
        return float(mean_val), float(var ** 0.5)
