# Speech and subtitle reference

The node is off by default. Enable it and choose **one** source. To use
existing subtitles offline, select Provided text, choose the matching format
and paste the text. Use `reference` for context or `keep_dialogue` to preserve
dialogue in the prompt. Connect `speech_reference` to the enhancer.

For recognition, select AUDIO or VIDEO and connect the corresponding media.
This path requires an already running Strata service with CPU-guarded ASR.
Check the selected time range and offset in the timed transcript or SRT
before sending the result downstream. This node does not render subtitles.
