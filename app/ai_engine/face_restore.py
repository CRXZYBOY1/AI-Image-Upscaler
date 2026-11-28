"""AI face restoration with CodeFormer (pure-torch port, no basicsr).

Runs inside the main upscale pipeline: after the AI upscaler finishes,
faces detected by YuNet are restored by CodeFormer and blended back with
a feathered elliptical mask. Fidelity weight `w` (0..1) trades realism for
identity fidelity — wired to the existing `identity_protection` setting.

Architecture ported from sczhou/CodeFormer (basicsr archs, S-Lab License 1.0).
"""
from __future__ import annotations

import logging
import math
from pathlib import Path

import numpy as np

from app.core.constants import ASSETS_DIR

log = logging.getLogger(__name__)

# YuNet is tiny (233 KB) and ships inside assets/; CodeFormer weights (188 MB)
# are downloaded on first use into the per-user data dir (see weights_path()).
_CODEFORMER_PTH = ASSETS_DIR / "models" / "codeformer.pth"  # legacy dev path (old layout)
_YUNET_ONNX = ASSETS_DIR / "models" / "yunet_2023mar.onnx"

# CodeFormer always works on 512x512 crops (its VQ latent is 16x16).
_FACE_SIZE = 512

_MODEL = None  # (nn.Module, device) cache
_YUNET = None


# --------------------------------------------------------------------------
# architecture (ported verbatim from the official basicsr arch modules)
# --------------------------------------------------------------------------
import torch
import torch.nn as nn
import torch.nn.functional as F


def _normalize(in_channels):
    return nn.GroupNorm(num_groups=32, num_channels=in_channels, eps=1e-6, affine=True)


def _swish(x):
    return x * torch.sigmoid(x)


class VectorQuantizer(nn.Module):
    def __init__(self, codebook_size, emb_dim, beta):
        super().__init__()
        self.codebook_size = codebook_size
        self.emb_dim = emb_dim
        self.beta = beta
        self.embedding = nn.Embedding(self.codebook_size, self.emb_dim)

    def get_codebook_feat(self, indices, shape):
        indices = indices.view(-1, 1)
        min_encodings = torch.zeros(indices.shape[0], self.codebook_size).to(indices)
        min_encodings.scatter_(1, indices, 1)
        z_q = torch.matmul(min_encodings.float(), self.embedding.weight)
        if shape is not None:
            z_q = z_q.view(shape).permute(0, 3, 1, 2).contiguous()
        return z_q


class Downsample(nn.Module):
    def __init__(self, in_channels):
        super().__init__()
        self.conv = nn.Conv2d(in_channels, in_channels, kernel_size=3, stride=2, padding=0)

    def forward(self, x):
        x = F.pad(x, (0, 1, 0, 1), mode="constant", value=0)
        return self.conv(x)


class Upsample(nn.Module):
    def __init__(self, in_channels):
        super().__init__()
        self.conv = nn.Conv2d(in_channels, in_channels, kernel_size=3, stride=1, padding=1)

    def forward(self, x):
        x = F.interpolate(x, scale_factor=2.0, mode="nearest")
        return self.conv(x)


class ResBlock(nn.Module):
    def __init__(self, in_channels, out_channels=None):
        super().__init__()
        self.in_channels = in_channels
        self.out_channels = in_channels if out_channels is None else out_channels
        self.norm1 = _normalize(in_channels)
        self.conv1 = nn.Conv2d(in_channels, self.out_channels, 3, 1, 1)
        self.norm2 = _normalize(self.out_channels)
        self.conv2 = nn.Conv2d(self.out_channels, self.out_channels, 3, 1, 1)
        if self.in_channels != self.out_channels:
            self.conv_out = nn.Conv2d(in_channels, self.out_channels, 1, 1, 0)

    def forward(self, x_in):
        x = _swish(self.norm1(x_in))
        x = _swish(self.norm2(self.conv1(x)))
        x = self.conv2(x)
        if self.in_channels != self.out_channels:
            x_in = self.conv_out(x_in)
        return x + x_in


