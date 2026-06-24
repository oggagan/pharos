"""Optional OpenTelemetry tracing.

No-ops unless OTEL_ENABLED=true and the OTel/OpenInference libs are installed, so the demo
runs with zero extra dependencies. Enable in prod for traces.
"""
from app.config import settings

_done = False


def setup_tracing() -> None:
    global _done
    if _done or not settings.otel_enabled:
        return
    try:
        from openinference.instrumentation.langchain import LangChainInstrumentor

        LangChainInstrumentor().instrument()
        _done = True
    except Exception:
        # OTel not installed / failed to init - keep running without tracing.
        _done = True
