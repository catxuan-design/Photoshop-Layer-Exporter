#target photoshop

app.bringToFront();

if (!documents.length) {
    alert("没有打开文档");
} else {

    var doc = app.activeDocument;

    // ===== 配置弹窗 =====
    var confirmed = false;
    var win = new Window("dialog", "按组名+序号重命名图层");
    win.orientation = "column";
    win.alignChildren = "right";

    // 无组名前缀
    var row1 = win.add("group");
    row1.add("statictext", undefined, "无组名时前缀：");
    var noneInput = row1.add("edittext", undefined, "none");
    noneInput.characters = 10;

    // 分隔符
    var row2 = win.add("group");
    row2.add("statictext", undefined, "分隔符：");
    var sepInput = row2.add("edittext", undefined, "_");
    sepInput.characters = 5;

    // 序号位数
    var row3 = win.add("group");
    row3.add("statictext", undefined, "序号位数(如3→001)：");
    var digitInput = row3.add("edittext", undefined, "3");
    digitInput.characters = 3;

    // 起始序号
    var row4 = win.add("group");
    row4.add("statictext", undefined, "起始序号：");
    var startInput = row4.add("edittext", undefined, "1");
    startInput.characters = 5;

    win.add("statictext", undefined, "");

    var btnGroup = win.add("group");
    btnGroup.alignment = "center";
    var okBtn = btnGroup.add("button", undefined, "确定");
    var cancelBtn = btnGroup.add("button", undefined, "取消");

    okBtn.onClick = function () {
        confirmed = true;
        win.close();
    };
    cancelBtn.onClick = function () {
        win.close();
    };

    win.show();

    if (confirmed) {

        var nonePrefix = noneInput.text || "none";
        var separator = sepInput.text || "_";
        var digits = parseInt(digitInput.text, 10);
        if (isNaN(digits) || digits < 1) digits = 3;
        var startNum = parseInt(startInput.text, 10);
        if (isNaN(startNum) || startNum < 0) startNum = 1;

        // ===== 零填充函数 =====
        function pad(num, len) {
            var s = String(num);
            while (s.length < len) s = "0" + s;
            return s;
        }

        // ===== 递归收集图层及其组名 =====
        function collectLayers(layers, groupName, result) {
            for (var i = 0; i < layers.length; i++) {
                var layer = layers[i];
                if (layer.typename === "LayerSet") {
                    var sub = groupName
                        ? groupName + separator + layer.name
                        : layer.name;
                    collectLayers(layer.layers, sub, result);
                } else {
                    result.push({
                        layer: layer,
                        group: groupName
                    });
                }
            }
            return result;
        }

        var layerList = collectLayers(doc.layers, "", []);

        if (layerList.length === 0) {
            alert("文档中没有可重命名的图层");
        } else {

            // ===== 重命名：每组独立计数 =====
            var counters = {};
            var renamed = 0;
            var groupCount = 0;

            for (var i = 0; i < layerList.length; i++) {
                var item = layerList[i];
                var gName = item.group;
                var prefix = gName || nonePrefix;

                if (counters[prefix] === undefined) {
                    counters[prefix] = startNum;
                    groupCount++;
                }

                item.layer.name = prefix + separator + pad(counters[prefix], digits);
                counters[prefix]++;
                renamed++;
            }

            alert("重命名完成！\n共处理 " + renamed + " 个图层，分属 " + groupCount + " 个分组。");
        }
    }
}