class AttnBlock(nn.Module):
    def __init__(self, in_channels):
        super().__init__()
        self.norm = _normalize(in_channels)
        self.q = nn.Conv2d(in_channels, in_channels, 1, 1, 0)
        self.k = nn.Conv2d(in_channels, in_channels, 1, 1, 0)
        self.v = nn.Conv2d(in_channels, in_channels, 1, 1, 0)
        self.proj_out = nn.Conv2d(in_channels, in_channels, 1, 1, 0)

    def forward(self, x):
        h_ = self.norm(x)
        b, c, h, w = h_.shape
        q = self.q(h_).reshape(b, c, h * w).permute(0, 2, 1)
        k = self.k(h_).reshape(b, c, h * w)
        v = self.v(h_).reshape(b, c, h * w)
        w_ = F.softmax(torch.bmm(q, k) * (int(c) ** (-0.5)), dim=2)
        h_ = torch.bmm(v, w_.permute(0, 2, 1)).reshape(b, c, h, w)
        return x + self.proj_out(h_)


def _calc_mean_std(feat, eps=1e-5):
    b, c = feat.size()[:2]
    feat_var = feat.view(b, c, -1).var(dim=2) + eps
    feat_std = feat_var.sqrt().view(b, c, 1, 1)
    feat_mean = feat.view(b, c, -1).mean(dim=2).view(b, c, 1, 1)
    return feat_mean, feat_std


def _adain(content_feat, style_feat):
    size = content_feat.size()
    style_mean, style_std = _calc_mean_std(style_feat)
    content_mean, content_std = _calc_mean_std(content_feat)
    normalized = (content_feat - content_mean.expand(size)) / content_std.expand(size)
    return normalized * style_std.expand(size) + style_mean.expand(size)


class Encoder(nn.Module):
    def __init__(self, in_channels, nf, emb_dim, ch_mult, num_res_blocks, resolution, attn_resolutions):
        super().__init__()
        self.num_resolutions = len(ch_mult)
        self.num_res_blocks = num_res_blocks
        self.resolution = resolution
        self.attn_resolutions = attn_resolutions

        curr_res = self.resolution
        in_ch_mult = (1,) + tuple(ch_mult)
        blocks = [nn.Conv2d(in_channels, nf, 3, 1, 1)]
        block_in_ch = nf
        for i in range(self.num_resolutions):
            block_in_ch = nf * in_ch_mult[i]
            block_out_ch = nf * ch_mult[i]
            for _ in range(self.num_res_blocks):
                blocks.append(ResBlock(block_in_ch, block_out_ch))
                block_in_ch = block_out_ch
                if curr_res in attn_resolutions:
                    blocks.append(AttnBlock(block_in_ch))
            if i != self.num_resolutions - 1:
                blocks.append(Downsample(block_in_ch))
                curr_res = curr_res // 2
        blocks.append(ResBlock(block_in_ch, block_in_ch))
        blocks.append(AttnBlock(block_in_ch))
        blocks.append(ResBlock(block_in_ch, block_in_ch))
        blocks.append(_normalize(block_in_ch))
        blocks.append(nn.Conv2d(block_in_ch, emb_dim, 3, 1, 1))
        self.blocks = nn.ModuleList(blocks)

    def forward(self, x):
        for block in self.blocks:
            x = block(x)
        return x


class Generator(nn.Module):
    def __init__(self, nf, emb_dim, ch_mult, res_blocks, img_size, attn_resolutions):
        super().__init__()
        self.nf = nf
        self.ch_mult = ch_mult
        self.num_resolutions = len(ch_mult)
        self.num_res_blocks = res_blocks
        self.resolution = img_size
        self.attn_resolutions = attn_resolutions
        block_in_ch = nf * ch_mult[-1]
        curr_res = img_size // 2 ** (self.num_resolutions - 1)

        blocks = [nn.Conv2d(emb_dim, block_in_ch, 3, 1, 1)]
        blocks.append(ResBlock(block_in_ch, block_in_ch))
        blocks.append(AttnBlock(block_in_ch))
        blocks.append(ResBlock(block_in_ch, block_in_ch))
        for i in reversed(range(self.num_resolutions)):
            block_out_ch = nf * ch_mult[i]
            for _ in range(self.num_res_blocks):
                blocks.append(ResBlock(block_in_ch, block_out_ch))
                block_in_ch = block_out_ch
                if curr_res in attn_resolutions:
                    blocks.append(AttnBlock(block_in_ch))
            if i != 0:
                blocks.append(Upsample(block_in_ch))
                curr_res = curr_res * 2
        blocks.append(_normalize(block_in_ch))
        blocks.append(nn.Conv2d(block_in_ch, 3, 3, 1, 1))
        self.blocks = nn.ModuleList(blocks)

    def forward(self, x):
        for block in self.blocks:
            x = block(x)
        return x


