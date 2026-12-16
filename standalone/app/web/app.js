(() => {
  const byId = id => document.getElementById(id);
  const statusLabels = {
    waiting: '等待中', processing: '处理中', success: '成功', partial: '部分成功',
    failed: '失败', cancelled: '已取消'
  };
  let ready = false;

  function readOptions() {
    return {
      export_groups: byId('exportGroups').checked,
      include_hidden: byId('includeHidden').checked,
      size_mode: document.querySelector('[name="sizeMode"]:checked').value,
      naming_mode: document.querySelector('[name="namingMode"]:checked').value,
      prefix: byId('prefix').value,
      suffix: byId('suffix').value,
      base_name: byId('baseName').value.trim() || '图层',
      sequence_digits: Number.parseInt(byId('sequenceDigits').value, 10) || 1,
      sequence_start: Math.max(0, Number.parseInt(byId('sequenceStart').value, 10) || 0)
    };
  }

  function applyOptions(options) {
    byId('exportGroups').checked = options.export_groups;
    byId('includeHidden').checked = options.include_hidden;
    byId(options.size_mode === 'trim' ? 'sizeTrim' : 'sizeCanvas').checked = true;
    const naming = {layer: 'namingLayer', affix: 'namingAffix', custom: 'namingCustom', group: 'namingGroup'};
    byId(naming[options.naming_mode] || 'namingLayer').checked = true;
    byId('prefix').value = options.prefix || '';
    byId('suffix').value = options.suffix || '';
    byId('baseName').value = options.base_name || '图层';
    byId('sequenceDigits').value = String(options.sequence_digits || 1);
    byId('sequenceStart').value = String(options.sequence_start ?? 1);
    updateNamingFields();
  }

  function updateNamingFields() {
    const mode = document.querySelector('[name="namingMode"]:checked').value;
    byId('affixFields').hidden = mode !== 'affix';
    byId('customFields').hidden = mode !== 'custom';
    byId('sequenceFields').hidden = !['custom', 'group'].includes(mode);
  }

  let saveTimer;
  function scheduleSave() {
    if (!ready) return;
    updateNamingFields();
    byId('saveState').textContent = '保存中';
    clearTimeout(saveTimer);
    saveTimer = setTimeout(async () => {
      await window.pywebview.api.save_options(readOptions());
      byId('saveState').textContent = '已保存';
    }, 180);
  }

  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, char => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    })[char]);
  }

  function render(state) {
    const list = byId('jobList');
    if (!state.jobs.length) {
      list.innerHTML = '<div class="empty-state">尚未添加文件</div>';
    } else {
      list.innerHTML = state.jobs.map(job => {
        const source = job.source.replaceAll('\\\\', '/');
        const name = source.split('/').pop();
        const detail = job.error || job.output_directory || source;
        const canOpen = Boolean(job.output_directory);
        return `<article class="job-row">
          <div class="job-file"><strong title="${escapeHtml(source)}">${escapeHtml(name)}</strong><small title="${escapeHtml(detail)}">${escapeHtml(detail)}</small></div>
          <div class="status ${job.status}">${statusLabels[job.status] || job.status}</div>
          <div class="counts">导出 ${job.exported} · 跳过 ${job.skipped} · 失败 ${job.failed}</div>
          <button class="open-button" data-path="${escapeHtml(job.output_directory || '')}" ${canOpen ? '' : 'disabled'}>打开文件夹</button>
        </article>`;
      }).join('');
    }
    const active = (state.counts.waiting || 0) + (state.counts.processing || 0);
    byId('summary').textContent = active ? `${active} 个任务处理中` : `${state.jobs.length} 个任务`;
    byId('cancelButton').disabled = !(state.counts.waiting || 0);
  }

  async function refresh() {
    if (!ready) return;
    try { render(await window.pywebview.api.get_state()); } catch (_) { /* window closing */ }
  }

  document.querySelectorAll('input, select').forEach(input => input.addEventListener('change', scheduleSave));
  document.querySelectorAll('input[type="text"]').forEach(input => input.addEventListener('input', scheduleSave));
  byId('cancelButton').addEventListener('click', async () => { await window.pywebview.api.cancel_pending(); refresh(); });
  byId('clearButton').addEventListener('click', async () => { await window.pywebview.api.clear_finished(); refresh(); });
  byId('jobList').addEventListener('click', event => {
    const button = event.target.closest('.open-button');
    if (button && button.dataset.path) window.pywebview.api.open_output(button.dataset.path);
  });

  const dropZone = byId('dropZone');
  document.addEventListener('dragover', event => { event.preventDefault(); dropZone.classList.add('dragging'); });
  document.addEventListener('dragleave', event => { if (!event.relatedTarget) dropZone.classList.remove('dragging'); });
  document.addEventListener('drop', event => { event.preventDefault(); dropZone.classList.remove('dragging'); });

  window.addEventListener('pywebviewready', async () => {
    const state = await window.pywebview.api.get_state();
    applyOptions(state.options);
    render(state);
    ready = true;
    await fetch('/first-frame', {method: 'POST'});
    setInterval(refresh, 600);
  });

  setTimeout(async () => {
    if (ready || window.pywebview) return;
    applyOptions({
      export_groups: false, include_hidden: false, size_mode: 'canvas',
      naming_mode: 'layer', prefix: '', suffix: '', base_name: '图层',
      sequence_digits: 1, sequence_start: 1
    });
    render({jobs: [], counts: {waiting: 0, processing: 0}});
    await fetch('/first-frame', {method: 'POST'});
  }, 250);
})();
