"""The cameras Windows can see, by DirectShow name."""

from typing import List


def list_devices() -> List[str]:
    """DirectShow camera names, in the order Windows numbers them."""
    try:
        import comtypes

        try:
            comtypes.CoInitialize()
        except OSError:
            pass  # already initialised on this thread
        from pygrabber.dshow_graph import FilterGraph
    except ImportError:
        return []
    return list(FilterGraph().get_input_devices())