class VQAutoEncoder(nn.Module):
    def __init__(self, img_size, nf, ch_mult, quantizer="nearest", res_blocks=2,
                 attn_resolutions=[16], codebook_size=1024, emb_dim=256, beta=0.25):
        super().__init__()
        self.in_channels = 3
        self.nf = nf
        self.codebook_size = codebook_size
        self.embed_dim = emb_dim
        self.ch_mult = ch_mult
        self.resolution = img_size
        self.attn_resolutions = attn_resolutions
        self.beta = beta
        self.encoder = Encoder(self.in_channels, nf, emb_dim, ch_mult, res_blocks, img_size, attn_resolutions)
        self.quantize = VectorQuantizer(codebook_size, emb_dim, beta)
        self.generator = Generator(nf, emb_dim, ch_mult, res_blocks, img_size, attn_resolutions)

    def forward(self, x):
        x = self.encoder(x)
        quant, _, _ = self.quantize(x)
        return self.generator(quant)


class TransformerSALayer(nn.Module):
    def __init__(self, embed_dim, nhead=8, dim_mlp=2048, dropout=0.0):
        super().__init__()
        self.self_attn = nn.MultiheadAttention(embed_dim, nhead, dropout=dropout)
        self.linear1 = nn.Linear(embed_dim, dim_mlp)
        self.dropout = nn.Dropout(dropout)
        self.linear2 = nn.Linear(dim_mlp, embed_dim)
        self.norm1 = nn.LayerNorm(embed_dim)
        self.norm2 = nn.LayerNorm(embed_dim)
        self.dropout1 = nn.Dropout(dropout)
        self.dropout2 = nn.Dropout(dropout)
        self.activation = F.gelu

    def forward(self, tgt, query_pos=None):
        tgt2 = self.norm1(tgt)
        q = k = (tgt2 if query_pos is None else tgt2 + query_pos)
        tgt2 = self.self_attn(q, k, value=tgt2)[0]
        tgt = tgt + self.dropout1(tgt2)
        # Pre-norm FFN on the *post-attention* residual. Feeding the attention
        # branch instead (and never calling norm2) loads fine but yields a
        # blown-out, noisy face — that is a bug that shipped in v1.0.2.
        tgt2 = self.linear2(self.dropout(self.activation(self.linear1(self.norm2(tgt)))))
        tgt = tgt + self.dropout2(tgt2)
        return tgt


class Fuse_sft_block(nn.Module):
    def __init__(self, in_ch, out_ch):
        super().__init__()
        self.encode_enc = ResBlock(2 * in_ch, out_ch)
        self.scale = nn.Sequential(
            nn.Conv2d(in_ch, out_ch, 3, padding=1), nn.LeakyReLU(0.2, True),
            nn.Conv2d(out_ch, out_ch, 3, padding=1))
        self.shift = nn.Sequential(
            nn.Conv2d(in_ch, out_ch, 3, padding=1), nn.LeakyReLU(0.2, True),
            nn.Conv2d(out_ch, out_ch, 3, padding=1))

    def forward(self, enc_feat, dec_feat, w=1):
        enc_feat = self.encode_enc(torch.cat([enc_feat, dec_feat], dim=1))
        residual = w * (dec_feat * self.scale(enc_feat) + self.shift(enc_feat))
        return dec_feat + residual


