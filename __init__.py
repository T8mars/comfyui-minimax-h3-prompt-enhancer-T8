from comfy_api.latest import ComfyExtension, io

from .nodes import MiniMaxH3PromptEnhancer
from .music3 import MiniMaxMusic3PromptEnhancer
from .yue2 import YuE2MusicPromptEnhancer
from .music_planners import T8LyricWriter, T8ArrangementPlanner
from .qwen_image21 import QwenImage21PromptEnhancer
from .qwen4_gguf import Qwen4GGUFChat
from .happywan import HappyWanPromptEnhancer
from .kling45 import Kling45PromptEnhancer
from .moss_image import MOSSImagePromptEnhancer
from .moss_image_routes import register_moss_image_routes
from .moss_authoring_nodes import MOSSAuthoringDirector, MOSSAuthoringPage
from .moss_authoring_routes import register_moss_authoring_routes
from .seedance20 import Seedance20PromptEnhancer
from .case_library_routes import register_routes
from .local_qwen_routes import register_local_qwen_routes
from .diagnostics_routes import register_diagnostics_routes
from .provider_config import T8LLMProviderConfig
from .strata_routes import register_strata_routes
from .credential_routes import register_credential_routes
from .completion_recovery_routes import register_completion_recovery_routes
from .prompt_inspector import T8PromptInspector
from .performance_director import T8PerformanceDirectorConfig
from .combat_camera import T8CombatCameraConfig
from .storyboard_director import T8StoryboardDirectorConfig
from .visual_style_nodes import T8ColorStyleConfig, T8CreatorStyleConfig
from .visual_style_routes import register_visual_style_routes
from .h3_image import MiniMaxH3ImagePromptEnhancer
from .h3_visual_marker import T8H3VisualMarkerConfig
from .h3_spatial_editor import T8H3SpatialMarkerCanvas
from .h3_spatial_editor_routes import register_spatial_editor_routes
from .speech_reference import T8SpeechReference
from .film_workflow import (
    T8CharacterPerformanceBible,
    T8CharacterPerformanceBibleStack,
    T8FilmProjectRouter,
)
from .text_utilities import T8PromptText, T8ShowText
from .creative_suite import CREATIVE_SUITE_NODES


WEB_DIRECTORY = "./web/js"
register_routes()
register_local_qwen_routes()
register_diagnostics_routes()
register_credential_routes()
register_completion_recovery_routes()
register_strata_routes()
register_moss_image_routes()
register_moss_authoring_routes()
register_spatial_editor_routes()
register_visual_style_routes()


class T8PromptEnhancerExtension(ComfyExtension):
    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return [
            MiniMaxH3PromptEnhancer,
            Seedance20PromptEnhancer,
            MiniMaxMusic3PromptEnhancer,
            T8LLMProviderConfig,
            T8PromptInspector,
            T8PromptText,
            T8ShowText,
            T8PerformanceDirectorConfig,
            T8FilmProjectRouter,
            T8CharacterPerformanceBible,
            T8CharacterPerformanceBibleStack,
            *CREATIVE_SUITE_NODES,
            YuE2MusicPromptEnhancer,
            T8LyricWriter,
            T8ArrangementPlanner,
            QwenImage21PromptEnhancer,
            T8CombatCameraConfig,
            T8SpeechReference,
            MOSSImagePromptEnhancer,
            T8StoryboardDirectorConfig,
            T8H3VisualMarkerConfig,
            T8H3SpatialMarkerCanvas,
            MOSSAuthoringDirector,
            MOSSAuthoringPage,
            T8ColorStyleConfig,
            T8CreatorStyleConfig,
            MiniMaxH3ImagePromptEnhancer,
            Qwen4GGUFChat,
            HappyWanPromptEnhancer,
            Kling45PromptEnhancer,
        ]


async def comfy_entrypoint() -> T8PromptEnhancerExtension:
    return T8PromptEnhancerExtension()


__all__ = [
    "WEB_DIRECTORY",
    "T8PromptEnhancerExtension",
    "MiniMaxMusic3PromptEnhancer",
    "T8LyricWriter",
    "T8ArrangementPlanner",
    "QwenImage21PromptEnhancer",
    "Qwen4GGUFChat",
    "HappyWanPromptEnhancer",
    "Kling45PromptEnhancer",
    "MOSSImagePromptEnhancer",
    "MOSSAuthoringDirector",
    "MOSSAuthoringPage",
    "T8LLMProviderConfig",
    "T8PromptInspector",
    "T8PerformanceDirectorConfig",
    "T8CombatCameraConfig",
    "T8StoryboardDirectorConfig",
    "T8ColorStyleConfig",
    "T8CreatorStyleConfig",
    "MiniMaxH3ImagePromptEnhancer",
    "T8H3VisualMarkerConfig",
    "T8H3SpatialMarkerCanvas",
    "T8SpeechReference",
    "T8FilmProjectRouter",
    "T8CharacterPerformanceBible",
    "T8CharacterPerformanceBibleStack",
    "T8PromptText",
    "T8ShowText",
    "comfy_entrypoint",
]
