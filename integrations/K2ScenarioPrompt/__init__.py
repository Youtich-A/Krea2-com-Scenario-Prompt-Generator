"""Load an exported Scenario Studio prompt from the ComfyUI input folder."""

from pathlib import Path
import re

import folder_paths


PATTERN = re.compile(r"scenario-[0-9a-f]{12}\.txt")


class K2ScenarioPrompt:
    CATEGORY = "text"
    RETURN_TYPES = ("STRING",)
    FUNCTION = "load_text"

    @classmethod
    def INPUT_TYPES(cls):
        root = Path(folder_paths.get_input_directory()) / "k2-scenarios"
        files = sorted(p.name for p in root.glob("scenario-*.txt") if PATTERN.fullmatch(p.name) and p.is_file())
        return {"required": {"scenario": (files or ["先从场景台导出"],),
                             "character": ("STRING", {"multiline": True, "default": ""})}}

    def load_text(self, scenario, character):
        if not PATTERN.fullmatch(scenario):
            raise ValueError("请选择场景台导出的文本文件。")
        input_dir = Path(folder_paths.get_input_directory()).resolve()
        root = (input_dir / "k2-scenarios").resolve()
        path = (root / scenario).resolve()
        if not root.is_relative_to(input_dir) or path.parent != root or path.stat().st_size > 200000:
            raise ValueError("场景文件位于预期目录之外，或大于 200 KB。")
        text = path.read_text(encoding="utf-8")
        subject = character.strip() or "a character consistent with the actual scene"
        return (text.replace("[CHARACTER]", subject),)


NODE_CLASS_MAPPINGS = {"K2ScenarioPrompt": K2ScenarioPrompt}
NODE_DISPLAY_NAME_MAPPINGS = {"K2ScenarioPrompt": "K2 Scenario Prompt"}