class CodeFormer(VQAutoEncoder):
    def __init__(self, dim_embd=512, n_head=8, n_layers=9, codebook_size=1024,
                 latent_size=256, connect_list=("32", "64", "128", "256")):
        super().__init__(512, 64, [1, 2, 2, 4, 4, 8], "nearest", 2, [16], codebook_size)
        self.connect_list = connect_list
        self.n_layers = n_layers
        self.dim_embd = dim_embd
        self.dim_mlp = dim_embd * 2

        self.position_emb = nn.Parameter(torch.zeros(latent_size, dim_embd))
        self.feat_emb = nn.Linear(256, dim_embd)
        self.ft_layers = nn.Sequential(
            *[TransformerSALayer(embed_dim=dim_embd, nhead=n_head, dim_mlp=self.dim_mlp) for _ in range(n_layers)])
        self.idx_pred_layer = nn.Sequential(
            nn.LayerNorm(dim_embd), nn.Linear(dim_embd, codebook_size, bias=False))

        self.channels = {"16": 512, "32": 256, "64": 256, "128": 128, "256": 128, "512": 64}
        self.fuse_encoder_block = {"512": 2, "256": 5, "128": 8, "64": 11, "32": 14, "16": 18}
        self.fuse_generator_block = {"16": 6, "32": 9, "64": 12, "128": 15, "256": 18, "512": 21}

        self.fuse_convs_dict = nn.ModuleDict()
        for f_size in self.connect_list:
            in_ch = self.channels[f_size]
            self.fuse_convs_dict[f_size] = Fuse_sft_block(in_ch, in_ch)

    def forward(self, x, w=0, detach_16=True, adain=False):
        enc_feat_dict = {}
        out_list = [self.fuse_encoder_block[f] for f in self.connect_list]
        for i, block in enumerate(self.encoder.blocks):
            x = block(x)
            if i in out_list:
                enc_feat_dict[str(x.shape[-1])] = x.clone()
        lq_feat = x  # encoder output: (b, 256, 16, 16) for a 512 input

        pos_emb = self.position_emb.unsqueeze(1).repeat(1, x.shape[0], 1)
        query_emb = self.feat_emb(lq_feat.flatten(2).permute(2, 0, 1))
        for layer in self.ft_layers:
            query_emb = layer(query_emb, query_pos=pos_emb)

        logits = self.idx_pred_layer(query_emb).permute(1, 0, 2)  # (hw)bn -> b(hw)n

        soft_one_hot = F.softmax(logits, dim=2)
        _, top_idx = torch.topk(soft_one_hot, 1, dim=2)
        quant_feat = self.quantize.get_codebook_feat(
            top_idx, shape=[x.shape[0], 16, 16, 256])
        if detach_16:
            quant_feat = quant_feat.detach()
        if adain:
            quant_feat = _adain(quant_feat, lq_feat)

        x = quant_feat
        fuse_list = [self.fuse_generator_block[f] for f in self.connect_list]
        for i, block in enumerate(self.generator.blocks):
            x = block(x)
            if i in fuse_list:
                f_size = str(x.shape[-1])
                if w > 0:
                    x = self.fuse_convs_dict[f_size](enc_feat_dict[f_size].detach(), x, w)
        return x


