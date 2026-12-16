from __future__ import annotations

import os
from pathlib import Path
from threading import Event
from typing import Any, Callable, Iterator

from PIL import Image
from psd_tools import PSDImage

from .discovery import reserve_output_directory
from .models import ExportItem, ExportOptions, ExportResult
from .naming import LayerNamer


ProgressCallback = Callable[[dict[str, Any]], None]


def _top_to_bottom(
    container: Any,
    include_hidden: bool,
    export_groups: bool,
    parents: tuple[str, ...] = (),
    ancestors_visible: bool = True,
) -> Iterator[tuple[Any, str, str, str | None, str | None]]:
    for layer in reversed(list(container)):
        name = str(getattr(layer, "name", "") or "未命名图层")
        path = "/".join((*parents, name))
        own_visible = bool(layer.is_visible())
        effective_visible = ancestors_visible and own_visible
        is_group = bool(layer.is_group())

        if is_group:
            if export_groups and (include_hidden or effective_visible):
                yield layer, path, "group", name, path
            if include_hidden or effective_visible:
                yield from _top_to_bottom(
                    layer,
                    include_hidden,
                    export_groups,
                    (*parents, name),
                    effective_visible,
                )
        elif include_hidden or effective_visible:
            yield layer, path, "layer", parents[-1] if parents else None, "/".join(parents) or None


def _render_layer(layer: Any, psd: Any, options: ExportOptions) -> Image.Image | None:
    bbox = tuple(int(value) for value in layer.bbox)
    if len(bbox) != 4 or bbox[2] <= bbox[0] or bbox[3] <= bbox[1]:
        return None
    viewport = (0, 0, int(psd.width), int(psd.height)) if options.size_mode == "canvas" else bbox
    layer_filter = (lambda _: True) if options.include_hidden else None
    image = layer.composite(
        viewport=viewport,
        force=True,
        layer_filter=layer_filter,
        apply_icc=True,
    )
    if image is None:
        return None
    image = image.convert("RGBA")
    alpha_bounds = image.getchannel("A").getbbox()
    if alpha_bounds is None:
        return None
    if options.size_mode == "trim":
        image = image.crop(alpha_bounds)
    return image


def _save_png(image: Image.Image, output_path: Path) -> None:
    temporary = output_path.with_name(f".{output_path.name}.tmp")
    try:
        image.save(temporary, format="PNG", optimize=True)
        os.replace(temporary, output_path)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def export_document(
    source: Path,
    options: ExportOptions,
    cancel_event: Event | Any | None = None,
    progress: ProgressCallback | None = None,
) -> ExportResult:
    source = Path(source)
    result = ExportResult(source=source, status="processing")
    try:
        psd = PSDImage.open(source)
        result.output_directory = reserve_output_directory(source)
    except Exception as exc:
        result.status = "failed"
        result.error = f"无法打开文件：{exc}"
        return result

    namer = LayerNamer(options)
    for layer, layer_path, kind, group_name, group_key in _top_to_bottom(
        psd,
        options.include_hidden,
        options.export_groups,
    ):
        if cancel_event is not None and cancel_event.is_set():
            result.status = "cancelled"
            break

        output_path = result.output_directory / namer.next_name(
            str(layer.name), group_name, group_key
        )
        try:
            image = _render_layer(layer, psd, options)
            if image is None:
                item = ExportItem(
                    layer_path=layer_path,
                    output_path=None,
                    kind=kind,
                    status="skipped",
                    reason="图层没有可导出的像素",
                )
            else:
                _save_png(image, output_path)
                item = ExportItem(
                    layer_path=layer_path,
                    output_path=output_path,
                    kind=kind,
                    status="success",
                )
        except Exception as exc:
            item = ExportItem(
                layer_path=layer_path,
                output_path=None,
                kind=kind,
                status="failed",
                reason=f"导出失败：{exc}",
            )
        result.items.append(item)
        if progress is not None:
            progress(result.to_dict())

    if result.status != "cancelled":
        if result.exported == 0:
            result.status = "failed"
            if not result.error:
                result.error = "没有可导出的图层"
        elif result.failed or result.skipped:
            result.status = "partial"
        else:
            result.status = "success"
    return result
