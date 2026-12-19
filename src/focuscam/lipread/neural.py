"""Mạng GRU nhỏ cho bộ từ cố định, hữu ích khi có nhiều mẫu mỗi từ."""

from pickle import UnpicklingError

import numpy as np
import torch
from torch import nn

from ..model import ModelError
from ..platform.accelerator import torch_device
from ..speech.config import LipSettings
from .reader import MIN_STD, BaseLipReader, LipWord, Sequence

HIDDEN = 48
EPOCHS = 150
LEARNING_RATE = 3e-3
WEIGHT_DECAY = 1e-3
NOISE = 0.15  # Độ lệch chuẩn của nhiễu thêm vào số liệu đã chuẩn hóa
SHIFT = 3  # Dịch tối đa số khung này để chịu được lệch lúc cắt từ


class _Net(nn.Module):
    def __init__(self, inputs: int, classes: int) -> None:
        super().__init__()
        self.gru = nn.GRU(inputs, HIDDEN, batch_first=True, bidirectional=True)
        self.drop = nn.Dropout(0.3)
        self.out = nn.Linear(HIDDEN * 2, classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        states, _ = self.gru(x)
        return self.out(self.drop(states.mean(dim=1)))


class NeuralLipReader(BaseLipReader):
    """Chuẩn hóa bằng thống kê của tập train rồi lấy softmax."""

    def __init__(
        self,
        net: nn.Module,
        words: list[str],
        mean: torch.Tensor,
        std: torch.Tensor,
        min_confidence: float,
    ) -> None:
        super().__init__(min_confidence)
        self._net = net.eval()
        self._words = words
        self._mean = mean
        self._std = std

    @classmethod
    def train(
        cls, samples: Sequence, words: list[str], cfg: LipSettings, seed: int = 0
    ) -> "NeuralLipReader":
        """Huấn luyện từ đầu; mỗi vòng thêm nhiễu và dịch thời gian khác nhau."""
        torch.manual_seed(seed)
        device = torch_device(cfg.device)
        names = sorted(set(words))
        x = torch.tensor(samples, device=device)
        y = torch.tensor([names.index(w) for w in words], device=device)
        mean = x.mean(dim=(0, 1))
        std = x.std(dim=(0, 1)).clamp(min=MIN_STD)
        x = (x - mean) / std
        net = _Net(x.shape[2], len(names)).to(device)
        optimizer = torch.optim.AdamW(
            net.parameters(), LEARNING_RATE, weight_decay=WEIGHT_DECAY
        )
        loss = nn.CrossEntropyLoss(label_smoothing=0.1)
        for _ in range(EPOCHS):
            shift = int(torch.randint(-SHIFT, SHIFT + 1, (1,)))
            batch = torch.roll(x, shift, dims=1) + NOISE * torch.randn_like(x)
            optimizer.zero_grad()
            loss(net(batch), y).backward()
            optimizer.step()
        return cls(net, names, mean, std, cfg.min_confidence)

    @torch.inference_mode()
    def predict(self, sequence: Sequence) -> LipWord:
        """Lớp có xác suất cao nhất."""
        x = (torch.tensor(sequence, device=self._mean.device) - self._mean) / self._std
        chances = self._net(x[None])[0].softmax(dim=0).cpu().numpy()
        best = int(np.argmax(chances))
        return LipWord(self._words[best], float(chances[best]))

    def save(self, cfg: LipSettings) -> None:
        """Ghi trọng số, bộ từ và thống kê chuẩn hóa vào một tệp."""
        cfg.model_path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "net": {k: v.cpu() for k, v in self._net.state_dict().items()},
            "words": self._words,
            "mean": self._mean.cpu(),
            "std": self._std.cpu(),
            "frames": cfg.frames,
        }
        torch.save(data, cfg.model_path)

    @classmethod
    def load(cls, cfg: LipSettings) -> "NeuralLipReader":
        """Chỉ đọc tensor và chuỗi, không chạy mã trong tệp."""
        device = torch_device(cfg.device)
        try:
            data = torch.load(cfg.model_path, map_location=device, weights_only=True)
            if data["frames"] != cfg.frames:
                raise ValueError("speech.lips.frames khác lúc train")
            net = _Net(len(data["mean"]), len(data["words"])).to(device)
            net.load_state_dict(data["net"])
        except (
            OSError,
            RuntimeError,
            KeyError,
            ValueError,
            UnpicklingError,
        ) as exc:
            raise ModelError(
                f"Không dùng được {cfg.model_path}, hãy train lại. {exc}"
            ) from exc
        words, mean, std = data["words"], data["mean"], data["std"]
        return cls(net, words, mean, std, cfg.min_confidence)