# --------------------------------------------------------------------------
# face detection (YuNet) + restoration
# --------------------------------------------------------------------------
def detect_faces_yunet(rgb: np.ndarray, score_thr: float = 0.6) -> list[tuple[int, int, int, int]]:
    """YuNet detection. Returns [(x, y, w, h)] in source pixel coordinates."""
    global _YUNET
    if not _YUNET_ONNX.exists():
        return []
    if _YUNET is None:
        import cv2

        _YUNET = cv2.FaceDetectorYN.create(str(_YUNET_ONNX), "", (0, 0), score_thr)
    import cv2

    h, w = rgb.shape[:2]
    det = _YUNET
    det.setInputSize((w, h))
    _, faces = det.detect(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    out = []
    if faces is not None:
        for f in faces:  # x, y, w, h, 5 landmarks(10), score
            x, y, fw, fh = int(f[0]), int(f[1]), int(f[2]), int(f[3])
            if fw >= 24 and fh >= 24:
                out.append((x, y, fw, fh))
    return out


CODEFORMER_URL = (
    "https://github.com/CRXZYBOY1/AI-Image-Upscaler/releases/download/models-v1/codeformer.pth"
)
CODEFORMER_SHA256 = "19988b9362635c21b77cd70492d51092be1d651d1e2a87fca9187b153c06481a"


def user_weights_path() -> Path:
    """Download destination for the weights (per-user data dir)."""
    from app.core.settings import _config_dir

    return _config_dir() / "models" / "bundled" / "codeformer.pth"


def download_weights(progress_cb=None, cancel=None) -> Path:
    """First-use download of the ~188MB fp16 weights; returns the local path."""
    from app.core.updates import download_file

    return download_file(
        CODEFORMER_URL, user_weights_path(), progress_cb=progress_cb, cancel=cancel, sha256=CODEFORMER_SHA256
    )


def weights_path() -> Path | None:
    """Where the CodeFormer weights live on this machine, if downloaded.

    Checks (in order):
      1. the user data dir (downloaded on first use — keeps the installer small)
      2. assets/models/bundled (dev machine / old installers)
    """
    from app.core.settings import _config_dir

    user_copy = _config_dir() / "models" / "bundled" / "codeformer.pth"
    if user_copy.exists():
        return user_copy
    if _CODEFORMER_PTH.exists():
        return _CODEFORMER_PTH
    return None


def is_installed() -> bool:
    return weights_path() is not None


def _get_model(device: str):
    """Load CodeFormer once (cached); returns the eval-mode module."""
    global _MODEL
    if _MODEL is not None and _MODEL[1] == device:
        return _MODEL[0]
    path = weights_path()
    if path is None:
        raise FileNotFoundError(
            "CodeFormer weights are not downloaded yet — enable it once to download (188 MB)"
        )
    net = CodeFormer()
    sd = torch.load(str(path), map_location="cpu", weights_only=True)
    sd = sd.get("params_ema", sd)
    net.load_state_dict(sd, strict=True)
    net.eval().to(device)
    _MODEL = (net, device)
    log.info("CodeFormer loaded on %s", device)
    return net


@torch.no_grad()
def restore_face_patch(rgb_patch: np.ndarray, fidelity: float = 0.7, device: str = "cuda:0") -> np.ndarray:
    """CodeFormer on one BGR->RGB uint8 patch, any size. Returns uint8 RGB."""
    import cv2

    net = _get_model(device)
    h, w = rgb_patch.shape[:2]
    img = cv2.resize(rgb_patch, (_FACE_SIZE, _FACE_SIZE), interpolation=cv2.INTER_LINEAR)
    t = torch.from_numpy(img.astype(np.float32) / 255.0).permute(2, 0, 1).unsqueeze(0).to(device)
    out = net(t, w=float(np.clip(fidelity, 0.0, 1.0)), adain=True)[0]
    out = out.clamp(0, 1).mul(255).byte().permute(1, 2, 0).cpu().numpy()
    return cv2.resize(out, (w, h), interpolation=cv2.INTER_LANCZOS4)


def ellipse_mask(shape, feather: float = 0.18) -> np.ndarray:
    h, w = shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w / 2) / (w / 2)
    ny = (yy - h / 2) / (h / 2)
    d = np.sqrt(nx**2 + ny**2)
    m = np.clip((1.0 - d) / max(1e-6, feather), 0, 1)
    return m[..., None].astype(np.float32)


def restore_faces_in_image(out_rgb, src_rgb, scale_x, scale_y, fidelity, device, stats):
    """Pipeline hook: detect on the source, restore on the upscaled result.

    out_rgb / src_rgb: uint8 RGB. Faces found on the source are mapped to the
    upscaled canvas, padded, restored and blended back with a feathered mask.
    Returns (image, restored_count).
    """
    import cv2

    faces = detect_faces_yunet(src_rgb)
    if not faces:
        return out_rgb, 0
    out = out_rgb
    for (x, y, w, h) in faces:
        # map box to the upscaled canvas, pad 35% so hair/chin get context
        pw = int(w * 0.35)
        ph = int(h * 0.35)
        sx0, sy0 = max(0, x - pw), max(0, y - ph)
        sx1, sy1 = min(src_rgb.shape[1], x + w + pw), min(src_rgb.shape[0], y + h + ph)
        ox0, oy0 = int(sx0 * scale_x), int(sy0 * scale_y)
        ox1, oy1 = int(sx1 * scale_x), int(sy1 * scale_y)
        ox1, oy1 = min(ox1, out.shape[1]), min(oy1, out.shape[0])
        if ox1 - ox0 < 24 or oy1 - oy0 < 24:
            continue
        patch = out[oy0:oy1, ox0:ox1]
        try:
            fixed = restore_face_patch(patch, fidelity, device)
        except Exception as e:  # GPU hiccup -> skip this face, don't kill the job
            stats.warnings.append(f"face restore failed ({e}); face skipped")
            continue
        mask = ellipse_mask(patch.shape[:2], feather=0.18)
        blended = patch.astype(np.float32) * (1 - mask) + fixed.astype(np.float32) * mask
        out[oy0:oy1, ox0:ox1] = np.clip(blended, 0, 255).astype(np.uint8)
    return out, len(faces)
