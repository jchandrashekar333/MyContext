from __future__ import annotations

import os

try:
    import spaces  # Must be imported before torch/transformers on HF ZeroGPU
    import gradio as gr
except ImportError:  # Local dev without HF Spaces / Gradio installed
    spaces = None
    gr = None

import uvicorn
from api.main import app

if spaces is not None and gr is not None:

    @spaces.GPU(duration=30)
    def _gpu_warmup(prompt: str = "ready") -> str:
        """Register a ZeroGPU function so Hugging Face Spaces ZeroGPU startup passes."""
        return f"MyContext ZeroGPU active: {prompt}"

    _demo = gr.Interface(
        fn=_gpu_warmup,
        inputs=gr.Textbox(value="ready", label="Status"),
        outputs=gr.Textbox(label="Response"),
        title="MyContext Engine",
    )
    route_count_before = len(app.router.routes)
    app = gr.mount_gradio_app(app, _demo, path="/gradio")
    new_routes = app.router.routes[route_count_before:]
    if new_routes:
        del app.router.routes[route_count_before:]
        spa_idx = next(
            (
                i
                for i, route in enumerate(app.router.routes)
                if getattr(route, "path", None) == "/{full_path:path}"
            ),
            len(app.router.routes),
        )
        for offset, route in enumerate(new_routes):
            app.router.routes.insert(spa_idx + offset, route)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "7860"))
    uvicorn.run(app, host="0.0.0.0", port=port)
