# Qwen4 GGUF Local Multimodal (T8)

Choose a local `qwen4exp` GGUF, provide a user prompt, and connect **Answer text** to T8 Show Text or a downstream node. This standalone node returns the model's answer without applying the Qwen Image 2.1 enhancer or any cloud provider.

- Text-only runs do not load a vision projector. Up to four single images are referenced as `<image1>` to `<image4>`. `<video1>` is sampled visual evidence with timestamps; audio is not analyzed or transcribed.
- Select `AUTO` for a matching vision projector, or select the exact BF16 file for your model. Models use `models/LLM` or registered external roots. Projectors can also use `models/clip_vision`.
- Defaults: 16K context, 2K generation limit, and thinking off. The optional system prompt and sampling options are under Advanced.
- The second output is a JSON run report without raw media, prompts, or reasoning. Restart ComfyUI after adding files. Install a Qwen4-compatible `llama-cpp-python` build for the ComfyUI Python environment; the node does not install it automatically.
