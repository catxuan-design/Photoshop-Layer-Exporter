#target photoshop

app.bringToFront();

if (!documents.length) {
    alert("没有打开文档");
} else {

    var doc = app.activeDocument;
    var docName = doc.name.replace(/\.[^.]+$/, "");

    // ===== 1. 选择导出根目录 =====
    var outputParent = Folder.selectDialog("选择导出根目录（将在此目录下新建文件夹）");
    if (!outputParent) { /* 取消 */ }
    else {

        // ===== 2. 配置弹窗 =====
        var confirmed = false;
        var win = new Window("dialog", "图层导出工具");
        win.orientation = "column";
        win.alignChildren = "left";

        // --- 导出文件夹名 ---
        var row1 = win.add("group");
        row1.add("statictext", undefined, "导出文件夹名：");
        var folderInput = row1.add("edittext", undefined, docName);
        folderInput.characters = 22;

        win.add("statictext", undefined, "");

        // --- 按组名建子文件夹 ---
        var groupCheck = win.add("checkbox", undefined, "按组名新建子文件夹分类");

        win.add("statictext", undefined, "");

        // --- 裁切透明像素 ---
        var trimCheck = win.add("checkbox", undefined, "裁切透明像素");
        var marginRow = win.add("group");
        marginRow.add("statictext", undefined, "保留边缘透明像素：");
        var marginInput = marginRow.add("edittext", undefined, "0");
        marginInput.characters = 4;
        marginRow.add("statictext", undefined, "  px");
        marginRow.enabled = false;
        trimCheck.onClick = function () { marginRow.enabled = trimCheck.value; };

        win.add("statictext", undefined, "");

        // --- 导出尺寸 ---
        win.add("statictext", undefined, "导出尺寸：");

        var sizeGroup = win.add("group");
        sizeGroup.orientation = "column";
        sizeGroup.alignChildren = "left";

        var rbCanvas = sizeGroup.add("radiobutton", undefined, "画布大小");
        var rb512   = sizeGroup.add("radiobutton", undefined, "512 × 512");
        var rb256   = sizeGroup.add("radiobutton", undefined, "256 × 256");
        var rb128   = sizeGroup.add("radiobutton", undefined, "128 × 128");

        var customRow = sizeGroup.add("group");
        var rbCustom   = customRow.add("radiobutton", undefined, "手动填入：");
        var customW    = customRow.add("edittext", undefined, "512");
        customW.characters = 5;
        customRow.add("statictext", undefined, " × ");
        var customH    = customRow.add("edittext", undefined, "512");
        customH.characters = 5;

        rbCanvas.value = true;

        win.add("statictext", undefined, "");

        // --- 按钮 ---
        var btnRow = win.add("group");
        btnRow.alignment = "center";
        var okBtn = btnRow.add("button", undefined, "导出");
        var cancelBtn = btnRow.add("button", undefined, "取消");

        okBtn.onClick = function () { confirmed = true; win.close(); };
        cancelBtn.onClick = function () { win.close(); };

        win.show();

        if (confirmed) {

            // ===== 3. 解析配置 =====
            var folderName = sanitizeName(folderInput.text, docName);

            var useGroupFolders = groupCheck.value;

            var useTrim    = trimCheck.value;
            var trimMargin = useTrim ? parseInt(marginInput.text, 10) : 0;
            if (isNaN(trimMargin) || trimMargin < 0) trimMargin = 0;

            var targetW, targetH, useCustomSize = false;
            if (rb512.value)      { targetW = 512; targetH = 512; useCustomSize = true; }
            else if (rb256.value) { targetW = 256; targetH = 256; useCustomSize = true; }
            else if (rb128.value) { targetW = 128; targetH = 128; useCustomSize = true; }
            else if (rbCustom.value) {
                targetW = parseInt(customW.text, 10);
                targetH = parseInt(customH.text, 10);
                if (isNaN(targetW) || targetW < 1) targetW = 512;
                if (isNaN(targetH) || targetH < 1) targetH = 512;
                useCustomSize = true;
            }

            // ===== 4. 创建主导出文件夹 =====
            var mainFolder = new Folder(outputParent + "/" + folderName);
            if (!mainFolder.exists && !mainFolder.create()) {
                throw new Error("无法创建导出文件夹：" + mainFolder.fsName);
            }

            // ===== 5. 辅助函数 =====
            function sanitizeName(value, fallback) {
                var name = String(value || "").replace(/^\s+|\s+$/g, "");
                name = name.replace(/[\\\/:*?"<>|]/g, "_");
                name = name.replace(/[\.\s]+$/g, "");
                return name || fallback || "未命名";
            }

            function uniqueFile(folder, baseName) {
                var file = new File(folder + "/" + baseName + ".png");
                if (!file.exists) return file;
                var index = 2;
                do {
                    file = new File(folder + "/" + baseName + "_" + index + ".png");
                    index++;
                } while (file.exists);
                return file;
            }

            function isLayerEmpty(layer) {
                try {
                    var bounds = layer.bounds;
                    return bounds[2].as("px") <= bounds[0].as("px") || bounds[3].as("px") <= bounds[1].as("px");
                } catch (e) {
                    return true;
                }
            }

            function collectLayers(layers, groupPath, result) {
                for (var i = 0; i < layers.length; i++) {
                    var layer = layers[i];
                    if (layer.typename === "LayerSet") {
                        var sub = groupPath
                            ? groupPath + "/" + layer.name
                            : layer.name;
                        collectLayers(layer.layers, sub, result);
                    } else {
                        result.push({ layer: layer, group: groupPath });
                    }
                }
                return result;
            }

            // 递归：强制所有图层可见
            function setAllVisible(layers) {
                for (var i = 0; i < layers.length; i++) {
                    layers[i].visible = true;
                    if (layers[i].typename === "LayerSet") {
                        setAllVisible(layers[i].layers);
                    }
                }
            }

            // 递归：仅隐藏普通图层，保持 LayerSet 可见
            function hideOnlyLayers(layers) {
                for (var i = 0; i < layers.length; i++) {
                    if (layers[i].typename === "LayerSet") {
                        hideOnlyLayers(layers[i].layers);
                    } else {
                        layers[i].visible = false;
                    }
                }
            }

            function exportPNG(file) {
                var opts = new ExportOptionsSaveForWeb();
                opts.format = SaveDocumentType.PNG;
                opts.PNG8 = false;
                opts.transparency = true;
                opts.interlaced = false;
                doc.exportDocument(file, ExportType.SAVEFORWEB, opts);
            }

            // ===== 6. 主流程 =====
            var allLayers = collectLayers(doc.layers, "", []);
            var total = allLayers.length;

            if (total === 0) {
                alert("文档中没有可导出的图层（请确保有非编组图层）");
            } else {

                var savedState = doc.activeHistoryState;
                var oldRulerUnits = app.preferences.rulerUnits;
                var exported = 0;
                var skipped = 0;
                var failed = 0;

                try {
                    app.preferences.rulerUnits = Units.PIXELS;
                    // 保持组可见、隐藏普通图层，之后逐个导出。
                    setAllVisible(doc.layers);
                    hideOnlyLayers(doc.layers);

                    for (var i = 0; i < total; i++) {
                        var item = allLayers[i];
                        var layer = item.layer;
                        var group = item.group;

                        if (isLayerEmpty(layer)) {
                            skipped++;
                            continue;
                        }

                        layer.visible = true;
                        app.refresh();
                        var layerState = doc.activeHistoryState;

                        try {
                            var outDir = mainFolder;
                            if (useGroupFolders && group) {
                                var parts = group.split("/");
                                var cur = mainFolder;
                                for (var p = 0; p < parts.length; p++) {
                                    cur = new Folder(cur + "/" + sanitizeName(parts[p], "未命名组"));
                                    if (!cur.exists && !cur.create()) throw new Error("无法创建文件夹：" + cur.fsName);
                                }
                                outDir = cur;
                            }

                            var file = uniqueFile(outDir, sanitizeName(layer.name, "未命名图层"));

                            if (useTrim) doc.trim(TrimType.TRANSPARENT);

                            if (useCustomSize) {
                                var docW = doc.width.as("px");
                                var docH = doc.height.as("px");
                                var fitW = Math.max(1, targetW - trimMargin * 2);
                                var fitH = Math.max(1, targetH - trimMargin * 2);
                                var scale = Math.min(fitW / docW, fitH / docH);
                                var newW = Math.max(1, Math.round(docW * scale));
                                var newH = Math.max(1, Math.round(docH * scale));
                                var method = scale < 1 ? ResampleMethod.BICUBICSHARPER : ResampleMethod.BICUBICSMOOTHER;

                                doc.resizeImage(UnitValue(newW, "px"), UnitValue(newH, "px"), doc.resolution, method);
                                doc.resizeCanvas(UnitValue(targetW, "px"), UnitValue(targetH, "px"), AnchorPosition.MIDDLECENTER);
                            } else if (useTrim && trimMargin > 0) {
                                doc.resizeCanvas(
                                    UnitValue(doc.width.as("px") + trimMargin * 2, "px"),
                                    UnitValue(doc.height.as("px") + trimMargin * 2, "px"),
                                    AnchorPosition.MIDDLECENTER
                                );
                            }

                            exportPNG(file);
                            exported++;
                        } catch (layerError) {
                            failed++;
                        } finally {
                            doc.activeHistoryState = layerState;
                            layer.visible = false;
                        }
                    }
                } finally {
                    doc.activeHistoryState = savedState;
                    app.preferences.rulerUnits = oldRulerUnits;
                }

                alert("导出完成！\n成功 " + exported + " 个" +
                    (skipped ? "，跳过空图层 " + skipped + " 个" : "") +
                    (failed ? "，失败 " + failed + " 个" : ""));
            }
        }
    }
}
