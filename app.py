from __future__ import annotations

import inspect
import os

# Prevent Gradio 6 SSR Node server from binding port 7860 before Uvicorn does
os.environ["GRADIO_SSR_MODE"] = "False"

try:
    import spaces  # Must be imported before torch/transformers on HF ZeroGPU
    import gradio as gr
except ImportError:  # Local dev without HF Spaces / Gradio installed

    class _SpacesStub:
        @staticmethod
        def GPU(*_args, **_kwargs):
            def _decorator(fn):
                return fn

            return _decorator

    spaces = _SpacesStub()
    gr = None

import uvicorn
from api.main import app


@spaces.GPU(duration=30)
def _gpu_warmup(prompt: str = "ready") -> str:
    """Top-level ZeroGPU function required by Hugging Face ZeroGPU startup."""
    return f"MyContext ZeroGPU active: {prompt}"


if gr is not None:
    _demo = gr.Interface(
        fn=_gpu_warmup,
        inputs=gr.Textbox(value="ready", label="Status"),
        outputs=gr.Textbox(label="Response"),
        title="MyContext Engine",
    )
    route_count_before = len(app.router.routes)
    mount_kwargs: dict[str, object] = {"path": "/gradio"}
    if "ssr_mode" in inspect.signature(gr.mount_gradio_app).parameters:
        mount_kwargs["ssr_mode"] = False
    app = gr.mount_gradio_app(app, _demo, **mount_kwargs)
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
