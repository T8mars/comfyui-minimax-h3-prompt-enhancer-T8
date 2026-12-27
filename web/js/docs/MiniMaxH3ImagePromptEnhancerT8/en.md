# MiniMax H3 Image prompt expansion

For text to image, describe the scene. For image editing, connect up to
16 ordered references and say exactly what to change and what must stay.
Pass the same images to the downstream H3 editor in the same order.
Connecting them only to this node does not supply the editor with pixels.

Use `expanded_prompt` as the downstream prompt. The description is in English;
visible text should keep its original spelling and language. Target words is
an approximate English word count, not tokens. Set it to 0 for automatic length.
Use the official JSON and report for inspection, not as the prompt.
