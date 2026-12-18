# Third-party components in the Direct Play AI search image

The Linux release image is distributed via GitHub Container Registry. See
`/opt/directplay-ai-models/packages.md` and `/opt/directplay-ai-models/ffmpeg.txt`
inside the image for the installed Python packages and FFmpeg build checksum.

## Models (downloaded on first use or baked into the image)

| Component | License | Notice |
|---|---|---|
| google/siglip2-so400m-patch14-384 (visual search) | Apache-2.0 | Copyright Google LLC. Its tokenizer is the Gemma SentencePiece vocabulary, published inside the same Apache-2.0 repository |
| IDEA-Research/grounding-dino-tiny (object check) | Apache-2.0 | Copyright IDEA Research |
| Helsinki-NLP/opus-mt-ru-en (query translation) | CC-BY-4.0 | Model by Helsinki-NLP (Jörg Tiedemann et al.), https://huggingface.co/Helsinki-NLP/opus-mt-ru-en. **Attribution is required**: keep this line in the product's about/credits text |
| OpenCV Zoo YuNet face detector | MIT | Copyright (c) 2020 Shiqi Yu |
| OpenCV Zoo SFace face recognizer | Apache-2.0 | Copyright OpenCV team. The model card does not document the training data |
| Qwen/Qwen3-VL-2B-Instruct, Qwen3-VL-4B-Instruct (VLM check, optional service) | Apache-2.0 | Copyright Alibaba Cloud (Qwen team) |
| nvidia/Cosmos-Reason2-2B (VLM check, optional, gated download, not part of the default image) | NVIDIA Open Model License | Licensed by NVIDIA Corporation under the NVIDIA Open Model License; read the licence before shipping it |

Licences of the Hugging Face models were read from their model-card metadata on 2026-11-02.

## Software

| Component | License | Notes |
|---|---|---|
| FFmpeg, BtbN static **LGPL** build (`/opt/ffmpeg`, `C:\DirectPlayAI\ffmpeg`) | LGPL-3.0-or-later (the build is configured with `--enable-version3`) | Source: https://ffmpeg.org/download.html and the build scripts https://github.com/BtbN/FFmpeg-Builds. Record the exact build (file name and SHA-256) of every release you ship. The GPL builds of the same project (libx264, libx265, ...) are **not** used |
| OpenCV (opencv-python-headless) | Apache-2.0 | The wheel bundles FFmpeg libraries under LGPL-2.1; licence files are inside the wheel |
| PyTorch, torchvision | BSD-3-Clause | The wheels bundle NVIDIA CUDA runtime libraries, cuBLAS and cuDNN under NVIDIA's licences, which allow redistribution inside an application |
| Hugging Face transformers, accelerate, tokenizers, huggingface-hub, safetensors | Apache-2.0 | |
| bitsandbytes (4-bit VLM) | MIT | |
| LanceDB, pylance, pyarrow | Apache-2.0 | |
| FastAPI, Pydantic, Starlette, Uvicorn | MIT / BSD-3-Clause | |
| PySceneDetect | BSD-3-Clause | |
| certifi, tqdm | MPL-2.0 (tqdm: MPL-2.0 AND MIT) | File-level copyleft; used unmodified |
| NVIDIA CUDA base image (`nvidia/cuda`) | NVIDIA Deep Learning Container License / CUDA EULA | Keep the licence files of the base image in the shipped image |
| Ubuntu base image packages | Various (including GPL) | Shipped as an aggregate; source packages are available from Ubuntu |

Full licence texts are available from each project's repository.

## Build information

The Linux release uses [Nuitka](https://github.com/Nuitka/Nuitka) to compile server modules.
The compiler and the private server source tree are not part of the installer.
