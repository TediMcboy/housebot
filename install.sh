#!/bin/zsh
# Run this once to install all dependencies correctly on Python 3.9 / Apple Silicon

set -e

echo "Installing base dependencies..."
pip install -r requirements.txt

echo "Installing mlx-vlm (skipping gradio/opencv conflicts)..."
pip install mlx-vlm --no-deps

echo "Installing mlx-lm (required by mlx-vlm at runtime)..."
pip install mlx-lm --no-deps

echo ""
echo "Done. Run: python main.py"
echo ""
echo "Optional: for Kokoro neural TTS (much better voice quality):"
echo "  pip install kokoro-onnx"
echo "  Then set TTS_BACKEND=kokoro and TTS_VOICE=af_heart in .env"
